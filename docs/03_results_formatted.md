# Wyniki zapytań sprawdzających — `sql/03_queries.sql`

**Wypożyczalnia sprzętu elektronicznego: zapytania sprawdzające działanie bazy (etap 03.12).**

Uruchomienie (po załadowaniu 01_schema.sql i 02_data.sql):
```powershell
psql -d wypozyczalnia -a -f sql/03_queries.sql > docs/03_results.txt 2>&1
```

"Dzisiaj" w danych to 26.11.2026 (stała TODAY z generatora),
dlatego zamiast CURRENT_DATE używamy DATE '2026-11-26'.

Data zwrotu jest zapisywana osobno dla każdej pozycji
(rental_items.return_date). Wypożyczenie jest w toku, dopóki któraś
jego nieanulowana pozycja ma return_date = NULL.

## Podsumowanie

| Test | Opis | Wynik |
|---|---|---|
| [A1](#a1) | Liczba rekordów w tabelach | 5 wierszy |
| [A2](#a2) | Typy wyliczeniowe (ENUM) i ich wartości | 3 wiersze |
| [A3](#a3) | Więzy w schemacie (PRIMARY KEY, FOREIGN KEY, UNIQUE) | 13 wierszy |
| [B1](#b1) | Ten sam egzemplarz wypożyczony dwa razy jednocześnie | ✅ 0 wierszy |
| [B2](#b2) | Status 'rented' niezgodny z niezwróconymi pozycjami | ✅ 0 wierszy |
| [B3](#b3) | Kary niezgodne ze wzorem: dni spóźnienia × daily_rate × 1,5 | ✅ 0 wierszy |
| [B4](#b4) | Niepoprawne daty: termin nie po dniu wypożyczenia, zwrot pozycji przed wypożyczeniem albo po dacie odniesienia, anulowana pozycja z datą zwrotu | ✅ 0 wierszy |
| [B5](#b5) | Wypożyczenie przed rejestracją klienta albo przed zakupem sprzętu | ✅ 0 wierszy |
| [B6](#b6) | Anulowane wypożyczenie z nieanulowaną pozycją | ✅ 0 wierszy |
| [B7](#b7) | Stawka lub kaucja w pozycji różna od cennika sprzętu | ✅ 0 wierszy |
| [B8](#b8) | Format danych klientów: telefon (opcjonalny +, 9-15 cyfr), e-mail, NIP (10 cyfr, cyfra kontrolna z wagami 6,5,7,2,3,4,5,6,7) | ✅ 0 wierszy |
| [B9](#b9) | Płatność z kwotą <= 0 albo przy anulowanym wypożyczeniu | ✅ 0 wierszy |
| [B10](#b10) | Zwroty kaucji niezgodne ze zwróconymi pozycjami | ✅ 0 wierszy |
| [C1](#c1) | UNIQUE: drugi klient z tym samym e-mailem | ✅ ERROR (oczekiwany) |
| [C2](#c2) | FOREIGN KEY: wypożyczenie dla nieistniejącego klienta | ✅ ERROR (oczekiwany) |
| [C3](#c3) | ON DELETE RESTRICT: usunięcie klienta, który ma wypożyczenia | ✅ ERROR (oczekiwany) |
| [C4](#c4) | ON DELETE CASCADE: usunięcie anulowanego wypożyczenia (bez płatności) usuwa też jego pozycje | pozycje_przed = 1724 → pozycje_po = 1721 |
| [C5](#c5) | ENUM: niedozwolona wartość statusu sprzętu | ✅ ERROR (oczekiwany) |
| [C6](#c6) | NOT NULL: sprzęt bez wymaganej daty zakupu | ✅ ERROR (oczekiwany) |
| [C7](#c7) | DEFAULT i sekwencja (setval): nowy klient bez id i bez daty rejestracji | customer_id = 202, registration_date = 2026-12-03 |
| [C8](#c8) | Brak warunków CHECK (dodawane 10.12): ujemna kwota płatności | INSERT 0 1 |
| [D1](#d1) | Wypożyczenia w toku po terminie: kto przetrzymuje sprzęt | 10 wierszy |
| [D2](#d2) | Przychód miesięcznie: opłaty za wypożyczenie i kary | 25 wierszy |
| [D3](#d3) | Liczba pozycji i przychód wg kategorii sprzętu | 5 wierszy |
| [D4](#d4) | TOP 5 najczęściej wypożyczanych modeli | 5 wierszy |
| [D5](#d5) | TOP 10 klientów wg wydanej kwoty (opłaty + kary, bez kaucji) | 10 wierszy |
| [D6](#d6) | Klienci firmowi i prywatni: liczba klientów i wypożyczeń | 2 wiersze |
| [D7](#d7) | Udział metod płatności | 4 wiersze |
| [D8](#d8) | Punktualność zwrotów pozycji i łączna suma kar | 1 wiersz |
| [D9](#d9) | Aktualny stan sprzętu wg kategorii | 5 wierszy |
| [D10](#d10) | Stan wypożyczeń wyliczany z pozycji, w tym zwroty częściowe | 3 wiersze |

---

## A. Uruchomienie bazy

<a id="a1"></a>

### A1. Liczba rekordów w tabelach

**Oczekiwane:** customers 200, equipment 150, rentals 1000, rental_items 1724, payments 3038

```sql
SELECT 'customers' AS tabela, count(*) FROM customers
UNION ALL SELECT 'equipment', count(*) FROM equipment
UNION ALL SELECT 'rentals', count(*) FROM rentals
UNION ALL SELECT 'rental_items', count(*) FROM rental_items
UNION ALL SELECT 'payments', count(*) FROM payments;
```

**Wynik:**

```text
    tabela    | count 
--------------+-------
 customers    |   200
 equipment    |   150
 rentals      |  1000
 rental_items |  1724
 payments     |  3038
(5 rows)
```

<a id="a2"></a>

### A2. Typy wyliczeniowe (ENUM) i ich wartości

```sql
SELECT t.typname AS typ,
       string_agg(e.enumlabel, ', ' ORDER BY e.enumsortorder) AS wartosci
FROM pg_type t
JOIN pg_enum e ON e.enumtypid = t.oid
GROUP BY t.typname
ORDER BY t.typname;
```

**Wynik:**

```text
       typ        |                   wartosci                   
------------------+----------------------------------------------
 equipment_status | available, rented, maintenance, retired
 payment_method   | cash, card, bank_transfer, blik
 payment_type     | rental_fee, deposit, deposit_refund, penalty
(3 rows)
```

<a id="a3"></a>

### A3. Więzy w schemacie (PRIMARY KEY, FOREIGN KEY, UNIQUE)

```sql
SELECT conrelid::regclass AS tabela,
       conname AS nazwa,
       pg_get_constraintdef(oid) AS definicja
FROM pg_constraint
WHERE connamespace = 'public'::regnamespace
ORDER BY conrelid::regclass::text, contype, conname;
```

**Wynik:**

```text
    tabela    |               nazwa               |                                    definicja                                     
--------------+-----------------------------------+----------------------------------------------------------------------------------
 customers    | customers_pkey                    | PRIMARY KEY (customer_id)
 customers    | customers_email_key               | UNIQUE (email)
 customers    | customers_nip_key                 | UNIQUE (nip)
 equipment    | equipment_pkey                    | PRIMARY KEY (equipment_id)
 equipment    | equipment_serial_number_key       | UNIQUE (serial_number)
 payments     | payments_rental_id_fkey           | FOREIGN KEY (rental_id) REFERENCES rentals(rental_id) ON DELETE RESTRICT
 payments     | payments_pkey                     | PRIMARY KEY (payment_id)
 rental_items | rental_items_equipment_id_fkey    | FOREIGN KEY (equipment_id) REFERENCES equipment(equipment_id) ON DELETE RESTRICT
 rental_items | rental_items_rental_id_fkey       | FOREIGN KEY (rental_id) REFERENCES rentals(rental_id) ON DELETE CASCADE
 rental_items | rental_items_pkey                 | PRIMARY KEY (rental_item_id)
 rental_items | rental_items_rental_equipment_key | UNIQUE (rental_id, equipment_id)
 rentals      | rentals_customer_id_fkey          | FOREIGN KEY (customer_id) REFERENCES customers(customer_id) ON DELETE RESTRICT
 rentals      | rentals_pkey                      | PRIMARY KEY (rental_id)
(13 rows)
```

---

## B. Spójność danych z regułami biznesowymi

> Każde zapytanie powinno zwrócić 0 wierszy.

<a id="b1"></a>

### B1. Ten sam egzemplarz wypożyczony dwa razy jednocześnie

(okres pozycji: od wypożyczenia do zwrotu TEJ pozycji)

**Oczekiwane:** 0 wierszy

```sql
WITH s AS (
    SELECT ri.equipment_id, r.rental_id,
           tsrange(r.rental_date, COALESCE(ri.return_date, 'infinity'), '[)') AS okres
    FROM rental_items ri
    JOIN rentals r USING (rental_id)
    WHERE NOT ri.is_cancelled AND NOT r.is_cancelled
)
SELECT a.equipment_id, a.rental_id AS wypozyczenie_1, b.rental_id AS wypozyczenie_2
FROM s a
JOIN s b ON a.equipment_id = b.equipment_id
        AND a.rental_id < b.rental_id
        AND a.okres && b.okres;
```

**Wynik:**

```text
 equipment_id | wypozyczenie_1 | wypozyczenie_2 
--------------+----------------+----------------
(0 rows)
```

<a id="b2"></a>

### B2. Status 'rented' niezgodny z niezwróconymi pozycjami

**Oczekiwane:** 0 wierszy

```sql
SELECT e.equipment_id, e.status
FROM equipment e
WHERE (e.status = 'rented') <> EXISTS (
    SELECT 1
    FROM rental_items ri
    JOIN rentals r USING (rental_id)
    WHERE ri.equipment_id = e.equipment_id
      AND NOT ri.is_cancelled
      AND NOT r.is_cancelled
      AND ri.return_date IS NULL
);
```

**Wynik:**

```text
 equipment_id | status 
--------------+--------
(0 rows)
```

<a id="b3"></a>

### B3. Kary niezgodne ze wzorem: dni spóźnienia × daily_rate × 1,5

(spóźnienie = data zwrotu pozycji względem rentals.due_date; kara jest NULL dokładnie wtedy, gdy pozycja nie ma return_date)

**Oczekiwane:** 0 wierszy

```sql
SELECT ri.rental_item_id, ri.return_date, ri.penalty
FROM rental_items ri
JOIN rentals r USING (rental_id)
WHERE (ri.return_date IS NOT NULL
       AND ri.penalty IS DISTINCT FROM
           round(GREATEST(0, ri.return_date::date - r.due_date) * ri.daily_rate * 1.5, 2))
   OR (ri.return_date IS NULL AND ri.penalty IS NOT NULL);
```

**Wynik:**

```text
 rental_item_id | return_date | penalty 
----------------+-------------+---------
(0 rows)
```

<a id="b4"></a>

### B4. Niepoprawne daty: termin nie po dniu wypożyczenia, zwrot pozycji przed wypożyczeniem albo po dacie odniesienia, anulowana pozycja z datą zwrotu

**Oczekiwane:** 0 wierszy

```sql
SELECT r.rental_id, NULL::integer AS rental_item_id, 'termin nie po dniu wypozyczenia' AS problem
FROM rentals r
WHERE r.due_date <= r.rental_date::date
UNION ALL
SELECT ri.rental_id, ri.rental_item_id,
       CASE WHEN ri.is_cancelled THEN 'anulowana pozycja z data zwrotu'
            WHEN ri.return_date < r.rental_date THEN 'zwrot przed wypozyczeniem'
            ELSE 'zwrot po dacie odniesienia' END
FROM rental_items ri
JOIN rentals r USING (rental_id)
WHERE ri.return_date IS NOT NULL
  AND (ri.is_cancelled
       OR ri.return_date < r.rental_date
       OR ri.return_date >= TIMESTAMP '2026-11-26 00:00:00');
```

**Wynik:**

```text
 rental_id | rental_item_id | problem 
-----------+----------------+---------
(0 rows)
```

<a id="b5"></a>

### B5. Wypożyczenie przed rejestracją klienta albo przed zakupem sprzętu

**Oczekiwane:** 0 wierszy

```sql
SELECT r.rental_id, 'przed rejestracja klienta' AS problem
FROM rentals r
JOIN customers c USING (customer_id)
WHERE r.rental_date::date < c.registration_date
UNION ALL
SELECT ri.rental_id, 'przed zakupem sprzetu'
FROM rental_items ri
JOIN rentals r USING (rental_id)
JOIN equipment e USING (equipment_id)
WHERE r.rental_date::date <= e.purchase_date;
```

**Wynik:**

```text
 rental_id | problem 
-----------+---------
(0 rows)
```

<a id="b6"></a>

### B6. Anulowane wypożyczenie z nieanulowaną pozycją

**Oczekiwane:** 0 wierszy

```sql
SELECT ri.rental_item_id, ri.rental_id
FROM rental_items ri
JOIN rentals r USING (rental_id)
WHERE r.is_cancelled AND NOT ri.is_cancelled;
```

**Wynik:**

```text
 rental_item_id | rental_id 
----------------+-----------
(0 rows)
```

<a id="b7"></a>

### B7. Stawka lub kaucja w pozycji różna od cennika sprzętu

**Oczekiwane:** 0 wierszy

```sql
SELECT ri.rental_item_id, ri.daily_rate, e.daily_rate AS cennik_stawka,
       ri.deposit, e.deposit AS cennik_kaucja
FROM rental_items ri
JOIN equipment e USING (equipment_id)
WHERE ri.daily_rate <> e.daily_rate OR ri.deposit <> e.deposit;
```

**Wynik:**

```text
 rental_item_id | daily_rate | cennik_stawka | deposit | cennik_kaucja 
----------------+------------+---------------+---------+---------------
(0 rows)
```

<a id="b8"></a>

### B8. Format danych klientów: telefon (opcjonalny +, 9-15 cyfr), e-mail, NIP (10 cyfr, cyfra kontrolna z wagami 6,5,7,2,3,4,5,6,7)

**Oczekiwane:** 0 wierszy

```sql
SELECT customer_id, phone_number, email, nip
FROM customers
WHERE phone_number !~ '^\+?\d{9,15}$'
   OR email !~ '^[^@\s]+@[^@\s]+\.[^@\s]+$'
   OR (nip IS NOT NULL AND (
          nip !~ '^\d{10}$'
       OR (  substr(nip, 1, 1)::int * 6 + substr(nip, 2, 1)::int * 5
           + substr(nip, 3, 1)::int * 7 + substr(nip, 4, 1)::int * 2
           + substr(nip, 5, 1)::int * 3 + substr(nip, 6, 1)::int * 4
           + substr(nip, 7, 1)::int * 5 + substr(nip, 8, 1)::int * 6
           + substr(nip, 9, 1)::int * 7) % 11 <> substr(nip, 10, 1)::int
   ));
```

**Wynik:**

```text
 customer_id | phone_number | email | nip 
-------------+--------------+-------+-----
(0 rows)
```

<a id="b9"></a>

### B9. Płatność z kwotą <= 0 albo przy anulowanym wypożyczeniu

**Oczekiwane:** 0 wierszy

```sql
SELECT p.payment_id, p.rental_id, p.amount, p.type
FROM payments p
JOIN rentals r USING (rental_id)
WHERE p.amount <= 0 OR r.is_cancelled;
```

**Wynik:**

```text
 payment_id | rental_id | amount | type 
------------+-----------+--------+------
(0 rows)
```

<a id="b10"></a>

### B10. Zwroty kaucji niezgodne ze zwróconymi pozycjami

(przy zwrotach częściowych kaucja wraca w kilku płatnościach; ich suma ma być równa kaucjom zwróconych pozycji)

**Oczekiwane:** 0 wierszy

```sql
SELECT r.rental_id,
       COALESCE(p.zwrocono, 0) AS zwrocona_kaucja,
       COALESCE(i.kaucje, 0)   AS kaucje_zwroconych_pozycji
FROM rentals r
LEFT JOIN (SELECT rental_id, sum(amount) AS zwrocono
           FROM payments WHERE type = 'deposit_refund'
           GROUP BY rental_id) p USING (rental_id)
LEFT JOIN (SELECT rental_id, sum(deposit) AS kaucje
           FROM rental_items WHERE return_date IS NOT NULL
           GROUP BY rental_id) i USING (rental_id)
WHERE COALESCE(p.zwrocono, 0) <> COALESCE(i.kaucje, 0);
```

**Wynik:**

```text
 rental_id | zwrocona_kaucja | kaucje_zwroconych_pozycji 
-----------+-----------------+---------------------------
(0 rows)
```

---

## C. Więzy w akcji (testy negatywne)

> Każdy test jest w BEGIN ... ROLLBACK, więc dane się nie zmieniają. Komunikat ERROR jest tu OCZEKIWANYM wynikiem.

<a id="c1"></a>

### C1. UNIQUE: drugi klient z tym samym e-mailem

**Oczekiwane:** ERROR: duplicate key value violates unique constraint

```sql
BEGIN;
INSERT INTO customers (first_name, last_name, address, phone_number, email)
SELECT 'Jan', 'Testowy', 'ul. Testowa 1, 00-001 Warszawa', '123456789', email
FROM customers
WHERE customer_id = 1;
```

**Wynik:**

```text
psql:sql/03_queries.sql:193: ERROR:  duplicate key value violates unique constraint "customers_email_key"
DETAIL:  Key (email)=(wojsa.melania@onet.pl) already exists.
```

```sql
ROLLBACK;
```

<a id="c2"></a>

### C2. FOREIGN KEY: wypożyczenie dla nieistniejącego klienta

**Oczekiwane:** ERROR: ... violates foreign key constraint

```sql
BEGIN;
INSERT INTO rentals (customer_id, due_date) VALUES (99999, DATE '2026-12-31');
```

**Wynik:**

```text
psql:sql/03_queries.sql:199: ERROR:  insert or update on table "rentals" violates foreign key constraint "rentals_customer_id_fkey"
DETAIL:  Key (customer_id)=(99999) is not present in table "customers".
```

```sql
ROLLBACK;
```

<a id="c3"></a>

### C3. ON DELETE RESTRICT: usunięcie klienta, który ma wypożyczenia

**Oczekiwane:** ERROR: update or delete ... violates foreign key constraint

```sql
BEGIN;
DELETE FROM customers WHERE customer_id = (SELECT min(customer_id) FROM rentals);
```

**Wynik:**

```text
psql:sql/03_queries.sql:205: ERROR:  update or delete on table "customers" violates foreign key constraint "rentals_customer_id_fkey" on table "rentals"
DETAIL:  Key (customer_id)=(1) is still referenced from table "rentals".
```

```sql
ROLLBACK;
```

<a id="c4"></a>

### C4. ON DELETE CASCADE: usunięcie anulowanego wypożyczenia (bez płatności) usuwa też jego pozycje

**Oczekiwane:** pozycje_po < pozycje_przed

```sql
BEGIN;
SELECT count(*) AS pozycje_przed FROM rental_items;
```

**Wynik:**

```text
 pozycje_przed 
---------------
          1724
(1 row)
```

```sql
DELETE FROM rentals
WHERE rental_id = (SELECT min(rental_id) FROM rentals WHERE is_cancelled);
```

**Wynik:**

```text
DELETE 1
```

```sql
SELECT count(*) AS pozycje_po FROM rental_items;
```

**Wynik:**

```text
 pozycje_po 
------------
       1721
(1 row)
```

```sql
ROLLBACK;
```

<a id="c5"></a>

### C5. ENUM: niedozwolona wartość statusu sprzętu

**Oczekiwane:** ERROR: invalid input value for enum equipment_status

```sql
BEGIN;
UPDATE equipment SET status = 'broken' WHERE equipment_id = 1;
```

**Wynik:**

```text
psql:sql/03_queries.sql:221: ERROR:  invalid input value for enum equipment_status: "broken"
LINE 1: UPDATE equipment SET status = 'broken' WHERE equipment_id = ...
                                      ^
```

```sql
ROLLBACK;
```

<a id="c6"></a>

### C6. NOT NULL: sprzęt bez wymaganej daty zakupu

**Oczekiwane:** ERROR: null value in column "purchase_date" ... violates not-null constraint

```sql
BEGIN;
INSERT INTO equipment (name, category, manufacturer, serial_number, daily_rate)
VALUES ('Testowy laptop', 'laptop', 'Test', 'TEST-NOT-NULL', 10.00);
```

**Wynik:**

```text
psql:sql/03_queries.sql:228: ERROR:  null value in column "purchase_date" of relation "equipment" violates not-null constraint
DETAIL:  Failing row contains (151, Testowy laptop, laptop, Test, TEST-NOT-NULL, null, 10.00, 0.00, available, null).
```

```sql
ROLLBACK;
```

<a id="c7"></a>

### C7. DEFAULT i sekwencja (setval): nowy klient bez id i bez daty rejestracji

**Oczekiwane:** customer_id = 202, registration_date = dzisiejsza data

```sql
BEGIN;
INSERT INTO customers (first_name, last_name, address, phone_number, email)
VALUES ('Jan', 'Testowy', 'ul. Testowa 1, 00-001 Warszawa', '123456789',
        'jan.testowy@example.com')
RETURNING customer_id, registration_date;
```

**Wynik:**

```text
 customer_id | registration_date 
-------------+-------------------
         202 | 2026-12-03
(1 row)
INSERT 0 1
```

```sql
ROLLBACK;
```

<a id="c8"></a>

### C8. Brak warunków CHECK (dodawane 10.12): ujemna kwota płatności

na razie PRZECHODZI. 10.12 ten sam test powinien zwrócić ERROR.

**Oczekiwane teraz:** INSERT 0 1

```sql
BEGIN;
INSERT INTO payments (rental_id, amount, method, type)
VALUES (1, -5.00, 'cash', 'penalty');
```

**Wynik:**

```text
INSERT 0 1
```

```sql
ROLLBACK;
```

---

## D. Zapytania analityczne (baza w praktyce)

<a id="d1"></a>

### D1. Wypożyczenia w toku po terminie: kto przetrzymuje sprzęt

(liczymy tylko pozycje, które jeszcze nie wróciły)

```sql
SELECT r.rental_id,
       c.first_name || ' ' || c.last_name AS klient,
       c.phone_number,
       r.due_date,
       DATE '2026-11-26' - r.due_date AS dni_po_terminie,
       count(*) AS niezwrocone_pozycje
FROM rentals r
JOIN customers c USING (customer_id)
JOIN rental_items ri USING (rental_id)
WHERE ri.return_date IS NULL
  AND NOT ri.is_cancelled
  AND NOT r.is_cancelled
  AND r.due_date < DATE '2026-11-26'
GROUP BY r.rental_id, c.customer_id
ORDER BY dni_po_terminie DESC;
```

**Wynik:**

```text
 rental_id |     klient      | phone_number |  due_date  | dni_po_terminie | niezwrocone_pozycje 
-----------+-----------------+--------------+------------+-----------------+---------------------
       926 | Marianna Doktór | 663250793    | 2026-10-19 |              38 |                   2
       932 | Norbert Kordus  | 663682022    | 2026-10-19 |              38 |                   1
       946 | Jan Fularczyk   | 781086427    | 2026-10-26 |              31 |                   3
       950 | Mieszko Padło   | 227662542    | 2026-10-27 |              30 |                   1
       967 | Apolonia Thiel  | +48512622136 | 2026-11-06 |              20 |                   1
       969 | Elżbieta Rogacz | +48573925962 | 2026-11-09 |              17 |                   1
       976 | Emil Wziątek    | 792146256    | 2026-11-10 |              16 |                   1
       983 | Igor Czerepak   | 660851786    | 2026-11-18 |               8 |                   1
       991 | Błażej Reich    | +48663613129 | 2026-11-20 |               6 |                   4
       992 | Anastazja Zawal | 787589367    | 2026-11-21 |               5 |                   1
(10 rows)
```

<a id="d2"></a>

### D2. Przychód miesięcznie: opłaty za wypożyczenie i kary

```sql
SELECT to_char(date_trunc('month', payment_date), 'YYYY-MM') AS miesiac,
       sum(amount) FILTER (WHERE type = 'rental_fee') AS oplaty,
       sum(amount) FILTER (WHERE type = 'penalty')    AS kary
FROM payments
GROUP BY 1
ORDER BY 1;
```

**Wynik:**

```text
 miesiac |  oplaty  |   kary   
---------+----------+----------
 2024-11 |  5395.00 |   202.50
 2024-12 | 31305.00 |  9180.00
 2025-01 | 27525.00 | 14092.50
 2025-02 | 26990.00 |  5235.00
 2025-03 | 27985.00 |  9900.00
 2025-04 | 23385.00 |  7777.50
 2025-05 | 43390.00 |  8235.00
 2025-06 | 17975.00 |  4567.50
 2025-07 | 33000.00 | 10477.50
 2025-08 | 37800.00 |  8190.00
 2025-09 | 25250.00 |  7350.00
 2025-10 | 31450.00 |  7657.50
 2025-11 | 27410.00 |  5317.50
 2025-12 | 36895.00 |  8842.50
 2026-01 | 27505.00 |   270.00
 2026-02 | 26740.00 | 15712.50
 2026-03 | 19900.00 |   555.00
 2026-04 | 35355.00 |  4342.50
 2026-05 | 24640.00 | 17182.50
 2026-06 | 21840.00 |  9870.00
 2026-07 | 25805.00 |  9195.00
 2026-08 | 29030.00 |  8010.00
 2026-09 | 20810.00 |  9907.50
 2026-10 | 41580.00 |  6937.50
 2026-11 | 22305.00 | 10440.00
(25 rows)
```

<a id="d3"></a>

### D3. Liczba pozycji i przychód wg kategorii sprzętu

```sql
SELECT e.category AS kategoria,
       count(*) AS pozycje,
       sum(ri.daily_rate * (r.due_date - r.rental_date::date)) AS przychod
FROM rental_items ri
JOIN rentals r USING (rental_id)
JOIN equipment e USING (equipment_id)
WHERE NOT ri.is_cancelled AND NOT r.is_cancelled
GROUP BY e.category
ORDER BY przychod DESC;
```

**Wynik:**

```text
 kategoria | pozycje | przychod  
-----------+---------+-----------
 drone     |     277 | 223640.00
 camera    |     343 | 192970.00
 projector |     324 | 125305.00
 laptop    |     326 |  95300.00
 console   |     316 |  54050.00
(5 rows)
```

<a id="d4"></a>

### D4. TOP 5 najczęściej wypożyczanych modeli

```sql
SELECT e.manufacturer AS producent, e.name AS model, count(*) AS ile_razy
FROM rental_items ri
JOIN equipment e USING (equipment_id)
WHERE NOT ri.is_cancelled
GROUP BY e.manufacturer, e.name
ORDER BY ile_razy DESC
LIMIT 5;
```

**Wynik:**

```text
 producent |           model            | ile_razy 
-----------+----------------------------+----------
 Nintendo  | Switch OLED                |      138
 Epson     | EF-12                      |      136
 Canon     | EOS R6                     |      129
 Lenovo    | ThinkPad T14 Gen 2 (Intel) |      119
 BenQ      | TH685                      |      117
(5 rows)
```

<a id="d5"></a>

### D5. TOP 10 klientów wg wydanej kwoty (opłaty + kary, bez kaucji)

```sql
SELECT c.customer_id,
       c.first_name || ' ' || c.last_name AS klient,
       CASE WHEN c.nip IS NULL THEN 'prywatny' ELSE 'firma' END AS typ,
       sum(p.amount) AS wydane
FROM payments p
JOIN rentals r USING (rental_id)
JOIN customers c USING (customer_id)
WHERE p.type IN ('rental_fee', 'penalty')
GROUP BY c.customer_id
ORDER BY wydane DESC
LIMIT 10;
```

**Wynik:**

```text
 customer_id |       klient        |   typ    |  wydane  
-------------+---------------------+----------+----------
           1 | Melania Wojsa       | prywatny | 34810.00
           2 | Adam Wypchło        | prywatny | 22845.00
           3 | Artur Nazarko       | prywatny | 21365.00
          21 | Piotr Rusnak        | prywatny | 20690.00
           8 | Krystyna Koczara    | firma    | 19905.00
           6 | Sara Flaga          | firma    | 18272.50
          10 | Krzysztof Majerczyk | prywatny | 17910.00
          13 | Kazimierz Piwowarek | prywatny | 17400.00
           4 | Natan Mironiuk      | firma    | 16895.00
          66 | Norbert Kordus      | prywatny | 16277.50
(10 rows)
```

<a id="d6"></a>

### D6. Klienci firmowi i prywatni: liczba klientów i wypożyczeń

```sql
SELECT CASE WHEN c.nip IS NULL THEN 'prywatni' ELSE 'firmy' END AS grupa,
       count(DISTINCT c.customer_id) AS klienci,
       count(r.rental_id) AS wypozyczenia
FROM customers c
LEFT JOIN rentals r USING (customer_id)
GROUP BY 1;
```

**Wynik:**

```text
  grupa   | klienci | wypozyczenia 
----------+---------+--------------
 firmy    |      40 |          213
 prywatni |     160 |          787
(2 rows)
```

<a id="d7"></a>

### D7. Udział metod płatności

```sql
SELECT method AS metoda,
       count(*) AS liczba,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS procent
FROM payments
GROUP BY method
ORDER BY liczba DESC;
```

**Wynik:**

```text
    metoda     | liczba | procent 
---------------+--------+---------
 card          |   1384 |    45.6
 blik          |    709 |    23.3
 cash          |    481 |    15.8
 bank_transfer |    464 |    15.3
(4 rows)
```

<a id="d8"></a>

### D8. Punktualność zwrotów pozycji i łączna suma kar

```sql
SELECT count(*) FILTER (WHERE ri.return_date::date <= r.due_date) AS pozycje_w_terminie,
       count(*) FILTER (WHERE ri.return_date::date >  r.due_date) AS pozycje_po_terminie,
       sum(ri.penalty) AS suma_kar
FROM rental_items ri
JOIN rentals r USING (rental_id)
WHERE ri.return_date IS NOT NULL;
```

**Wynik:**

```text
 pozycje_w_terminie | pozycje_po_terminie | suma_kar  
--------------------+---------------------+-----------
               1297 |                 269 | 199447.50
(1 row)
```

<a id="d9"></a>

### D9. Aktualny stan sprzętu wg kategorii

```sql
SELECT category AS kategoria,
       count(*) FILTER (WHERE status = 'available')   AS dostepne,
       count(*) FILTER (WHERE status = 'rented')      AS wypozyczone,
       count(*) FILTER (WHERE status = 'maintenance') AS serwis,
       count(*) FILTER (WHERE status = 'retired')     AS wycofane
FROM equipment
GROUP BY category
ORDER BY category;
```

**Wynik:**

```text
 kategoria | dostepne | wypozyczone | serwis | wycofane 
-----------+----------+-------------+--------+----------
 camera    |       19 |           8 |      1 |        2
 console   |       25 |           4 |      0 |        1
 drone     |       26 |           3 |      1 |        0
 laptop    |       24 |           2 |      3 |        1
 projector |       24 |           3 |      2 |        1
(5 rows)
```

<a id="d10"></a>

### D10. Stan wypożyczeń wyliczany z pozycji, w tym zwroty częściowe

- **zakończone:** wszystkie nieanulowane pozycje wróciły
- **w toku:** któraś nieanulowana pozycja nie ma return_date
- **częściowy zwrot:** pozycje wracały w różnym czasie albo część już wróciła

```sql
WITH stan AS (
    SELECT r.rental_id,
           r.is_cancelled,
           count(*) FILTER (WHERE NOT ri.is_cancelled AND ri.return_date IS NULL) AS niezwrocone,
           count(*) FILTER (WHERE NOT ri.is_cancelled AND ri.return_date IS NOT NULL) AS zwrocone,
           count(DISTINCT ri.return_date) FILTER (WHERE NOT ri.is_cancelled) AS rozne_daty_zwrotu
    FROM rentals r
    JOIN rental_items ri USING (rental_id)
    GROUP BY r.rental_id
)
SELECT CASE WHEN is_cancelled THEN 'anulowane'
            WHEN niezwrocone > 0 THEN 'w toku'
            ELSE 'zakonczone' END AS stan,
       count(*) AS wypozyczenia,
       count(*) FILTER (WHERE NOT is_cancelled
                          AND (rozne_daty_zwrotu > 1 OR (zwrocone > 0 AND niezwrocone > 0)))
           AS w_tym_zwrot_czesciowy
FROM stan
GROUP BY 1
ORDER BY 1;
```

**Wynik:**

```text
    stan    | wypozyczenia | w_tym_zwrot_czesciowy 
------------+--------------+-----------------------
 anulowane  |           59 |                     0
 w toku     |           13 |                     1
 zakonczone |          928 |                    43
(3 rows)
```
