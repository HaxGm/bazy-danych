"""Katalog modeli i generator egzemplarzy sprzętu.

## Zakres

Moduł udostępnia katalog modeli oraz funkcje tworzące dane sprzętu
do wypożyczalni. Rekordy zawierają dane identyfikacyjne, opis, stawki,
kaucję, status i datę zakupu.

## Kolejność użycia

Najpierw wywołaj `generate_equipment`, a po wygenerowaniu wypożyczeń
`assign_final_statuses`. Druga funkcja aktualizuje statusy egzemplarzy
bezpośrednio w przekazanej liście.
"""

__docformat__ = "google"

from datetime import timedelta

from common import TODAY, fake, money, rng

# Część egzemplarzy, która na koniec trafia do serwisu lub zostaje wycofana
# (liczba egzemplarzy dzielona całkowicie: przy 150 sztukach 7 i 5).
MAINTENANCE_DIVISOR = 20  # ok. 5%
"""Dzielnik wyznaczający docelową liczbę egzemplarzy w serwisie."""

RETIRED_DIVISOR = 30      # ok. 3%
"""Dzielnik wyznaczający docelową liczbę wycofanych egzemplarzy."""


# Modele są rzeczywiste, ale ceny w PLN i numery seryjne są danymi testowymi.
# Wszystkie modele były dostępne przed początkiem zakresu dat zakupu.
MODEL_CATALOG = [
    # https://psref.lenovo.com/Product/ThinkPad/ThinkPad_T14_Gen_2_Intel
    {
        "name": "ThinkPad T14 Gen 2 (Intel)",
        "category": "laptop",
        "manufacturer": "Lenovo",
        "description": "Laptop biznesowy z ekranem 14 cali i procesorem Intel.",
        "daily_rate": 60,
        "deposit": 800,
    },
    # https://www.dell.com/support/product-details/en-ca/product/latitude-5420-laptop/resources/manuals
    {
        "name": "Latitude 5420",
        "category": "laptop",
        "manufacturer": "Dell",
        "description": "Laptop biznesowy z ekranem 14 cali do pracy biurowej.",
        "daily_rate": 55,
        "deposit": 700,
    },
    # https://support.apple.com/en-us/111883
    {
        "name": "MacBook Air (M1, 2020)",
        "category": "laptop",
        "manufacturer": "Apple",
        "description": "Laptop z układem Apple M1 i ekranem Retina 13,3 cala.",
        "daily_rate": 80,
        "deposit": 1000,
    },
    # https://www.canon-europe.com/cameras/eos-r6/specifications/
    {
        "name": "EOS R6",
        "category": "camera",
        "manufacturer": "Canon",
        "description": "Pełnoklatkowy aparat bezlusterkowy z mocowaniem Canon RF.",
        "daily_rate": 140,
        "deposit": 2000,
    },
    # https://www.nikonusa.com/p/z-6ii/1659/overview
    {
        "name": "Z 6II",
        "category": "camera",
        "manufacturer": "Nikon",
        "description": "Pełnoklatkowy aparat bezlusterkowy z mocowaniem Nikon Z.",
        "daily_rate": 130,
        "deposit": 1800,
    },
    # https://www.sony.com/electronics/support/e-mount-body-ilce-7-series/ilce-7m3/specifications
    {
        "name": "Alpha 7 III",
        "category": "camera",
        "manufacturer": "Sony",
        "description": "Pełnoklatkowy aparat bezlusterkowy 24,2 MP, mocowanie Sony E.",
        "daily_rate": 120,
        "deposit": 1600,
    },
    # https://www.epson.eu/en_EU/products/projector/home-cinema/ef-12/p/30883
    {
        "name": "EF-12",
        "category": "projector",
        "manufacturer": "Epson",
        "description": "Projektor laserowy 3LCD o rozdzielczości Full HD.",
        "daily_rate": 90,
        "deposit": 1000,
    },
    # https://www.benq.com/en-ap/projector/cinema/th685/spec.html
    {
        "name": "TH685",
        "category": "projector",
        "manufacturer": "BenQ",
        "description": "Projektor Full HD z wejściami HDMI do filmów i gier.",
        "daily_rate": 75,
        "deposit": 800,
    },
    # https://au.optoma.com/product/hd146x
    {
        "name": "HD146X",
        "category": "projector",
        "manufacturer": "Optoma",
        "description": "Projektor kina domowego o rozdzielczości 1920 x 1080.",
        "daily_rate": 70,
        "deposit": 700,
    },
    # https://blog.playstation.com/2020/11/09/ps5-the-ultimate-faq/
    {
        "name": "PlayStation 5",
        "category": "console",
        "manufacturer": "Sony",
        "description": "Stacjonarna konsola do gier z kontrolerem DualSense.",
        "daily_rate": 45,
        "deposit": 600,
    },
    # https://www.xbox.com/en-US/consoles/xbox-series-x
    {
        "name": "Xbox Series X",
        "category": "console",
        "manufacturer": "Microsoft",
        "description": "Stacjonarna konsola do gier z dyskiem SSD 1 TB.",
        "daily_rate": 45,
        "deposit": 600,
    },
    # https://www.nintendo.com/us/gaming-systems/switch/oled-model/
    {
        "name": "Switch OLED",
        "category": "console",
        "manufacturer": "Nintendo",
        "description": "Konsola hybrydowa z ekranem OLED 7 cali i pamięcią 64 GB.",
        "daily_rate": 35,
        "deposit": 400,
    },
    # https://store.dji.com/content/air-3-vs-mini-3-pro-vs-air-2s
    {
        "name": "Mini 3 Pro",
        "category": "drone",
        "manufacturer": "DJI",
        "description": "Kompaktowy, składany dron z kamerą na stabilizowanym gimbalu.",
        "daily_rate": 130,
        "deposit": 1500,
    },
    {
        "name": "Air 2S",
        "category": "drone",
        "manufacturer": "DJI",
        "description": "Składany dron z kamerą do fotografii i nagrań z powietrza.",
        "daily_rate": 160,
        "deposit": 2000,
    },
    # https://www.dji.com/rc/specs
    {
        "name": "Mavic 3",
        "category": "drone",
        "manufacturer": "DJI",
        "description": "Dron z serii Mavic z kamerą do fotografii i filmowania.",
        "daily_rate": 220,
        "deposit": 3000,
    },
]
"""Dane modeli używanych do tworzenia egzemplarzy.

Każdy wpis zawiera nazwę, kategorię, producenta, opis, stawkę dzienną
i kaucję. Modele są wybierane cyklicznie w kolejności z listy.
"""


def generate_equipment(n: int) -> list[dict]:
    """Generuje początkowe rekordy sprzętu do wypożyczalni.

    Args:
        n: Liczba egzemplarzy do wygenerowania. Wartość musi być nieujemna.

    Returns:
        Lista słowników z polami `equipment_id`, `name`, `category`,
        `manufacturer`, `serial_number`, `description`, `daily_rate`,
        `deposit`, `status` i `purchase_date`. Identyfikatory
        `equipment_id` zaczynają się od 1. Dla n równego 0 zwracana jest
        pusta lista.

    Raises:
        ValueError: Gdy n jest mniejsze od 0.

    Notes:
        Modele są wybierane cyklicznie z `MODEL_CATALOG`. Przy 150
        egzemplarzach każdy model występuje 10 razy. Początkowy status
        wszystkich egzemplarzy to `available`. Wypożyczenia zmieniają
        później status na `rented`, a `assign_final_statuses` ustawia
        status `maintenance` lub `retired`.

        Numery seryjne zawierają unikalny identyfikator oraz losową część.
        Daty zakupu mieszczą się od 1095 dni przed `TODAY` do dnia
        poprzedzającego `TODAY`. Losowanie korzysta ze wspólnych obiektów
        `fake` i `rng`.
    """
    if n < 0:
        raise ValueError("Liczba egzemplarzy nie może być ujemna.")
    if n == 0:
        return []

    equipment = []
    for index in range(n):
        model = MODEL_CATALOG[index % len(MODEL_CATALOG)]
        equipment_id = index + 1
        equipment.append({
            "equipment_id": equipment_id,
            "name": model["name"],
            "category": model["category"],
            "manufacturer": model["manufacturer"],
            # Jawne id gwarantuje unikalność także przy powtórzeniu losowej części.
            "serial_number": f"{equipment_id:06d}-{fake.bothify('??########')}",
            "description": model["description"],
            "daily_rate": money(model["daily_rate"]),
            "deposit": money(model["deposit"]),
            "status": "available",
            "purchase_date": fake.date_between(
                start_date=TODAY - timedelta(days=3 * 365),
                end_date=TODAY - timedelta(days=1),
            ),
        })

    return equipment


def assign_final_statuses(equipment: list[dict]) -> None:
    """Ustawia końcowe statusy serwisowe i wycofania.

    Args:
        equipment: Lista rekordów sprzętu. Jej słowniki są modyfikowane
            bezpośrednio.

    Returns:
        None.

    Notes:
        Wywołuj tę funkcję po wygenerowaniu wypożyczeń. Losowanie obejmuje
        wyłącznie egzemplarze ze statusem `available`, więc egzemplarz
        w serwisie lub wycofany nie ma otwartego wypożyczenia.

        Liczba egzemplarzy w serwisie to `len(equipment) // 20`,
        a wycofanych `len(equipment) // 30`. Liczby są ograniczane do liczby
        dostępnych egzemplarzy. Losowanie korzysta ze wspólnego `rng`.
    """
    n = len(equipment)
    available = [eq for eq in equipment if eq["status"] == "available"]
    maintenance_count = min(n // MAINTENANCE_DIVISOR, len(available))
    retired_count = min(n // RETIRED_DIVISOR, len(available) - maintenance_count)

    chosen = rng.sample(available, maintenance_count + retired_count)
    for eq in chosen[:maintenance_count]:
        eq["status"] = "maintenance"
    for eq in chosen[maintenance_count:]:
        eq["status"] = "retired"
