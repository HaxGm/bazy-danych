"""Testy wypożyczeń, pozycji wypożyczeń i płatności."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from common import (BUSINESS_START, COLUMNS, PAYMENT_METHODS, PAYMENT_TYPES,
                    PENALTY_MULTIPLIER, TODAY, money, sql_insert)
from gen_rentals import generate_rentals

TABLES = {"rentals": "rentals", "rental_items": "items", "payments": "payments"}


def make_units(count, purchase_date=date(2023, 1, 1)):
    """Proste egzemplarze do testów z ręcznie przygotowanymi danymi."""
    return [{"equipment_id": i, "daily_rate": money(50), "deposit": money(300),
             "status": "available", "purchase_date": purchase_date}
            for i in range(1, count + 1)]


def active_items(dataset, rental):
    return [it for it in dataset.items_by_rental[rental["rental_id"]] if not it["is_cancelled"]]


# ----- kontrakt -----

@pytest.mark.parametrize("table", TABLES)
def test_rows_match_database_contract(dataset, table):
    rows = getattr(dataset, TABLES[table])
    pk = COLUMNS[table][0]
    assert [row[pk] for row in rows] == list(range(1, len(rows) + 1))
    for row in rows:
        assert set(row) == set(COLUMNS[table]), row[pk]


def test_field_types_and_foreign_keys(dataset):
    assert len(dataset.rentals) == 1000
    for r in dataset.rentals:
        assert type(r["rental_date"]) is datetime
        assert type(r["due_date"]) is date
        assert r["return_date"] is None or type(r["return_date"]) is datetime
        assert isinstance(r["is_cancelled"], bool)
        assert r["customer_id"] in dataset.customer_by_id
    for it in dataset.items:
        assert it["rental_id"] in dataset.rental_by_id
        assert it["equipment_id"] in dataset.equipment_by_id
        for field in ("daily_rate", "deposit", "penalty"):
            if it[field] is not None:
                assert isinstance(it[field], Decimal), (it["rental_item_id"], field)
                assert it[field].as_tuple().exponent == -2, (it["rental_item_id"], field)
        if it["return_notes"] is not None:
            assert 0 < len(it["return_notes"]) <= 500
    for p in dataset.payments:
        assert p["rental_id"] in dataset.rental_by_id
        assert type(p["payment_date"]) is datetime


def test_each_rental_has_1_to_4_distinct_items(dataset):
    for r in dataset.rentals:
        eq_ids = [it["equipment_id"] for it in dataset.items_by_rental[r["rental_id"]]]
        assert 1 <= len(eq_ids) <= 4, r["rental_id"]
        assert len(eq_ids) == len(set(eq_ids)), r["rental_id"]  # UNIQUE (rental_id, equipment_id)


# ----- daty -----

def test_dates_are_consistent(dataset):
    for r in dataset.rentals:
        rid = r["rental_id"]
        assert BUSINESS_START <= r["rental_date"].date() < TODAY, rid
        assert r["due_date"] > r["rental_date"].date(), rid
        if r["return_date"] is not None:
            assert r["rental_date"] <= r["return_date"], rid
            assert r["return_date"].date() < TODAY, rid
        customer = dataset.customer_by_id[r["customer_id"]]
        assert customer["registration_date"] <= r["rental_date"].date(), rid
    for it in dataset.items:
        r = dataset.rental_by_id[it["rental_id"]]
        eq = dataset.equipment_by_id[it["equipment_id"]]
        assert eq["purchase_date"] < r["rental_date"].date(), it["rental_item_id"]


def test_rentals_and_returns_happen_during_opening_hours(dataset):
    for r in dataset.rentals:
        for moment in (r["rental_date"], r["return_date"]):
            if moment is not None:
                assert 9 <= moment.hour <= 18 and moment.second == 0, r["rental_id"]


def test_late_first_registration_still_gives_all_rentals():
    registration = TODAY - timedelta(days=3)
    customers = [{"customer_id": 1, "registration_date": registration}]
    equipment = make_units(100, purchase_date=BUSINESS_START - timedelta(days=1))
    rentals, _, _ = generate_rentals(customers, equipment, 20)
    assert len(rentals) == 20
    assert all(registration <= r["rental_date"].date() < TODAY for r in rentals)


def test_no_historical_period_is_reported_clearly():
    customers = [{"customer_id": 1, "registration_date": TODAY}]
    with pytest.raises(ValueError, match="Brak dnia przed TODAY"):
        generate_rentals(customers, make_units(1, purchase_date=BUSINESS_START), 1)


def test_too_little_equipment_is_reported_clearly():
    with pytest.raises(ValueError, match="Brak wolnego sprzętu"):
        generate_rentals([{"customer_id": 1}], make_units(1), 1000)


def test_same_unit_is_never_rented_twice_at_once(dataset):
    spans = defaultdict(list)
    for it in dataset.items:
        r = dataset.rental_by_id[it["rental_id"]]
        if not it["is_cancelled"]:
            spans[it["equipment_id"]].append(
                (r["rental_date"], r["return_date"] or datetime.max, r["rental_id"]))
    for eq_id, periods in spans.items():
        periods.sort()
        for (_, end1, r1), (start2, _, r2) in zip(periods, periods[1:]):
            assert start2 >= end1, (eq_id, r1, r2)


# ----- przypadki -----

def test_all_scenarios_are_present(dataset):
    rentals = dataset.rentals
    returned = [r for r in rentals if r["return_date"] is not None]
    open_ = [r for r in rentals if r["return_date"] is None and not r["is_cancelled"]]
    late = [r for r in returned if r["return_date"].date() > r["due_date"]]
    single_cancelled = [it for it in dataset.items if it["is_cancelled"]
                        and not dataset.rental_by_id[it["rental_id"]]["is_cancelled"]]
    assert len(returned) - len(late) > 500                    # zwrócone w terminie
    assert len(late) > 50                                     # zwrócone po terminie
    assert open_                                              # w toku
    assert any(r["due_date"] < TODAY for r in open_)          # przetrzymane
    assert any(r["due_date"] >= TODAY for r in open_)         # w toku, w terminie
    assert sum(r["is_cancelled"] for r in rentals) > 10       # anulowane
    assert single_cancelled                                   # anulowane pojedyncze pozycje
    assert any(it["return_notes"] for it in dataset.items)    # uwagi przy zwrocie


def test_cancelled_rentals(dataset):
    for r in dataset.rentals:
        items = dataset.items_by_rental[r["rental_id"]]
        if r["is_cancelled"]:
            assert r["return_date"] is None, r["rental_id"]
            assert all(it["is_cancelled"] for it in items), r["rental_id"]
            assert dataset.payments_by_rental[r["rental_id"]] == [], r["rental_id"]
        else:
            # nieanulowane wypożyczenie ma co najmniej jedną aktywną pozycję
            assert any(not it["is_cancelled"] for it in items), r["rental_id"]


# ----- stawki i kary -----

def test_rates_are_copied_from_equipment(dataset):
    for it in dataset.items:
        eq = dataset.equipment_by_id[it["equipment_id"]]
        assert (it["daily_rate"], it["deposit"]) == (eq["daily_rate"], eq["deposit"])


def test_penalty_formula(dataset):
    for it in dataset.items:
        r = dataset.rental_by_id[it["rental_id"]]
        if it["is_cancelled"] or r["return_date"] is None:
            assert it["penalty"] is None, it["rental_item_id"]
            assert it["return_notes"] is None, it["rental_item_id"]
        else:
            days_late = max(0, (r["return_date"].date() - r["due_date"]).days)
            expected = money(days_late * it["daily_rate"] * PENALTY_MULTIPLIER)
            assert it["penalty"] == expected, it["rental_item_id"]


def test_penalty_example(dataset):
    """Przykład policzony ręcznie: 3 dni spóźnienia × stawka × 1,5 = 4,5 × stawka."""
    three_days_late = [
        it for it in dataset.items
        if not it["is_cancelled"]
        and (r := dataset.rental_by_id[it["rental_id"]])["return_date"] is not None
        and (r["return_date"].date() - r["due_date"]).days == 3
    ]
    assert three_days_late
    for it in three_days_late:
        assert it["penalty"] == it["daily_rate"] * Decimal("4.5"), it["rental_item_id"]


# ----- płatności -----

def test_payment_values_are_valid(dataset):
    assert all(p["amount"] > 0 for p in dataset.payments)
    assert {p["method"] for p in dataset.payments} == set(PAYMENT_METHODS)
    assert {p["type"] for p in dataset.payments} == set(PAYMENT_TYPES)


def test_payments_are_consistent_with_rentals(dataset):
    for r in dataset.rentals:
        if r["is_cancelled"]:
            continue
        rid = r["rental_id"]
        active = active_items(dataset, r)
        payments = dataset.payments_by_rental[rid]
        by_type = {p["type"]: p for p in payments}
        assert len(by_type) == len(payments), rid  # każdy typ najwyżej raz

        days = (r["due_date"] - r["rental_date"].date()).days
        fee = by_type["rental_fee"]
        assert fee["amount"] == money(sum(it["daily_rate"] for it in active) * days), rid
        assert fee["payment_date"] == r["rental_date"], rid

        deposit = sum(it["deposit"] for it in active)
        penalty = sum(it["penalty"] or 0 for it in active)
        expected = {"rental_fee"}
        if deposit > 0:
            expected.add("deposit")
            assert by_type["deposit"]["amount"] == deposit, rid
            assert by_type["deposit"]["payment_date"] == r["rental_date"], rid
        if r["return_date"] is not None:
            if deposit > 0:
                expected.add("deposit_refund")
                refund = by_type["deposit_refund"]
                assert refund["amount"] == deposit, rid
                assert refund["payment_date"] == r["return_date"], rid
                assert refund["method"] == by_type["deposit"]["method"], rid
            if penalty > 0:
                expected.add("penalty")
                assert by_type["penalty"]["amount"] == penalty, rid
                assert by_type["penalty"]["payment_date"] == r["return_date"], rid
        assert set(by_type) == expected, rid


# ----- statusy sprzętu -----

def test_rented_status_matches_open_rentals(dataset):
    open_units = {
        it["equipment_id"] for it in dataset.items
        if not it["is_cancelled"] and dataset.rental_by_id[it["rental_id"]]["return_date"] is None
    }
    rented = {e["equipment_id"] for e in dataset.equipment if e["status"] == "rented"}
    assert open_units == rented
    assert rented
    # "rented" dostaje tylko sprzęt, który był "available"; reszta statusów bez zmian
    for e in dataset.equipment:
        before = dataset.statuses_before[e["equipment_id"]]
        if e["status"] == "rented":
            assert before == "available", e["equipment_id"]
        else:
            assert e["status"] == before, e["equipment_id"]


def test_retired_equipment_is_rented_only_before_retirement(dataset):
    retired = {e["equipment_id"]: e for e in dataset.equipment if e["status"] == "retired"}
    assert retired
    used = [it for it in dataset.items if it["equipment_id"] in retired]
    assert used  # wycofany sprzęt ma historię wypożyczeń
    for it in used:
        r = dataset.rental_by_id[it["rental_id"]]
        end = r["return_date"] or r["rental_date"]  # anulowane kończą się od razu
        assert r["return_date"] is not None or r["is_cancelled"], it["rental_item_id"]
        assert end.date() < retired[it["equipment_id"]]["_retired_date"], it["rental_item_id"]


def test_retired_equipment_without_date_is_never_rented():
    equipment = make_units(20)
    equipment[0]["status"] = "retired"  # bez "_retired_date"
    _, items, _ = generate_rentals([{"customer_id": 1}], equipment, 300)
    assert not any(it["equipment_id"] == 1 for it in items)


def test_retired_equipment_with_date_is_returned_before_retirement():
    retired_on = date(2025, 6, 1)
    equipment = make_units(20)
    equipment[0]["status"] = "retired"
    equipment[0]["_retired_date"] = retired_on
    rentals, items, _ = generate_rentals([{"customer_id": 1}], equipment, 300)
    by_id = {r["rental_id"]: r for r in rentals}
    used = [it for it in items if it["equipment_id"] == 1 and not it["is_cancelled"]]
    assert used
    for it in used:
        r = by_id[it["rental_id"]]
        assert r["return_date"] is not None
        assert r["return_date"].date() < retired_on
    assert equipment[0]["status"] == "retired"


# ----- pozostałe -----

def test_empty_inputs_give_empty_results(dataset):
    assert generate_rentals([], [], 1000) == ([], [], [])
    assert generate_rentals(dataset.customers, [], 1000) == ([], [], [])


@pytest.mark.parametrize("table", TABLES)
def test_shared_sql_writer_accepts_rentals(dataset, table):
    rows = getattr(dataset, TABLES[table])
    sql = sql_insert(table, rows)
    assert sql.startswith(f"INSERT INTO {table} (")
    assert sql.count("\n  (") == len(rows)
    assert sql.endswith(";\n")
