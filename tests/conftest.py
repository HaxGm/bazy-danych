"""Wspólne fixture'y testów. Uruchomienie: python -m pytest"""

from collections import defaultdict
from dataclasses import dataclass, field

import pytest

from common import reset_random
from gen_customers import generate_customers
from gen_equipment import generate_equipment
from generate_data import N_CUSTOMERS, N_EQUIPMENT, generate_all


@pytest.fixture(autouse=True)
def fresh_random():
    """Każdy test zaczyna od tego samego stanu losowania (ziarno SEED)."""
    reset_random()


@dataclass
class Dataset:
    """Pełne dane z generate_data.py i słowniki do szybkiego wyszukiwania."""

    customers: list[dict]
    equipment: list[dict]
    rentals: list[dict]
    items: list[dict]
    payments: list[dict]
    statuses_before: dict[int, str]  # statusy sprzętu sprzed generate_rentals
    customer_by_id: dict = field(init=False)
    equipment_by_id: dict = field(init=False)
    rental_by_id: dict = field(init=False)
    items_by_rental: dict = field(init=False)
    payments_by_rental: dict = field(init=False)

    def __post_init__(self):
        self.customer_by_id = {c["customer_id"]: c for c in self.customers}
        self.equipment_by_id = {e["equipment_id"]: e for e in self.equipment}
        self.rental_by_id = {r["rental_id"]: r for r in self.rentals}
        self.items_by_rental = defaultdict(list)
        for it in self.items:
            self.items_by_rental[it["rental_id"]].append(it)
        self.payments_by_rental = defaultdict(list)
        for p in self.payments:
            self.payments_by_rental[p["rental_id"]].append(p)


@pytest.fixture(scope="session")
def dataset() -> Dataset:
    """Dane dokładnie takie jak w sql/02_data.sql (generowane raz na całą sesję).

    Testy nie mogą go modyfikować, bo jest współdzielony.
    """
    data = generate_all()
    # generate_rentals zmienia statusy sprzętu, więc statusy początkowe
    # odtwarzamy, powtarzając pierwsze kroki generatora od tego samego ziarna.
    reset_random()
    generate_customers(N_CUSTOMERS)
    statuses_before = {e["equipment_id"]: e["status"] for e in generate_equipment(N_EQUIPMENT)}
    return Dataset(
        customers=data["customers"],
        equipment=data["equipment"],
        rentals=data["rentals"],
        items=data["rental_items"],
        payments=data["payments"],
        statuses_before=statuses_before,
    )
