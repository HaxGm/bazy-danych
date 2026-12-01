# Wypożyczalnia sprzętu elektronicznego

## Okres działalności i dane testowe

Firma rozpoczęła działalność 26.11.2024. Stała data odniesienia generatora to
26.11.2026, więc historia obejmuje dwa lata. Wspólna stała `BUSINESS_START`
w `scripts/common.py` określa najwcześniejszą datę rejestracji klienta i wypożyczenia.
Sprzęt mógł zostać kupiony przed otwarciem firmy, ale może być wypożyczony dopiero
od dnia następującego po zakupie i nie wcześniej niż w dniu rejestracji klienta.
Szczegóły w sekcji [Zasady generowania danych](#zasady-generowania-danych).

## Uruchomienie

Wymagania: Python 3.10 lub nowszy oraz PostgreSQL (sprawdzone na wersji 18).

```bash
# środowisko i zależności (Windows: .venv\Scripts\activate)
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# testy generatorów
python -m pytest

# ponowne wygenerowanie sql/02_data.sql (opcjonalne, plik jest w repozytorium)
python scripts/generate_data.py

# utworzenie bazy i wczytanie danych
createdb wypozyczalnia
psql -d wypozyczalnia -v ON_ERROR_STOP=1 -f sql/01_schema.sql
psql -d wypozyczalnia -v ON_ERROR_STOP=1 -f sql/02_data.sql
```

- Do samego wczytania danych Python nie jest potrzebny, bo `sql/02_data.sql` jest w repozytorium.
- `sql/01_schema.sql` najpierw usuwa istniejące tabele i typy, więc można go uruchamiać wielokrotnie.
- Generator jest deterministyczny (stałe ziarno i data odniesienia): każde uruchomienie
  daje identyczny plik. Po zmianie generatora trzeba wygenerować i zacommitować plik ponownie.

## Struktura repozytorium

| Ścieżka | Zawartość |
| --- | --- |
| `docs/schema.dbml`, `docs/schema.svg` | Schemat w formacie DBML i diagram ERD |
| `sql/01_schema.sql` | Typy wyliczeniowe i tabele |
| `sql/02_data.sql` | Wygenerowane dane (nie edytować ręcznie) |
| `scripts/common.py` | Ziarno, daty odniesienia, kolumny tabel, zapis do SQL |
| `scripts/gen_customers.py` | Klienci |
| `scripts/gen_equipment.py` | Katalog modeli i egzemplarze sprzętu |
| `scripts/gen_rentals.py` | Wypożyczenia, pozycje wypożyczeń i płatności |
| `scripts/generate_data.py` | Uruchamia generatory i zapisuje `sql/02_data.sql` |
| `tests/` | Testy generatorów (`pytest`); test `test_generate_data.py` sprawdza też, czy `sql/02_data.sql` jest aktualny |
| `pyproject.toml` | Konfiguracja `pytest` (katalog testów, ścieżka do `scripts/`) |

## Schemat bazy danych

![Diagram ERD](docs/schema.svg)

## Opis tabel i kolumn

### `customers`

Przechowuje informacje o klientach: osobach prywatnych i firmach.

| Nazwa kolumny | Opis | Typ | Warunki |
| --- | --- | --- | --- |
| `customer_id` | Unikalny identyfikator klienta. | `integer` | `PRIMARY KEY`, autoinkrementacja |
| `first_name` | Imię klienta. | `varchar(50)` | `NOT NULL` |
| `last_name` | Nazwisko klienta. | `varchar(50)` | `NOT NULL` |
| `address` | Adres zamieszkania klienta lub siedziby firmy. | `varchar(200)` | `NOT NULL` |
| `phone_number` | Numer telefonu klienta. | `varchar(20)` | `NOT NULL`, od 9 do 15 cyfr, opcjonalny `+` na początku |
| `email` | Adres e-mail klienta. | `varchar(100)` | `NOT NULL`, `UNIQUE`, poprawny format adresu e-mail |
| `nip` | Numer NIP, wypełniany tylko dla klientów biznesowych. | `varchar(10)` | Dopuszcza `NULL`, `UNIQUE`, 10 cyfr, poprawna cyfra kontrolna |
| `registration_date` | Data rejestracji klienta. | `date` | `NOT NULL`, `DEFAULT CURRENT_DATE` |

### `equipment`

Przechowuje informacje o sprzęcie. Jeden rekord oznacza jeden egzemplarz urządzenia.

| Nazwa kolumny | Opis | Typ | Warunki |
| --- | --- | --- | --- |
| `equipment_id` | Unikalny identyfikator egzemplarza sprzętu. | `integer` | `PRIMARY KEY`, autoinkrementacja |
| `name` | Nazwa modelu sprzętu. | `varchar(100)` | `NOT NULL` |
| `category` | Kategoria sprzętu, np. laptop, camera, projector, console, drone. | `varchar(50)` | `NOT NULL` |
| `manufacturer` | Producent sprzętu. | `varchar(50)` | `NOT NULL` |
| `serial_number` | Numer seryjny nadany przez producenta, zapobiegający dwukrotnemu wpisaniu tego samego egzemplarza. | `varchar(50)` | `NOT NULL`, `UNIQUE` |
| `description` | Opcjonalny opis techniczny sprzętu. | `text` | Dopuszcza `NULL` |
| `daily_rate` | Aktualna cena za dobę wypożyczenia, kopiowana do `rental_items` w chwili wypożyczenia. | `numeric(10,2)` | `NOT NULL`, `CHECK (daily_rate > 0)` |
| `deposit` | Kaucja pobierana przy wypożyczeniu i zwracana po oddaniu sprzętu. | `numeric(10,2)` | `NOT NULL`, `DEFAULT 0`, `CHECK (deposit >= 0)` |
| `status` | Aktualny stan sprzętu: `available`, `rented`, `maintenance`, `retired`. Sprzętu w stanie `retired` nie można przywrócić do obiegu. | `equipment_status` (enum) | `NOT NULL`, `DEFAULT 'available'` |
| `purchase_date` | Data zakupu egzemplarza. | `date` | `NOT NULL` |

### `rentals`

Przechowuje informacje o wypożyczeniach klientów. Jedno wypożyczenie może obejmować wiele egzemplarzy sprzętu.

| Nazwa kolumny | Opis | Typ | Warunki |
| --- | --- | --- | --- |
| `rental_id` | Unikalny identyfikator wypożyczenia. | `integer` | `PRIMARY KEY`, autoinkrementacja |
| `customer_id` | Identyfikator klienta, który wypożycza sprzęt. | `integer` | `NOT NULL`, `FOREIGN KEY` do `customers.customer_id`, `ON DELETE RESTRICT` |
| `rental_date` | Data i godzina wypożyczenia. | `timestamp(0)` | `NOT NULL`, `DEFAULT now()` |
| `due_date` | Planowana data zwrotu sprzętu. Po jej przekroczeniu naliczana jest kara. | `date` | `NOT NULL`, `CHECK (due_date > rental_date::date)` |
| `return_date` | Faktyczna data i godzina zwrotu. Wartość `NULL` oznacza, że sprzęt jeszcze nie wrócił. Wpisanie daty przywraca sprzęt do stanu `available` i nalicza karę za spóźnienie. | `timestamp(0)` | Dopuszcza `NULL`, `CHECK (return_date >= rental_date)` |
| `is_cancelled` | Informacja, czy wypożyczenie zostało anulowane. Anulowanie wypożyczenia anuluje jego pozycje i zwalnia sprzęt. | `boolean` | `NOT NULL`, `DEFAULT false`, anulowane wypożyczenie nie może mieć `return_date` |

### `rental_items`

Przechowuje pozycje wypożyczenia: egzemplarze sprzętu, stawki i kary. Łączy `rentals` i `equipment` w relacji wiele do wielu.

| Nazwa kolumny | Opis | Typ | Warunki |
| --- | --- | --- | --- |
| `rental_item_id` | Unikalny identyfikator pozycji wypożyczenia. | `integer` | `PRIMARY KEY`, autoinkrementacja |
| `rental_id` | Identyfikator wypożyczenia, do którego należy pozycja. | `integer` | `NOT NULL`, `FOREIGN KEY` do `rentals.rental_id`, `ON DELETE CASCADE`, `UNIQUE (rental_id, equipment_id)` |
| `equipment_id` | Identyfikator wypożyczonego egzemplarza sprzętu. Dodać można tylko sprzęt w stanie `available`; po dodaniu jego stan zmienia się na `rented`. | `integer` | `NOT NULL`, `FOREIGN KEY` do `equipment.equipment_id`, `ON DELETE RESTRICT`, `UNIQUE (rental_id, equipment_id)` |
| `daily_rate` | Stawka za dobę zapisana w chwili wypożyczenia. Późniejsza zmiana cennika nie zmienia rozliczenia. | `numeric(10,2)` | `NOT NULL`, `CHECK (daily_rate > 0)` |
| `deposit` | Kaucja zapisana w chwili wypożyczenia. | `numeric(10,2)` | `NOT NULL`, `DEFAULT 0`, `CHECK (deposit >= 0)` |
| `penalty` | Kara za spóźnienie, naliczana automatycznie przy zwrocie za każdy rozpoczęty dzień po `due_date`, w wysokości 1,5 × `daily_rate` danej pozycji (kara = liczba dni opóźnienia × `daily_rate` × 1,5). Zwrot w terminie daje `0`; `NULL` oznacza, że sprzęt jeszcze nie wrócił albo pozycja jest anulowana. | `numeric(10,2)` | Dopuszcza `NULL`, `CHECK (penalty >= 0)` |
| `return_notes` | Uwagi przy zwrocie, np. uszkodzenia. | `varchar(500)` | Dopuszcza `NULL` |
| `is_cancelled` | Informacja, czy pozycja została anulowana. Anulowanie pojedynczej pozycji zwalnia tylko przypisany jej sprzęt. | `boolean` | `NOT NULL`, `DEFAULT false` |

### `payments`

Przechowuje informacje o płatnościach powiązanych z wypożyczeniami.

| Nazwa kolumny | Opis | Typ | Warunki |
| --- | --- | --- | --- |
| `payment_id` | Unikalny identyfikator płatności. | `integer` | `PRIMARY KEY`, autoinkrementacja |
| `rental_id` | Identyfikator wypożyczenia, którego dotyczy płatność. | `integer` | `NOT NULL`, `FOREIGN KEY` do `rentals.rental_id`, `ON DELETE RESTRICT` |
| `payment_date` | Data i godzina płatności. | `timestamp(0)` | `NOT NULL`, `DEFAULT now()` |
| `amount` | Kwota płatności, zawsze dodatnia. Kierunek przepływu (wpłata lub zwrot) wynika z `type`. | `numeric(10,2)` | `NOT NULL`, `CHECK (amount > 0)` |
| `method` | Sposób płatności: `cash`, `card`, `bank_transfer`, `blik`. | `payment_method` (enum) | `NOT NULL` |
| `type` | Rodzaj płatności: `rental_fee`, `deposit`, `deposit_refund`, `penalty`. | `payment_type` (enum) | `NOT NULL` |

## Zasady generowania danych

Dane są fikcyjne (biblioteka Faker, lokalizacja `pl_PL`), ale spełniają reguły opisane
w tabelach powyżej. Ziarno (`SEED = 676767`) i data odniesienia (`TODAY = 26.11.2026`)
są stałymi w `scripts/common.py`.

| Tabela | Liczba wierszy |
| --- | ---: |
| `customers` | 200 |
| `equipment` | 150 |
| `rentals` | 1000 |
| `rental_items` | 1713 |
| `payments` | 3052 |

### Klienci

- Około 20% to klienci biznesowi z poprawnym numerem NIP (z cyfrą kontrolną); pozostali mają `nip = NULL`.
- Telefon ma 9 cyfr; około 30% numerów zapisano z prefiksem `+48`.
- E-mail powstaje z imienia i nazwiska (bez polskich znaków) i jest unikalny. Klienci biznesowi
  mają adres w domenie firmowej, pozostali w darmowej domenie pocztowej.
- Data rejestracji jest losowa z okresu działalności; `customer_id` rośnie razem z datą rejestracji.

### Sprzęt

- Katalog zawiera 15 rzeczywistych modeli, po 3 w kategoriach `laptop`, `camera`, `projector`,
  `console`, `drone`; każdy model ma 10 egzemplarzy. Ceny i numery seryjne (`TEST-…`) są fikcyjne.
- Data zakupu jest losowa z trzech lat przed datą odniesienia.
- Około 5% egzemplarzy ma status `maintenance`, a około 3% `retired`. Status `rented` mają
  egzemplarze w otwartych wypożyczeniach, pozostałe są `available`.
- Egzemplarz `retired` ma w generatorze datę wycofania (co najmniej 30 dni po zakupie i otwarciu
  firmy). Nie trafia ona do bazy, bo schemat nie ma takiej kolumny. Służy tylko temu, żeby
  wycofany sprzęt miał historię wypożyczeń zakończonych przed wycofaniem.

### Wypożyczenia

- Wypożyczenie zaczyna się w godzinach pracy (9:00–18:59) między otwarciem firmy a dniem
  przed datą odniesienia. Klient musi być już zarejestrowany, a sprzęt kupiony co najmniej dzień wcześniej.
- Planowany czas wypożyczenia to 1–14 dni. Wypożyczenie obejmuje 1–4 egzemplarze, najczęściej jeden.
- Ten sam egzemplarz nie może być w dwóch wypożyczeniach jednocześnie. Sprzęt w serwisie
  lub wycofany nie trafia do otwartych wypożyczeń.
- Około 5% wypożyczeń jest anulowanych: wszystkie ich pozycje są anulowane, nie mają daty zwrotu
  ani płatności. W około 8% pozostałych wypożyczeń z co najmniej dwiema pozycjami anulowana jest jedna pozycja.
- Około 20% zwrotów jest spóźnionych o 1–10 dni; pozostałe wracają najpóźniej w dniu `due_date`.
- Wypożyczenie jest otwarte (`return_date = NULL`), jeśli planowany zwrot wypada po dacie
  odniesienia. Dodatkowo około 10% wypożyczeń z ostatnich 45 dni nie zostało jeszcze zwróconych,
  część z nich jest przetrzymana po `due_date`.
- Przy około 15% zwróconych pozycji zapisano uwagę o stanie sprzętu (`return_notes`).

### Płatności

Płatności dotyczą tylko nieanulowanych wypożyczeń, a kwoty liczone są z nieanulowanych pozycji.

| Typ | Kwota | Data |
| --- | --- | --- |
| `rental_fee` | suma `daily_rate` pozycji × planowana liczba dni (`due_date` − dzień wypożyczenia) | przy wypożyczeniu |
| `deposit` | suma kaucji pozycji | przy wypożyczeniu |
| `deposit_refund` | cała wpłacona kaucja | przy zwrocie |
| `penalty` | suma kar pozycji, tylko gdy jest większa od zera | przy zwrocie |

- Opłata obejmuje cały planowany okres; wcześniejszy zwrot nie obniża ceny.
- Kaucja jest zwracana w całości, także gdy przy zwrocie zapisano uwagę o uszkodzeniu (uproszczenie).
- Kara wynosi dni opóźnienia × `daily_rate` × 1,5. Opłata `rental_fee` obejmuje tylko planowany
  okres, więc bez mnożnika dzień spóźnienia kosztowałby tyle samo co zwykły dzień wypożyczenia
  i nie byłby żadną karą. Mnożnik 1,5 to zwykła stawka plus 50% narzutu.
- Sposób płatności jest losowany: karta 45%, BLIK 25%, gotówka 15%, przelew 15%. Zwrot kaucji
  odbywa się tym samym sposobem co wpłata, a sposób zapłaty kary losowany jest osobno.
