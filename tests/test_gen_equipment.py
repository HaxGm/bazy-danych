"""Testy sprzętu"""

import copy
from collections import Counter
from datetime import date, timedelta
from decimal import Decimal

import pytest

from common import BUSINESS_START, COLUMNS, TODAY, reset_random, sql_insert
from gen_equipment import MIN_SERVICE_DAYS, MODEL_CATALOG, generate_equipment

TEXT_LIMITS = {"name": 100, "category": 50, "manufacturer": 50, "serial_number": 50}


@pytest.fixture
def rows():
    return generate_equipment(150)


def test_ids_and_serial_numbers_are_unique(rows):
    assert [row["equipment_id"] for row in rows] == list(range(1, 151))
    assert len({row["serial_number"] for row in rows}) == 150


def test_rows_match_database_contract(rows):
    for row in rows:
        eid = row["equipment_id"]
        # wycofane egzemplarze mają pomocniczy klucz z datą wycofania (spoza bazy)
        extra = {"_retired_date"} if row["status"] == "retired" else set()
        assert set(row) == set(COLUMNS["equipment"]) | extra, eid
        for field, limit in TEXT_LIMITS.items():
            assert isinstance(row[field], str) and 0 < len(row[field]) <= limit, (eid, field)
        assert row["description"], eid
        for field in ("daily_rate", "deposit"):
            assert isinstance(row[field], Decimal), (eid, field)
            assert row[field].as_tuple().exponent == -2, (eid, field)  # numeric(10,2)
            assert row[field] < Decimal("100000000"), (eid, field)
        assert row["daily_rate"] > 0, eid
        assert row["deposit"] >= 0, eid
        assert type(row["purchase_date"]) is date, eid
        assert TODAY - timedelta(days=3 * 365) <= row["purchase_date"] < TODAY, eid


def test_retired_units_have_retirement_date(rows):
    retired = [row for row in rows if row["status"] == "retired"]
    assert retired
    for row in retired:
        start = max(row["purchase_date"], BUSINESS_START) + timedelta(days=MIN_SERVICE_DAYS)
        assert min(start, TODAY - timedelta(days=1)) <= row["_retired_date"] < TODAY


def test_default_dataset_covers_models_categories_and_statuses(rows):
    assert Counter(row["category"] for row in rows) == {
        "laptop": 30, "camera": 30, "projector": 30, "console": 30, "drone": 30,
    }
    model_counts = Counter((row["manufacturer"], row["name"]) for row in rows)
    assert len(model_counts) == len(MODEL_CATALOG) == 15
    assert set(model_counts.values()) == {10}

    statuses = Counter(row["status"] for row in rows)
    # status "rented" nadaje dopiero generate_rentals
    assert statuses == {"available": 138, "maintenance": 7, "retired": 5}


def test_empty_and_negative_sizes():
    assert generate_equipment(0) == []
    with pytest.raises(ValueError):
        generate_equipment(-1)


@pytest.mark.parametrize("size", [1, 14, 15, 16, 151, 1000])
def test_nonstandard_sizes(size):
    rows = generate_equipment(size)
    assert len(rows) == size
    assert len({row["serial_number"] for row in rows}) == size
    assert rows[-1]["equipment_id"] == size


def test_same_seed_reproduces_entire_dataset():
    first = generate_equipment(150)
    reset_random()
    assert generate_equipment(150) == first


def test_units_do_not_share_state_with_each_other_or_catalog(rows):
    catalog_before = copy.deepcopy(MODEL_CATALOG)
    other_before = dict(rows[15])  # ten sam model, inny egzemplarz
    rows[0]["status"] = "rented"
    rows[0]["daily_rate"] = Decimal("1.00")
    rows[0]["name"] = "zmieniona nazwa"
    assert rows[15] == other_before
    assert MODEL_CATALOG == catalog_before


def test_shared_sql_writer_accepts_equipment(rows):
    sql = sql_insert("equipment", rows)
    assert sql.startswith("INSERT INTO equipment (")
    assert sql.count("\n  (") == 150
    assert "NULL" not in sql
    assert "_retired_date" not in sql  # pomocniczy klucz nie trafia do bazy
    assert sql.endswith(";\n")
