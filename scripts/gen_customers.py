"""Generator fikcyjnych klientów wypożyczalni.

## Zawartość rekordów

Każdy rekord zawiera dane kontaktowe, adres i datę rejestracji. Klienci
biznesowi mają dodatkowo numer NIP, a klienci prywatni mają `nip` ustawione
na `None`.

## Dane losowe

Generator korzysta ze wspólnych obiektów `fake` i `rng` z modułu `common`.
Adresy e-mail są unikalne w obrębie jednego wywołania funkcji.
"""

__docformat__ = "google"

import re
from datetime import timedelta

from common import BUSINESS_START, TODAY, fake, rng

BUSINESS_SHARE = 0.2          # część klientów biznesowych (z NIP)
"""Udział klientów losowanych jako firmy."""

INTERNATIONAL_PREFIX_SHARE = 0.3  # część telefonów zapisanych z +48
"""Udział numerów telefonu zapisywanych z prefiksem `+48`."""

_POLISH_TO_ASCII = str.maketrans("ąćęłńóśźżĄĆĘŁŃÓŚŹŻ", "acelnoszzACELNOSZZ")


def _ascii_slug(text: str) -> str:
    """'Zięcik-Nowak' -> 'ziecik-nowak' (do adresów e-mail)."""
    text = text.translate(_POLISH_TO_ASCII).lower()
    return re.sub(r"[^a-z0-9-]", "", text)


def _phone_number() -> str:
    """9 cyfr (np. 327406812) albo +48 i 9 cyfr; bez spacji i nawiasów."""
    digits = re.sub(r"\D", "", fake.phone_number())[-9:]
    if rng.random() < INTERNATIONAL_PREFIX_SHARE:
        return "+48" + digits
    return digits


def _email(first_name: str, last_name: str, is_business: bool, used: set[str]) -> str:
    """Unikalny e-mail z imienia i nazwiska; firmy w domenie firmowej."""
    first, last = _ascii_slug(first_name), _ascii_slug(last_name)
    local = rng.choice([f"{first}.{last}", f"{first[0]}{last}", f"{first}{last}", f"{last}.{first}"])
    domain = fake.domain_name() if is_business else fake.free_email_domain()

    email = f"{local}@{domain}"
    while email in used:
        email = f"{local}{rng.randint(1, 999)}@{domain}"
    used.add(email)
    return email


def generate_customers(n: int) -> list[dict]:
    """Generuje klientów z identyfikatorami uporządkowanymi według rejestracji.

    Args:
        n: Liczba klientów do wygenerowania.

    Returns:
        Lista słowników zawierających `customer_id`, `first_name`,
        `last_name`, `address`, `phone_number`, `email`, `nip` i
        `registration_date`. Dla wartości `n` mniejszej lub równej zero
        zwracana jest pusta lista.

    Notes:
        Daty rejestracji obejmują okres od `BUSINESS_START` do `TODAY`
        włącznie. Rekordy są sortowane według daty rejestracji przed
        nadaniem identyfikatorów, więc klient o najniższym identyfikatorze
        ma najwcześniejszą datę. Około `BUSINESS_SHARE` klientów otrzymuje
        NIP, a około `INTERNATIONAL_PREFIX_SHARE` numerów ma prefiks `+48`.
    """
    first_day = BUSINESS_START
    span_days = (TODAY - first_day).days

    used_emails: set[str] = set()
    customers = []
    for _ in range(n):
        if rng.random() < 0.5:
            first_name, last_name = fake.first_name_female(), fake.last_name_female()
        else:
            first_name, last_name = fake.first_name_male(), fake.last_name_male()

        is_business = rng.random() < BUSINESS_SHARE
        customers.append({
            "first_name": first_name,
            "last_name": last_name,
            "address": fake.address().replace("\n", ", "),
            "phone_number": _phone_number(),
            "email": _email(first_name, last_name, is_business, used_emails),
            "nip": fake.unique.company_vat() if is_business else None,
            "registration_date": first_day + timedelta(days=rng.randint(0, span_days)),
        })

    customers.sort(key=lambda c: c["registration_date"])
    for customer_id, customer in enumerate(customers, start=1):
        customer["customer_id"] = customer_id
    return customers
