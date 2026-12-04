"""Generatory wypożyczeń, ich pozycji oraz płatności.

## Przepływ danych

`generate_rentals` tworzy wypożyczenia i pozycje, wylicza zwroty, a na
końcu tworzy powiązane płatności. Otwartych wypożyczeń nie uznaje za
zwrócone. Statusy sprzętu w serwisie i wycofanego ustawia osobno
`assign_final_statuses` z modułu `gen_equipment`.

## Daty i rozliczenia

Wspólna data odniesienia i generator losowy pochodzą z `common`. Zwrot
jest rejestrowany dla każdej pozycji osobno, a kara zależy od liczby dni
po terminie i stawki zapisanej przy pozycji.
"""

__docformat__ = "google"

from collections import defaultdict
from datetime import datetime, time, timedelta

from common import BUSINESS_START, PAYMENT_METHODS, PENALTY_MULTIPLIER, TODAY, money, rng

P_CANCELLED = 0.05
"""Prawdopodobieństwo anulowania całego wypożyczenia."""

P_ITEM_CANCELLED = 0.08
"""Prawdopodobieństwo anulowania pozycji przy co najmniej dwóch pozycjach."""

P_PARTIAL_RETURN = 0.15
"""Prawdopodobieństwo wcześniejszego zwrotu części pozycji."""

P_LATE = 0.20
"""Prawdopodobieństwo opóźnionego zwrotu."""

P_NOTE = 0.15
"""Prawdopodobieństwo dodania uwagi do zwróconej pozycji."""

OPEN_WINDOW_DAYS = 45
"""Liczba ostatnich dni, w których mogą pojawić się dodatkowe otwarte wypożyczenia."""

P_OPEN = 0.10
"""Prawdopodobieństwo pozostawienia otwartego wypożyczenia z ostatniego okna."""

ITEM_COUNT_WEIGHTS = {1: 55, 2: 25, 3: 13, 4: 7}
"""Wagi losowania liczby pozycji w wypożyczeniu."""

DURATION_DAYS = [1, 2, 3, 4, 5, 7, 10, 14]
"""Możliwe planowane czasy wypożyczenia w dniach."""

DURATION_WEIGHTS = [20, 20, 15, 10, 10, 12, 8, 5]
"""Wagi odpowiadające kolejno wartościom z `DURATION_DAYS`."""

METHOD_WEIGHTS = [15, 45, 15, 25]
"""Wagi metod płatności w kolejności `PAYMENT_METHODS`."""

RETURN_NOTES = [
    "Drobne rysy na obudowie.",
    "Brak etui w zestawie.",
    "Zabrudzony obiektyw, wymaga czyszczenia.",
    "Pęknięta osłona ekranu.",
    "Brak ładowarki, klient dosłał później.",
    "Zużyte śmigło, do wymiany.",
    "Sprzęt zwrócony bez oryginalnego opakowania.",
]
"""Przykładowe uwagi przypisywane do zwróconych pozycji."""

NOW = datetime.combine(TODAY, time(0, 0))
"""Początek dnia odniesienia, używany do ustalania otwartych wypożyczeń."""


def _random_datetime_on(day) -> datetime:
    """Losowa godzina pracy wypożyczalni (9:00-18:59) danego dnia."""
    return datetime.combine(day, time(rng.randint(9, 18), rng.randint(0, 59)))


def _early_return(rental_date: datetime, end: datetime) -> datetime | None:
    """Losuje chwilę zwrotu pozycji przed resztą wypożyczenia.

    Zwrot przypada w godzinach pracy, najwcześniej dzień po wypożyczeniu
    i ściśle przed `end`. Zwraca `None`, jeśli nie uda się wylosować
    chwili spełniającej te warunki.
    """
    first_day = rental_date.date() + timedelta(days=1)
    last_day = (end - timedelta(minutes=1)).date()
    if first_day > last_day:
        return None
    moment = _random_datetime_on(first_day + timedelta(days=rng.randint(0, (last_day - first_day).days)))
    return moment if moment < end else None


def _rental_dates(
    n: int, equipment: list[dict], customers: list[dict]
) -> list[datetime]:
    """Daty od otwarcia firmy, rejestracji pierwszego klienta i zakupu sprzętu.

    Zakup musi nastąpić przynajmniej dzień wcześniej, a wypożyczenie przed TODAY.
    """
    if n <= 0:
        return []
    first_purchase = min(eq["purchase_date"] for eq in equipment)
    first_registration = min(c.get("registration_date") or BUSINESS_START for c in customers)
    start = max(BUSINESS_START, first_registration, first_purchase + timedelta(days=1))
    span = (TODAY - start).days
    if span <= 0:
        raise ValueError("Brak dnia przed TODAY, w którym klient i sprzęt są dostępni.")
    dates = [_random_datetime_on(start + timedelta(days=rng.randint(0, span - 1)))
             for _ in range(n)]
    return sorted(dates)


def generate_rentals(
    customers: list[dict], equipment: list[dict], n: int
) -> tuple[list[dict], list[dict], list[dict]]:
    """Generuje wypożyczenia, pozycje oraz powiązane płatności.

    Args:
        customers: Rekordy klientów z identyfikatorami i datami rejestracji.
        equipment: Rekordy egzemplarzy sprzętu z identyfikatorami, datami
            zakupu, stawkami i kaucjami. Funkcja modyfikuje przekazane
            słowniki: egzemplarzom z niezwróconych, nieanulowanych pozycji
            ustawia status `rented`.
        n: Docelowa liczba wypożyczeń.

    Returns:
        Krotka zawierająca listę wypożyczeń, listę ich pozycji i listę
        płatności, w tej kolejności. Dla pustej listy klientów lub sprzętu
        zwracane są trzy puste listy.

    Raises:
        ValueError: Gdy nie ma możliwej daty rozpoczęcia, klienta
            zarejestrowanego przed wypożyczeniem albo wolnego sprzętu.

    Notes:
        Zwrot jest zapisany osobno dla każdej pozycji. Funkcja może
        wygenerować wcześniejsze zwroty części pozycji oraz wypożyczenia
        nadal otwarte w dniu `TODAY`.

        Cały sprzęt jest uwzględniany w obiegu. Egzemplarz można ponownie
        wypożyczyć dopiero po jego poprzednim zwrocie. Status zmienia się
        na `rented`, jeśli egzemplarz pozostaje przypisany do niezwróconej
        pozycji. Statusy `maintenance` i `retired` ustawia później
        `assign_final_statuses`.

        Jeśli `n` jest mniejsze lub równe zero, zwracane są puste listy.
    """
    rentals: list[dict] = []
    items: list[dict] = []
    if not customers or not equipment:
        return [], [], []

    free_from = {
        eq["equipment_id"]: datetime.combine(eq["purchase_date"] + timedelta(days=1), time(0))
        for eq in equipment
    }
    by_id = {eq["equipment_id"]: eq for eq in equipment}

    for rental_date in _rental_dates(n, equipment, customers):
        eligible_customers = [
            c for c in customers
            if c.get("registration_date") is None or c["registration_date"] <= rental_date.date()
        ]
        if not eligible_customers:
            raise ValueError(f"Brak klienta zarejestrowanego do {rental_date:%Y-%m-%d}.")
        customer = rng.choice(eligible_customers)

        duration = rng.choices(DURATION_DAYS, weights=DURATION_WEIGHTS)[0]
        due_date = rental_date.date() + timedelta(days=duration)
        is_cancelled = rng.random() < P_CANCELLED

        # zwrot ostatniej pozycji; None = wypożyczenie otwarte (albo anulowane)
        final_return = None
        if not is_cancelled:
            if rng.random() < P_LATE:
                return_day = due_date + timedelta(days=rng.randint(1, 10))
            else:
                return_day = rental_date.date() + timedelta(days=rng.randint(1, duration))
            planned_return = _random_datetime_on(return_day)

            recent = (TODAY - rental_date.date()).days <= OPEN_WINDOW_DAYS
            if planned_return < NOW and not (recent and rng.random() < P_OPEN):
                final_return = planned_return

        # wolne są egzemplarze, które już wróciły (None = wciąż wypożyczony)
        candidates = [eid for eid, ff in free_from.items() if ff is not None and ff <= rental_date]
        if not candidates:
            raise ValueError(
                f"Brak wolnego sprzętu na {rental_date:%Y-%m-%d %H:%M} "
                f"(wypożyczenie {len(rentals) + 1} z {n}). "
                "Zwiększ liczbę egzemplarzy albo zmniejsz liczbę wypożyczeń."
            )
        k = min(rng.choices(list(ITEM_COUNT_WEIGHTS), weights=list(ITEM_COUNT_WEIGHTS.values()))[0],
                len(candidates))
        chosen = rng.sample(candidates, k)

        rental_id = len(rentals) + 1
        rentals.append({
            "rental_id": rental_id,
            "customer_id": customer["customer_id"],
            "rental_date": rental_date,
            "due_date": due_date,
            "is_cancelled": is_cancelled,
        })

        cancelled_item = None
        if not is_cancelled and k >= 2 and rng.random() < P_ITEM_CANCELLED:
            cancelled_item = rng.choice(chosen)

        # data zwrotu każdej aktywnej pozycji; część może wrócić przed resztą
        active = [eid for eid in chosen if not is_cancelled and eid != cancelled_item]
        returns = {eid: final_return for eid in active}
        if len(active) >= 2 and rng.random() < P_PARTIAL_RETURN:
            end = final_return or NOW
            for eid in rng.sample(active, rng.randint(1, len(active) - 1)):
                returns[eid] = _early_return(rental_date, end) or final_return

        for eid in chosen:
            eq = by_id[eid]
            item_cancelled = eid not in returns
            return_date = returns.get(eid)
            daily_rate = money(eq["daily_rate"])
            deposit = money(eq["deposit"])

            penalty = None
            return_notes = None
            if return_date is not None:
                days_late = max(0, (return_date.date() - due_date).days)
                penalty = money(days_late * daily_rate * PENALTY_MULTIPLIER)
                if rng.random() < P_NOTE:
                    return_notes = rng.choice(RETURN_NOTES)

            if not item_cancelled:
                free_from[eid] = return_date

            items.append({
                "rental_item_id": len(items) + 1,
                "rental_id": rental_id,
                "equipment_id": eid,
                "daily_rate": daily_rate,
                "deposit": deposit,
                "return_date": return_date,
                "penalty": penalty,
                "return_notes": return_notes,
                "is_cancelled": item_cancelled,
            })

    payments = generate_payments(rentals, items)

    for eid, ff in free_from.items():
        if ff is None:
            by_id[eid]["status"] = "rented"

    return rentals, items, payments


def generate_payments(rentals: list[dict], items: list[dict]) -> list[dict]:
    """Tworzy płatności dla nieanulowanych wypożyczeń i pozycji.

    Args:
        rentals: Rekordy wypożyczeń zawierające identyfikator, datę,
            termin zwrotu i status anulowania.
        items: Rekordy pozycji zawierające identyfikator wypożyczenia,
            stawki, kaucje, datę zwrotu, karę i status anulowania.

    Returns:
        Lista słowników płatności z identyfikatorem, wypożyczeniem,
        datą, kwotą, metodą i typem płatności.

    Notes:
        Opłata za wypożyczenie i kaucja są naliczane w dniu wypożyczenia.
        Zwrot kaucji i kara są rozliczane w chwili zwrotu pozycji. Pozycje
        zwrócone w tej samej chwili są grupowane w jedną płatność danego
        typu. Kwoty równe zero nie tworzą płatności.
    """
    payments: list[dict] = []
    items_by_rental: dict[int, list[dict]] = {}
    for it in items:
        items_by_rental.setdefault(it["rental_id"], []).append(it)

    for r in rentals:
        if r["is_cancelled"]:
            continue
        active = [it for it in items_by_rental[r["rental_id"]] if not it["is_cancelled"]]
        days = (r["due_date"] - r["rental_date"].date()).days
        method = rng.choices(PAYMENT_METHODS, weights=METHOD_WEIGHTS)[0]

        def pay(when, amount, ptype, how=method):
            if amount > 0:  # amount musi być > 0
                payments.append({
                    "payment_id": len(payments) + 1,
                    "rental_id": r["rental_id"],
                    "payment_date": when,
                    "amount": money(amount),
                    "method": how,
                    "type": ptype,
                })

        deposit = sum(it["deposit"] for it in active)
        pay(r["rental_date"], sum(it["daily_rate"] for it in active) * days, "rental_fee")
        pay(r["rental_date"], deposit, "deposit")

        returned: dict[datetime, list[dict]] = defaultdict(list)
        for it in active:
            if it["return_date"] is not None:
                returned[it["return_date"]].append(it)
        for when in sorted(returned):
            group = returned[when]
            pay(when, sum(it["deposit"] for it in group), "deposit_refund")
            pay(when, sum(it["penalty"] for it in group), "penalty",
                rng.choices(PAYMENT_METHODS, weights=METHOD_WEIGHTS)[0])

    return payments

