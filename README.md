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
- Generator jest deterministyczny (stałe ziarno i data odniesienia).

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
Zwrot zapisywany jest osobno dla każdej pozycji (`rental_items.return_date`), bo egzemplarze z jednego
wypożyczenia mogą wracać w różnym czasie. Wypożyczenie jest zakończone, gdy wróciły wszystkie jego
nieanulowane pozycje, a datą zakończenia jest data zwrotu ostatniej z nich.

| Nazwa kolumny | Opis | Typ | Warunki |
| --- | --- | --- | --- |
| `rental_id` | Unikalny identyfikator wypożyczenia. | `integer` | `PRIMARY KEY`, autoinkrementacja |
| `customer_id` | Identyfikator klienta, który wypożycza sprzęt. | `integer` | `NOT NULL`, `FOREIGN KEY` do `customers.customer_id`, `ON DELETE RESTRICT` |
| `rental_date` | Data i godzina wypożyczenia. | `timestamp(0)` | `NOT NULL`, `DEFAULT now()` |
| `due_date` | Planowana data zwrotu sprzętu, wspólna dla wszystkich pozycji. Za pozycję zwróconą po tej dacie naliczana jest kara. | `date` | `NOT NULL`, `CHECK (due_date > rental_date::date)` |
| `is_cancelled` | Informacja, czy wypożyczenie zostało anulowane. Anulowanie wypożyczenia anuluje wszystkie jego pozycje i zwalnia sprzęt. | `boolean` | `NOT NULL`, `DEFAULT false`, wszystkie pozycje anulowanego wypożyczenia są anulowane |

### `rental_items`

Przechowuje pozycje wypożyczenia: egzemplarze sprzętu, stawki i kary. Łączy `rentals` i `equipment` w relacji wiele do wielu.

| Nazwa kolumny | Opis | Typ | Warunki |
| --- | --- | --- | --- |
| `rental_item_id` | Unikalny identyfikator pozycji wypożyczenia. | `integer` | `PRIMARY KEY`, autoinkrementacja |
| `rental_id` | Identyfikator wypożyczenia, do którego należy pozycja. | `integer` | `NOT NULL`, `FOREIGN KEY` do `rentals.rental_id`, `ON DELETE CASCADE`, `UNIQUE (rental_id, equipment_id)` |
| `equipment_id` | Identyfikator wypożyczonego egzemplarza sprzętu. Dodać można tylko sprzęt w stanie `available`; po dodaniu jego stan zmienia się na `rented`. | `integer` | `NOT NULL`, `FOREIGN KEY` do `equipment.equipment_id`, `ON DELETE RESTRICT`, `UNIQUE (rental_id, equipment_id)` |
| `daily_rate` | Stawka za dobę zapisana w chwili wypożyczenia. Późniejsza zmiana cennika nie zmienia rozliczenia. | `numeric(10,2)` | `NOT NULL`, `CHECK (daily_rate > 0)` |
| `deposit` | Kaucja zapisana w chwili wypożyczenia. | `numeric(10,2)` | `NOT NULL`, `DEFAULT 0`, `CHECK (deposit >= 0)` |
| `return_date` | Faktyczna data i godzina zwrotu egzemplarza. Wartość `NULL` oznacza, że egzemplarz jeszcze nie wrócił. Pozycje jednego wypożyczenia mogą wracać w różnym czasie. Wpisanie daty przywraca sprzęt do stanu `available` i nalicza karę za spóźnienie tej pozycji. | `timestamp(0)` | Dopuszcza `NULL`, nie wcześniejsza niż `rentals.rental_date`, anulowana pozycja nie może mieć `return_date` |
| `penalty` | Kara za spóźnienie, naliczana automatycznie przy zwrocie pozycji za każdy rozpoczęty dzień po `rentals.due_date`, w wysokości 1,5 × `daily_rate` danej pozycji (kara = liczba dni opóźnienia × `daily_rate` × 1,5). Zwrot w terminie daje `0`; `NULL` oznacza, że pozycja jeszcze nie wróciła albo jest anulowana. | `numeric(10,2)` | Dopuszcza `NULL`, `CHECK (penalty >= 0)`, `NULL` dokładnie wtedy, gdy `return_date` jest `NULL` |
| `return_notes` | Uwagi przy zwrocie pozycji, np. uszkodzenia. | `varchar(500)` | Dopuszcza `NULL`, wypełniane tylko dla zwróconej pozycji |
| `is_cancelled` | Informacja, czy pozycja została anulowana, czyli usunięta z wypożyczenia przed wydaniem sprzętu. Anulowanie nie jest zwrotem: anulowana pozycja nie jest rozliczana i nie ma daty zwrotu. Anulowanie pojedynczej pozycji zwalnia tylko przypisany jej sprzęt. | `boolean` | `NOT NULL`, `DEFAULT false` |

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
| `rental_items` | 1724 |
| `payments` | 3038 |

### Klienci

- Około 20% to klienci biznesowi z poprawnym numerem NIP (z cyfrą kontrolną); pozostali mają `nip = NULL`.
- Telefon ma 9 cyfr; około 30% numerów zapisano z prefiksem `+48`.
- E-mail powstaje z imienia i nazwiska (bez polskich znaków) i jest unikalny. Klienci biznesowi
  mają adres w domenie firmowej, pozostali w darmowej domenie pocztowej.
- Data rejestracji jest losowa z okresu działalności; `customer_id` rośnie razem z datą rejestracji.

### Sprzęt

- Katalog zawiera 15 rzeczywistych modeli, po 3 w kategoriach `laptop`, `camera`, `projector`,
  `console`, `drone`; każdy model ma 10 egzemplarzy. Ceny i numery seryjne są fikcyjne.
- Data zakupu jest losowa z trzech lat przed datą odniesienia.
- Przez całą historię wszystkie egzemplarze są w obiegu. Statusy odpowiadają stanowi na dzień
  odniesienia i są nadawane dopiero po wygenerowaniu wypożyczeń:
  - `rented`: egzemplarze z niezwróconych, nieanulowanych pozycji (`return_date = NULL`),
  - `maintenance` (około 5%) i `retired` (około 3%): losowane spośród pozostałych, więc nie mają
    otwartego wypożyczenia, a ich historia kończy się zwrotem,
  - `available`: reszta.

### Wypożyczenia

- Wypożyczenie zaczyna się w godzinach pracy (9:00–18:59) między otwarciem firmy a dniem
  przed datą odniesienia. Klient musi być już zarejestrowany, a sprzęt kupiony co najmniej dzień wcześniej.
- Planowany czas wypożyczenia to 1–14 dni. Wypożyczenie obejmuje 1–4 egzemplarze, najczęściej jeden.
- Ten sam egzemplarz nie może być w dwóch wypożyczeniach jednocześnie.
- Około 5% wypożyczeń jest anulowanych: wszystkie ich pozycje są anulowane, nie mają daty zwrotu
  ani płatności. W około 8% pozostałych wypożyczeń z co najmniej dwiema pozycjami anulowana jest jedna pozycja.
- Około 20% zwrotów jest spóźnionych o 1–10 dni; pozostałe wracają najpóźniej w dniu `due_date`.
- W około 15% wypożyczeń z co najmniej dwiema nieanulowanymi pozycjami część pozycji (co najmniej
  jedna, ale nie wszystkie) wraca wcześniej niż reszta, najwcześniej dzień po wypożyczeniu.
  Zdarza się to także w wypożyczeniach otwartych: część sprzętu już wróciła, reszta jeszcze nie.
  Egzemplarz zwrócony wcześniej można od razu wypożyczyć ponownie.
- Wypożyczenie jest otwarte (któraś nieanulowana pozycja ma `return_date = NULL`), jeśli planowany zwrot wypada po dacie
  odniesienia. Dodatkowo około 10% wypożyczeń z ostatnich 45 dni nie zostało jeszcze zwróconych,
  część z nich jest przetrzymana po `due_date`.
- Przy około 15% zwróconych pozycji zapisano uwagę o stanie sprzętu (`return_notes`).

### Płatności

Płatności dotyczą tylko nieanulowanych wypożyczeń, a kwoty liczone są z nieanulowanych pozycji.

| Typ | Kwota | Data |
| --- | --- | --- |
| `rental_fee` | suma `daily_rate` pozycji × planowana liczba dni (`due_date` − dzień wypożyczenia) | przy wypożyczeniu |
| `deposit` | suma kaucji pozycji | przy wypożyczeniu |
| `deposit_refund` | suma kaucji zwracanych pozycji | przy zwrocie pozycji |
| `penalty` | suma kar zwracanych pozycji, tylko gdy jest większa od zera | przy zwrocie pozycji |

- Pozycje zwrócone w tej samej chwili rozliczane są jedną płatnością `deposit_refund` i jedną `penalty`.
  Gdy pozycje wracają w różnym czasie, wypożyczenie ma kilka takich płatności.
- Opłata obejmuje cały planowany okres; wcześniejszy zwrot, także pojedynczej pozycji, nie obniża ceny.
- Kaucja jest zwracana w całości, także gdy przy zwrocie zapisano uwagę o uszkodzeniu (uproszczenie).
- Kara wynosi dni opóźnienia × `daily_rate` × 1,5. Opłata `rental_fee` obejmuje tylko planowany
  okres, więc bez mnożnika dzień spóźnienia kosztowałby tyle samo co zwykły dzień wypożyczenia
  i nie byłby żadną karą. Mnożnik 1,5 to zwykła stawka plus 50% narzutu.
- Sposób płatności jest losowany: karta 45%, BLIK 25%, gotówka 15%, przelew 15%. Zwrot kaucji
  odbywa się tym samym sposobem co wpłata, a sposób zapłaty kary losowany jest osobno.
