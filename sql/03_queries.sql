-- =====================================================================
-- Wypożyczalnia sprzętu elektronicznego: zapytania sprawdzające
-- działanie bazy (etap 03.12).
--
-- Uruchomienie (po załadowaniu 01_schema.sql i 02_data.sql):
--   psql -d wypozyczalnia -a -f sql/03_queries.sql > docs/03_wyniki.txt 2>&1
--
-- "Dzisiaj" w danych to 26.11.2026 (stała TODAY z generatora),
-- dlatego zamiast CURRENT_DATE używamy DATE '2026-11-26'.
-- =====================================================================


-- =====================================================================
-- A. URUCHOMIENIE BAZY
-- =====================================================================

-- A1. Liczba rekordów w tabelach
--     Oczekiwane: customers 200, equipment 150, rentals 1000,
--                 rental_items 1717, payments 3042
SELECT 'customers' AS tabela, count(*) FROM customers
UNION ALL SELECT 'equipment', count(*) FROM equipment
UNION ALL SELECT 'rentals', count(*) FROM rentals
UNION ALL SELECT 'rental_items', count(*) FROM rental_items
UNION ALL SELECT 'payments', count(*) FROM payments;

-- A2. Typy wyliczeniowe (ENUM) i ich wartości
SELECT t.typname AS typ,
       string_agg(e.enumlabel, ', ' ORDER BY e.enumsortorder) AS wartosci
FROM pg_type t
JOIN pg_enum e ON e.enumtypid = t.oid
GROUP BY t.typname
ORDER BY t.typname;

-- A3. Więzy w schemacie (PRIMARY KEY, FOREIGN KEY, UNIQUE)
SELECT conrelid::regclass AS tabela,
       conname AS nazwa,
       pg_get_constraintdef(oid) AS definicja
FROM pg_constraint
WHERE connamespace = 'public'::regnamespace
ORDER BY conrelid::regclass::text, contype, conname;


-- =====================================================================
-- B. SPÓJNOŚĆ DANYCH Z REGUŁAMI BIZNESOWYMI
--    Każde zapytanie powinno zwrócić 0 wierszy.
-- =====================================================================

-- B1. Ten sam egzemplarz wypożyczony dwa razy jednocześnie
--     Oczekiwane: 0 wierszy
WITH s AS (
    SELECT ri.equipment_id, r.rental_id,
           tsrange(r.rental_date, COALESCE(r.return_date, 'infinity'), '[)') AS okres
    FROM rental_items ri
    JOIN rentals r USING (rental_id)
    WHERE NOT ri.is_cancelled AND NOT r.is_cancelled
)
SELECT a.equipment_id, a.rental_id AS wypozyczenie_1, b.rental_id AS wypozyczenie_2
FROM s a
JOIN s b ON a.equipment_id = b.equipment_id
        AND a.rental_id < b.rental_id
        AND a.okres && b.okres;

-- B2. Status 'rented' niezgodny z otwartymi wypożyczeniami
--     Oczekiwane: 0 wierszy
SELECT e.equipment_id, e.status
FROM equipment e
WHERE (e.status = 'rented') <> EXISTS (
    SELECT 1
    FROM rental_items ri
    JOIN rentals r USING (rental_id)
    WHERE ri.equipment_id = e.equipment_id
      AND NOT ri.is_cancelled
      AND NOT r.is_cancelled
      AND r.return_date IS NULL
);

-- B3. Kary niezgodne ze wzorem: dni spóźnienia × daily_rate × 1,5
--     (dla anulowanych i niezwróconych pozycji kara ma być NULL)
--     Oczekiwane: 0 wierszy
SELECT ri.rental_item_id, ri.penalty
FROM rental_items ri
JOIN rentals r USING (rental_id)
WHERE (NOT ri.is_cancelled AND r.return_date IS NOT NULL
       AND ri.penalty IS DISTINCT FROM
           round(GREATEST(0, r.return_date::date - r.due_date) * ri.daily_rate * 1.5, 2))
   OR ((ri.is_cancelled OR r.return_date IS NULL) AND ri.penalty IS NOT NULL);

-- B4. Niepoprawne daty wypożyczeń: termin nie po dniu wypożyczenia,
--     zwrot przed wypożyczeniem, anulowane z datą zwrotu
--     Oczekiwane: 0 wierszy
SELECT rental_id, rental_date, due_date, return_date, is_cancelled
FROM rentals
WHERE due_date <= rental_date::date
   OR return_date < rental_date
   OR (is_cancelled AND return_date IS NOT NULL);

-- B5. Wypożyczenie przed rejestracją klienta albo przed zakupem sprzętu
--     Oczekiwane: 0 wierszy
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

-- B6. Anulowane wypożyczenie z nieanulowaną pozycją
--     Oczekiwane: 0 wierszy
SELECT ri.rental_item_id, ri.rental_id
FROM rental_items ri
JOIN rentals r USING (rental_id)
WHERE r.is_cancelled AND NOT ri.is_cancelled;

-- B7. Stawka lub kaucja w pozycji różna od cennika sprzętu
--     Oczekiwane: 0 wierszy
SELECT ri.rental_item_id, ri.daily_rate, e.daily_rate AS cennik_stawka,
       ri.deposit, e.deposit AS cennik_kaucja
FROM rental_items ri
JOIN equipment e USING (equipment_id)
WHERE ri.daily_rate <> e.daily_rate OR ri.deposit <> e.deposit;

-- B8. Format danych klientów: telefon (opcjonalny +, 9-15 cyfr),
--     e-mail, NIP (10 cyfr, cyfra kontrolna z wagami 6,5,7,2,3,4,5,6,7)
--     Oczekiwane: 0 wierszy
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

-- B9. Płatność z kwotą <= 0 albo przy anulowanym wypożyczeniu
--     Oczekiwane: 0 wierszy
SELECT p.payment_id, p.rental_id, p.amount, p.type
FROM payments p
JOIN rentals r USING (rental_id)
WHERE p.amount <= 0 OR r.is_cancelled;


-- =====================================================================
-- C. WIĘZY W AKCJI (testy negatywne)
--    Każdy test jest w BEGIN ... ROLLBACK, więc dane się nie zmieniają.
--    Komunikat ERROR jest tu OCZEKIWANYM wynikiem.
-- =====================================================================

-- C1. UNIQUE: drugi klient z tym samym e-mailem
--     Oczekiwane: ERROR: duplicate key value violates unique constraint
BEGIN;
INSERT INTO customers (first_name, last_name, address, phone_number, email)
SELECT 'Jan', 'Testowy', 'ul. Testowa 1, 00-001 Warszawa', '123456789', email
FROM customers
WHERE customer_id = 1;
ROLLBACK;

-- C2. FOREIGN KEY: wypożyczenie dla nieistniejącego klienta
--     Oczekiwane: ERROR: ... violates foreign key constraint
BEGIN;
INSERT INTO rentals (customer_id, due_date) VALUES (99999, DATE '2026-12-31');
ROLLBACK;

-- C3. ON DELETE RESTRICT: usunięcie klienta, który ma wypożyczenia
--     Oczekiwane: ERROR: update or delete ... violates foreign key constraint
BEGIN;
DELETE FROM customers WHERE customer_id = (SELECT min(customer_id) FROM rentals);
ROLLBACK;

-- C4. ON DELETE CASCADE: usunięcie anulowanego wypożyczenia (bez płatności)
--     usuwa też jego pozycje
--     Oczekiwane: pozycje_po < pozycje_przed
BEGIN;
SELECT count(*) AS pozycje_przed FROM rental_items;
DELETE FROM rentals
WHERE rental_id = (SELECT min(rental_id) FROM rentals WHERE is_cancelled);
SELECT count(*) AS pozycje_po FROM rental_items;
ROLLBACK;

-- C5. ENUM: niedozwolona wartość statusu sprzętu
--     Oczekiwane: ERROR: invalid input value for enum equipment_status
BEGIN;
UPDATE equipment SET status = 'broken' WHERE equipment_id = 1;
ROLLBACK;

-- C6. NOT NULL: sprzęt bez wymaganej daty zakupu
--     Oczekiwane: ERROR: null value in column "purchase_date" ... violates not-null constraint
BEGIN;
INSERT INTO equipment (name, category, manufacturer, serial_number, daily_rate)
VALUES ('Testowy laptop', 'laptop', 'Test', 'TEST-NOT-NULL', 10.00);
ROLLBACK;

-- C7. DEFAULT i sekwencja (setval): nowy klient bez id i bez daty rejestracji
--     Oczekiwane: customer_id = 201, registration_date = dzisiejsza data
BEGIN;
INSERT INTO customers (first_name, last_name, address, phone_number, email)
VALUES ('Jan', 'Testowy', 'ul. Testowa 1, 00-001 Warszawa', '123456789',
        'jan.testowy@example.com')
RETURNING customer_id, registration_date;
ROLLBACK;

-- C8. Brak warunków CHECK (dodawane 10.12): ujemna kwota płatności
--     na razie PRZECHODZI. 10.12 ten sam test powinien zwrócić ERROR.
--     Oczekiwane teraz: INSERT 0 1
BEGIN;
INSERT INTO payments (rental_id, amount, method, type)
VALUES (1, -5.00, 'cash', 'penalty');
ROLLBACK;


-- =====================================================================
-- D. ZAPYTANIA ANALITYCZNE (baza w praktyce)
-- =====================================================================

-- D1. Wypożyczenia w toku po terminie: kto przetrzymuje sprzęt
SELECT r.rental_id,
       c.first_name || ' ' || c.last_name AS klient,
       c.phone_number,
       r.due_date,
       DATE '2026-11-26' - r.due_date AS dni_po_terminie
FROM rentals r
JOIN customers c USING (customer_id)
WHERE r.return_date IS NULL
  AND NOT r.is_cancelled
  AND r.due_date < DATE '2026-11-26'
ORDER BY dni_po_terminie DESC;

-- D2. Przychód miesięcznie: opłaty za wypożyczenie i kary
SELECT to_char(date_trunc('month', payment_date), 'YYYY-MM') AS miesiac,
       sum(amount) FILTER (WHERE type = 'rental_fee') AS oplaty,
       sum(amount) FILTER (WHERE type = 'penalty')    AS kary
FROM payments
GROUP BY 1
ORDER BY 1;

-- D3. Liczba pozycji i przychód wg kategorii sprzętu
SELECT e.category AS kategoria,
       count(*) AS pozycje,
       sum(ri.daily_rate * (r.due_date - r.rental_date::date)) AS przychod
FROM rental_items ri
JOIN rentals r USING (rental_id)
JOIN equipment e USING (equipment_id)
WHERE NOT ri.is_cancelled AND NOT r.is_cancelled
GROUP BY e.category
ORDER BY przychod DESC;

-- D4. TOP 5 najczęściej wypożyczanych modeli
SELECT e.manufacturer AS producent, e.name AS model, count(*) AS ile_razy
FROM rental_items ri
JOIN equipment e USING (equipment_id)
WHERE NOT ri.is_cancelled
GROUP BY e.manufacturer, e.name
ORDER BY ile_razy DESC
LIMIT 5;

-- D5. TOP 10 klientów wg wydanej kwoty (opłaty + kary, bez kaucji)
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

-- D6. Klienci firmowi i prywatni: liczba klientów i wypożyczeń
SELECT CASE WHEN c.nip IS NULL THEN 'prywatni' ELSE 'firmy' END AS grupa,
       count(DISTINCT c.customer_id) AS klienci,
       count(r.rental_id) AS wypozyczenia
FROM customers c
LEFT JOIN rentals r USING (customer_id)
GROUP BY 1;

-- D7. Udział metod płatności
SELECT method AS metoda,
       count(*) AS liczba,
       round(100.0 * count(*) / sum(count(*)) OVER (), 1) AS procent
FROM payments
GROUP BY method
ORDER BY liczba DESC;

-- D8. Punktualność zwrotów i łączna suma kar
SELECT count(*) FILTER (WHERE return_date::date <= due_date) AS w_terminie,
       count(*) FILTER (WHERE return_date::date >  due_date) AS po_terminie,
       (SELECT sum(penalty) FROM rental_items) AS suma_kar
FROM rentals
WHERE return_date IS NOT NULL;

-- D9. Aktualny stan sprzętu wg kategorii
SELECT category AS kategoria,
       count(*) FILTER (WHERE status = 'available')   AS dostepne,
       count(*) FILTER (WHERE status = 'rented')      AS wypozyczone,
       count(*) FILTER (WHERE status = 'maintenance') AS serwis,
       count(*) FILTER (WHERE status = 'retired')     AS wycofane
FROM equipment
GROUP BY category
ORDER BY category;
