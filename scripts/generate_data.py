"""Generuje sql/02_data.sql z danymi do wszystkich tabel."""


import argparse
from pathlib import Path

from common import BUSINESS_START, COLUMNS, SEED, TODAY, reset_random, sql_insert, sql_setval
from gen_customers import generate_customers
from gen_equipment import assign_final_statuses, generate_equipment
from gen_rentals import generate_rentals

N_CUSTOMERS = 200
N_EQUIPMENT = 150
N_RENTALS = 1000

DEFAULT_OUT = Path(__file__).resolve().parent.parent / "sql" / "02_data.sql"


def generate_all() -> dict[str, list[dict]]:
    """Generuje wszystkie tabele od początkowego stanu losowania (zawsze te same dane)."""
    reset_random()
    customers = generate_customers(N_CUSTOMERS)                      # Osoba 1
    equipment = generate_equipment(N_EQUIPMENT)                      # Osoba 2
    rentals, items, payments = generate_rentals(customers, equipment, N_RENTALS)  # Osoba 3
    assign_final_statuses(equipment)                                 # Osoba 2
    # generate_rentals ("rented") i assign_final_statuses ("maintenance", "retired")
    # zmieniają statusy bezpośrednio w słownikach equipment, dlatego zapis do pliku
    # jest dopiero po wygenerowaniu wszystkiego.
    return {
        "customers": customers,
        "equipment": equipment,
        "rentals": rentals,
        "rental_items": items,
        "payments": payments,
    }


def render_sql(data: dict[str, list[dict]]) -> str:
    """Zamienia wygenerowane tabele na treść pliku sql/02_data.sql."""
    parts = [
        "-- Wygenerowane przez scripts/generate_data.py, nie edytować ręcznie.\n"
        f"-- Ziarno: {SEED}, data odniesienia: {TODAY}\n"
        f"-- Rozpoczęcie działalności: {BUSINESS_START}\n\n"
        "BEGIN;\n"
    ]
    for table in COLUMNS:  # kolejność zgodna z kluczami obcymi
        parts.append(f"\n-- ===== {table} =====\n")
        parts.append(sql_insert(table, data[table]))
    parts.append("\n-- ===== sekwencje =====\n")
    parts.extend(sql_setval(table) for table in COLUMNS)
    parts.append("\nCOMMIT;\n")
    return "".join(parts)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="plik wynikowy")
    args = parser.parse_args()

    data = generate_all()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(render_sql(data), encoding="utf-8")

    for table, rows in data.items():
        print(f"{table:<13} {len(rows):>6} wierszy")
    print(f"Zapisano: {args.out}")


if __name__ == "__main__":
    main()
