"""Testy całego generatora i pliku sql/02_data.sql."""

import sys

from common import COLUMNS
from generate_data import (DEFAULT_OUT, N_CUSTOMERS, N_EQUIPMENT, N_RENTALS,
                           generate_all, main, render_sql)


def test_generate_all_is_reproducible():
    assert generate_all() == generate_all()


def test_generate_all_row_counts(dataset):
    assert len(dataset.customers) == N_CUSTOMERS
    assert len(dataset.equipment) == N_EQUIPMENT
    assert len(dataset.rentals) == N_RENTALS


def test_render_sql_structure():
    sql = render_sql({table: [] for table in COLUMNS})
    assert sql.startswith("-- Wygenerowane przez scripts/generate_data.py")
    assert "\nBEGIN;\n" in sql and sql.endswith("\nCOMMIT;\n")
    # tabele w kolejności zgodnej z kluczami obcymi
    positions = [sql.index(f"-- ===== {table} =====") for table in COLUMNS]
    assert positions == sorted(positions)
    assert sql.count("SELECT setval(") == len(COLUMNS)


def test_committed_data_file_is_up_to_date(tmp_path, monkeypatch):
    out = tmp_path / "02_data.sql"
    monkeypatch.setattr(sys, "argv", ["generate_data.py", "--out", str(out)])
    main()
    # porównanie jako bool: przy różnicy pytest nie wypisuje całego pliku (~450 KB)
    same = out.read_text(encoding="utf-8") == DEFAULT_OUT.read_text(encoding="utf-8")
    assert same, "sql/02_data.sql jest nieaktualny, uruchom: python scripts/generate_data.py"
