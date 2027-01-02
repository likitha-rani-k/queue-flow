# QueueFlow — Hospital OPD Queue System

Priority-based outpatient department (OPD) queue system built for a Data Structures PBL.

## Scope
Only OPD queuing across three departments configured in `config.json`:
- General Medicine (`GM`, 3 doctors, 6 min default)
- Paediatrics (`PD`, 2 doctors, 8 min default)
- Orthopaedics (`OR`, 2 doctors, 10 min default)

Patients choose a **department**, never a specific doctor. Any on-duty doctor in that department can call them. Daily tokens use the format `GM-001`.

## Hand-Written Data Structures (`data_structures/`)
No `deque`, `heapq`, `queue`, `sorted`, `sort`, or `hash()` used:
1. **`DoublyLinkedQueue`** — 4 priority queues (Emergency, Urgent, Priority, Normal) plus 1 lab report-review queue per department. `append`, `prepend`, `peek`, `pop_front`, `remove(node)` in `O(1)`.
2. **`HashTable`** — separate chaining, string keys, rolling polynomial hash, auto-resizes when load factor exceeds `0.75`. Maps `token -> TokenEntry(patient, node)`, `phone -> list of tokens`, and `secret_code -> token`.
3. **`MinHeap`** — doctors' expected free times for read-only ETA simulation.
4. **`CircularBuffer`** — last 10 consultation durations per doctor for a rolling average.
5. **`Stack`** — recently missed patients per department.

## Technology
- Python 3 standard library + `psycopg` 3 (PostgreSQL driver)
- `http.server.ThreadingHTTPServer` on `0.0.0.0:8000` with a single lock around every queue operation
- PostgreSQL persistence (`schema.sql`, `database.py`), connection string via `QUEUEFLOW_DB`
- Plain HTML, CSS, JavaScript (`textContent` only, no `innerHTML`)
- Patient page (`web/patient.html`) uses a random secret status link; Staff console (`web/staff.html`) is protected by `STAFF_PIN`

## Quick Start (Windows PowerShell)
```powershell
py -m pip install -r requirements.txt
$env:STAFF_PIN = "1234"
# Optional PostgreSQL persistence:
$env:QUEUEFLOW_DB = "postgresql://USER:PASSWORD@localhost:5432/queueflow"
py server.py
```

Open:
- Patient UI: `http://localhost:8000/patient.html`
- Staff Console: `http://localhost:8000/staff.html`

## Run Tests
```powershell
py -m unittest discover -v tests
```
To include live PostgreSQL integration tests:
```powershell
$env:QUEUEFLOW_TEST_DB = "postgresql://USER:PASSWORD@localhost:5432/queueflow_test"
py -m unittest discover -v tests
```
