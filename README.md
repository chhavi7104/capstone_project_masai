# SeatDesk

SeatDesk is a secured seat-booking desk for intercity bus travel: a SQLAlchemy database, a FastAPI REST API, an algorithms toolkit with an offline assistant layer, and a plain HTML/CSS/JavaScript browser client. All data is synthetic and every amount is in Indian Rupees (INR). All work is on the `main` branch.

## Run

These commands start from a clean clone and were run from a fresh `git clone` of this repository.

```bash
# 1. Create and activate a virtual environment (Python 3.11 or newer)
python3 -m venv .venv
source .venv/bin/activate            # Windows PowerShell: .venv\Scripts\Activate.ps1

# 2. Install the pinned dependencies
pip install -r requirements.txt

# 3. Create the environment file (the example values work as they are)
cp .env.example .env

# 4. Create the SQLite database and load the seed data (repeatable)
python load_seed.py
#   loaded: users=20 routes=10 trips=50 bookings=110 ledger=102

# 5. Start the API on port 8000 (terminal 1)
uvicorn main:app --port 8000

# 6. Serve the browser client on port 5500 (terminal 2)
cd web
python -m http.server 5500
```

Open `http://localhost:5500` (use `localhost`, not `127.0.0.1`: the API's CORS rule allows exactly `http://localhost:5500`). The API documentation page is `http://127.0.0.1:8000/docs`. Every seeded user signs in with the password `SeatDesk@2026`, for example `aarav@mail.test` (passenger), `ops.manager@seatdesk.test` (operator) and `conductor.one@seatdesk.test` (conductor).

To return to the starting data at any time, run `python load_seed.py` again and restart the API.

## Configuration

Settings come from environment variables, read from `.env` (copied from `.env.example`). `.env` is listed in `.gitignore` and is never committed.

| Key | Meaning | Value in `.env.example` |
|---|---|---|
| `DATABASE_URL` | SQLAlchemy database URL. If the variable is absent the default is `sqlite:///./seatdesk.db`. | `sqlite:///./seatdesk.db` |
| `JWT_SECRET` | HS256 signing secret, development-only, at least 32 characters. The API refuses to start without it. | `dev-only-seatdesk-secret-change-me-0123456789` |
| `JWT_EXPIRE_MINUTES` | Lifetime of a token in real wall-clock minutes. | `60` |
| `LLM_MODE` | Assistant mode. `mock` (the default) runs offline with `mock_llm.py`, with no key and no network. | `mock` |
| `GEMINI_API_KEY` | Reserved for the optional hosted-model mode. Blank and unused: only `LLM_MODE=mock` is implemented, and any other value makes `/ai/search` answer 502. | (blank) |

Notes:

- **Database:** SQLite is the default and needs no account or server. To use a hosted PostgreSQL database, install `psycopg[binary]`, put its URL in `DATABASE_URL` (for example `postgresql+psycopg://user:password@host:5432/dbname`, kept only in `.env`), and run `python load_seed.py`. PostgreSQL was not used for the results below. The loader inserts explicit `id` values, which does not advance PostgreSQL id sequences, so after loading run this once per table with the table name changed: `SELECT setval(pg_get_serial_sequence('users', 'id'), (SELECT MAX(id) FROM users));`. Without it, the first row the API creates fails with a duplicate-key error.
- **Hosted model:** not implemented. The mock is the only mode, and every result in this document comes from it.
- **Desk clock:** time rules (departure checks, refunds, stale holds) use `DESK_NOW = 2026-12-01 09:00:00` from `seed_data.py`, never the computer's clock. Only the token expiry uses the real clock.
- **Files:** `seed_data.py`, `mock_llm.py` and `advisories.py` are the supplied files, unmodified. `notifications.log` is written by the API at run time and is git-ignored.

## Endpoint table

| Method and path | Who may call it | Success | Failure statuses |
|---|---|---|---|
| `GET /health` | anyone | 200 | none |
| `POST /auth/register` | anyone (always creates a passenger) | 201 token | 400 email already registered; 422 password under 8 characters or over 72 bytes, or a missing field |
| `POST /auth/login` | anyone | 200 token | 401 `Wrong email or password` (also for a password over 72 bytes); 422 missing field |
| `GET /auth/me` | any signed-in user | 200 | 401 missing, invalid, altered or expired token |
| `GET /trips` | anyone | 200 page of future trips | 422 invalid `max_fare`, `page` or `limit` |
| `GET /trips/{trip_id}` | anyone | 200 | 404 unknown trip |
| `POST /bookings` | passenger | 201 held booking | 401; 403 not a passenger; 422 `seats` outside 1 to 6; 404 unknown trip; 400 trip departed or not enough seats |
| `GET /bookings` | passenger (own) and operator (all) | 200 page | 401; 403 conductor; 422 invalid paging |
| `POST /bookings/{booking_id}/pay` | passenger who owns it | 200 confirmed booking | 401; 403 not the owner; 404; 400 not held |
| `PATCH /bookings/{booking_id}/status` | operator, conductor | 200 booking | 401; 403 other roles; 404; 400 invalid move; 422 status other than `boarded` or `completed` |
| `POST /bookings/{booking_id}/cancel` | passenger who owns it | 200 `{id, status, refund_inr}` | 401; 403 not the owner; 404; 400 not held or confirmed |
| `GET /operator/summary` | operator | 200 summary | 401; 403 other roles |
| `POST /operator/release-stale-holds` | operator | 200 `{released, booking_ids}` | 401; 403 other roles |
| `GET /routes/{route_id}/timetable` | anyone | 200 merged list | 404 unknown route; 422 missing `operator_a` or `operator_b` |
| `POST /ai/search` | anyone | 200 `{parsed, total, trips}` | 422 invalid body; 502 empty or invalid model reply |
| `GET /advisories/search` | anyone | 200 ranked list | 422 `q` missing or under 3 characters, or `top_k` outside 1 to 8 |

Every response model leaves out `password_hash`. Roles are enforced on the server from the role stored in the database. Every response carries an `X-Process-Time` header, and one log line is written per request.

## Algorithms

All five functions are in `algo.py` and use only the standard library.

| Function | Approach | Time complexity | Measured on the 50 seeded fares |
|---|---|---|---|
| `merge_sorted(a, b, key)` | two pointers, one pass, no sort | O(n + m) | n/a |
| `second_highest_fare(fares)` | one pass keeping the largest and second largest | O(n) | 1500 (the largest fare is 1530) |
| `duplicate_bookings(bookings)` | one pass with a dictionary of counts | O(n) | `[(6, 15), (15, 48), (18, 47), (20, 43)]` |
| `pairs_for_budget_nested(fares, budget)` | two nested loops | O(n²) | 1225 comparisons |
| `pairs_for_budget_hashed(fares, budget)` | dictionary from fare value to earlier indices | O(n) | 50 lookups |

A dictionary lookup does not grow with the list's length because the key is hashed straight to a storage slot, so finding it takes about the same time whether the dictionary holds 50 fares or 50 million, whereas the nested loops must compare every pair.

Measured counts for both budgets (identical pairs from both functions):

```text
budget 1000: nested comparisons=1225 hashed lookups=50 same_pairs=True npairs=4
  pairs: [(0, 25), (2, 24), (23, 42), (27, 42)]
budget 1500: nested comparisons=1225 hashed lookups=50 same_pairs=True npairs=11
  pairs: [(0, 34), (2, 33), (17, 29), (20, 30), (20, 43), (25, 40), (35, 45), (35, 47), (42, 44), (45, 46), (46, 47)]
```

## Verification log

Everything below was produced by running this code on Python 3.12.3 with the versions pinned in `requirements.txt` (the brief's reference build used 3.11.16). `python seed_data.py` printed `{'users': 20, 'routes': 10, 'trips': 50, 'bookings': 110, 'ledger': 102}`, and `python load_seed.py` printed `loaded: users=20 routes=10 trips=50 bookings=110 ledger=102` on two consecutive runs.

### Part A: R1 to R5

Run unchanged from `sql/reports.sql` through Python's `sqlite3` on the freshly loaded database (rows sorted for display). The total booking amount is 227670 and the booking status counts are cancelled 18, completed 16, confirmed 62, held 14.

```text
R1 (10 rows): origin | destination | bookings | seats | amount_inr
   Bengaluru | Chennai | 6 | 24 | 16440
   Bengaluru | Hyderabad | 11 | 27 | 33070
   Chennai | Bengaluru | 9 | 21 | 12230
   Goa | Mumbai | 16 | 38 | 37440
   Hyderabad | Bengaluru | 7 | 21 | 27900
   Hyderabad | Pune | 10 | 18 | 14220
   Mumbai | Goa | 7 | 17 | 15450
   Mumbai | Pune | 10 | 29 | 9730
   Pune | Goa | 8 | 24 | 22100
   Pune | Mumbai | 8 | 21 | 6620
R2 (2 rows): bus_type | amount_inr
   AC Seater | 67750
   AC Sleeper | 70000
R3 (4 rows): id | origin | destination | bookings
   13 | Bengaluru | Hyderabad | 0
   17 | Hyderabad | Bengaluru | 0
   20 | Hyderabad | Bengaluru | 0
   50 | Hyderabad | Pune | 0
R4 (12 rows): id | created_at
   8 | 2026-12-01 08:40:00
   11 | 2026-12-01 08:02:00
   14 | 2026-12-01 08:34:00
   25 | 2026-12-01 08:02:00
   28 | 2026-12-01 08:07:00
   58 | 2026-12-01 08:41:00
   63 | 2026-12-01 08:44:00
   78 | 2026-12-01 08:29:00
   104 | 2026-12-01 08:36:00
   105 | 2026-12-01 08:09:00
   106 | 2026-12-01 08:20:00
   107 | 2026-12-01 08:21:00
R5 (2 rows): entry_type | entries | amount_inr
   charge | 90 | 195670
   refund | 12 | 12965
R5 net: 182705
total booking amount: 227670
status counts: [('cancelled', 18), ('completed', 16), ('confirmed', 62), ('held', 14)]
```

R3 interpretation: an INNER JOIN between trips and bookings would return 46 of the 50 trips, the ones with at least one booking. `COUNT(*)` would report 1 for each of the four empty trips instead of 0, because the LEFT JOIN produces one row full of NULLs for a trip with no bookings and `COUNT(*)` counts that row, while `COUNT(b.id)` skips the NULL.

### Part B: walkthrough W01 to W28

Run in order against a freshly loaded database with the server running; a script sent each request. Tokens are not shown because they differ on every run (W05 shows only the body keys).

```text
W01 GET /health -> 200 {"status":"ok"} 
W02 POST /auth/login -> 401 {"detail":"Wrong email or password"} 
W03 GET /auth/me -> 200 {"id":5,"email":"aarav@mail.test","full_name":"Aarav Rao","role":"passenger"} 
W04 GET /auth/me -> 401 {"detail":"Not authenticated"} 
W05 201 ['access_token', 'token_type'] bearer
W06 POST /auth/register -> 400 {"detail":"Email already registered"} 
W07 422
W08 200 total 40 page 1 limit 10 ids [2, 3, 4, 5, 7, 8, 9, 10, 12, 13] X-Process-Time 6.59ms
   first item {'id': 2, 'origin': 'Bengaluru', 'destination': 'Chennai', 'operator': 'Highway Kings', 'departure_at': '2026-12-01 18:00:00', 'bus_type': 'AC Sleeper', 'fare_inr': 920, 'seats_left': 26}
W09 /trips?origin=Pune&destination=Goa 200 total 4 page 1 limit 10 ids [42, 43, 44, 45]
W10 /trips?max_fare=600 200 total 12 page 1 limit 10 ids [5, 8, 9, 10, 22, 23, 24, 25, 27, 28]
W11 /trips?origin=pune&destination=goa&max_fare=800 200 total 2 page 1 limit 10 ids [42, 43]
W12 /trips?page=2&limit=15 200 total 40 page 2 limit 15 ids [20, 22, 23, 24, 25, 27, 28, 29, 30, 32, 33, 34, 35, 37, 38]
W13 422 422
W14 200 {'id': 22, 'origin': 'Pune', 'destination': 'Mumbai', 'operator': 'Highway Kings', 'departure_at': '2026-12-01 18:00:00', 'bus_type': 'AC Seater', 'fare_inr': 280, 'seats_left': 35}
W14 404
W15 403
W16 200 {'revenue_inr': 182705, 'bookings_by_status': {'cancelled': 18, 'completed': 16, 'confirmed': 62, 'held': 14}, 'busiest_route': 'Goa to Mumbai', 'busiest_route_seats': 38}
W17 200 {'released': 12, 'booking_ids': [8, 11, 14, 25, 28, 58, 63, 78, 104, 105, 106, 107]}
W17 again 200 {'released': 0, 'booking_ids': []}
W18 200 {'revenue_inr': 182705, 'bookings_by_status': {'cancelled': 30, 'completed': 16, 'confirmed': 62, 'held': 2}, 'busiest_route': 'Goa to Mumbai', 'busiest_route_seats': 34}
W19 201 {'id': 111, 'trip_id': 22, 'passenger_id': 5, 'seats': 3, 'amount_inr': 840, 'status': 'held', 'created_at': '2026-12-01 09:00:00'}
W19 notifications.log: ['booking 111: passenger 5 held 3 seat(s) on trip 22']
W19 trip22 seats_left: 32
W20 [422, 422, 404, 400, 403, 401]
W21 [(201, 112, 8940), (201, 113, 8940), (201, 114, 8940), (201, 115, 8940)]
W21 trip15 seats_left 0
W21 last 400 {'detail': 'Only 0 seats left on this trip'}
W22 [403, 200, 400] confirmed
W23 200 {'revenue_inr': 183545, 'bookings_by_status': {'cancelled': 30, 'completed': 16, 'confirmed': 63, 'held': 6}, 'busiest_route': 'Bengaluru to Hyderabad', 'busiest_route_seats': 47}
W24 [403, 400, 422, (200, 'boarded'), 400, (200, 'completed'), 400]
W25 [(3, 'dev', 200, 740), (18, 'ishaan', 200, 2034), (1, 'rohan', 200, 0), (1, 'rohan', 400, 'Only a held or confirmed booking can be cancelled'), (6, 'kabir', 200, 0), (2, 'rohan', 403, 'This is not your booking')]
W26 200 total 5 ids [38, 112, 113, 114, 115]
W27 aarav 200 total 15 ids [22, 27, 28, 35, 41, 62, 72, 82, 91, 106]
W27 conductor 403
W27 ops 200 total 115
W28 200 {'revenue_inr': 180771, 'bookings_by_status': {'cancelled': 34, 'completed': 17, 'confirmed': 59, 'held': 5}, 'busiest_route': 'Bengaluru to Hyderabad', 'busiest_route_seats': 45}
ledger rows 105 refunds 14
```

Further checks:

```text
--- no password_hash in any body: True
--- docs paths: ['/advisories/search', '/ai/search', '/auth/login', '/auth/me', '/auth/register', '/bookings', '/bookings/{booking_id}/cancel', '/bookings/{booking_id}/pay', '/bookings/{booking_id}/status', '/health', '/operator/release-stale-holds', '/operator/summary', '/routes/{route_id}/timetable', '/trips', '/trips/{trip_id}']
```

CORS evidence: a preflight `OPTIONS /bookings` with `Access-Control-Request-Method: POST`. The allowed origin gets `access-control-allow-origin: http://localhost:5500`. The other origin gets a 400 and no such header.

```text
--- CORS good: {'access-control-allow-methods': 'DELETE, GET, HEAD, OPTIONS, PATCH, POST, PUT, QUERY', 'access-control-max-age': '600', 'access-control-allow-origin': 'http://localhost:5500'} 200
--- CORS evil: 400 allow-origin header: None
```

Token attacks: a token with an altered payload, one with an altered signature, an expired token and one signed with a different secret are all rejected with 401. A password of 73 bytes gives 422 at registration and 401 at login, never 500.

```text
--- tampered payload token: 401 | tampered signature: 401
--- expired token: 401 | other secret: 401
--- 73-byte password: register 422 login 401
```

Request log lines from the timing middleware (one per request):

```text
2026-12-06 13:50:09,408 GET /health -> 200 in 1.45ms
2026-12-06 13:50:09,729 POST /auth/login -> 401 in 318.60ms
2026-12-06 13:50:10,046 POST /auth/login -> 200 in 315.07ms
2026-12-06 13:50:10,051 GET /auth/me -> 200 in 3.13ms
```

After W28 the ledger holds 105 rows, 14 of them refunds (printed in the walkthrough output above). After W19, `notifications.log` held the line `booking 111: passenger 5 held 3 seat(s) on trip 22`, written by a background task after the response.

### Part C: checkpoints

C1 (algorithms) and the C4 cosine and ranking values, run directly in Python. `0.4999999999999999` is why the cosine unit values are compared with a tolerance and not with `==`.

```text
merge_sorted main: [360, 375, 540, 540, 900, 1320]
merge_sorted([],[5]): [5]
merge_sorted tuples: [(1, 'a'), (1, 'b'), (2, 'a'), (2, 'b')]
second_highest: 700 None None
dup small: [(1, 2)]
second_highest(fares): 1500 max: 1530
duplicate_bookings(seed): [(6, 15), (15, 48), (18, 47), (20, 43)]
budget 1000: nested comparisons=1225 hashed lookups=50 same_pairs=True npairs=4
  pairs: [(0, 25), (2, 24), (23, 42), (27, 42)]
budget 1500: nested comparisons=1225 hashed lookups=50 same_pairs=True npairs=11
  pairs: [(0, 34), (2, 33), (17, 29), (20, 30), (20, 43), (25, 40), (35, 45), (35, 47), (42, 44), (45, 46), (46, 47)]
cosine [1, 0] [1, 0] = 1.0
cosine [1, 0] [0, 1] = 0.0
cosine [0, 0] [1, 1] = 0.0
cosine [1, 2, 3] [2, 4, 6] = 1.0
cosine [1, 1, 0] [1, 0, 1] = 0.4999999999999999
refund for cancelling a ticket -> [(1, 'Cancellation and refund policy', 0.4042), (3, 'Boarding time', 0.3397), (8, 'Delayed departure', 0.2981)]
luggage kg allowance -> [(2, 'Luggage allowance', 0.6236), (6, 'Rest stops', 0.2722), (3, 'Boarding time', 0.2265)]
pay seat hold within minutes -> [(5, 'Seat hold timer', 0.6025), (7, 'Child fares', 0.2683), (3, 'Boarding time', 0.2631)]
child ticket -> [(7, 'Child fares', 0.4243), (3, 'Boarding time', 0.2774), (8, 'Delayed departure', 0.1826)]
```

C2, C3 and C4 through the running API, on a freshly loaded database:

```text
AI 'Pune to Goa under 800' -> 200 parsed={'origin': 'Pune', 'destination': 'Goa', 'max_fare_inr': 800, 'bus_type': None} total=2 ids=[42, 43]
AI 'I need an AC sleeper from Mumbai to Goa below INR 1,200' -> 200 parsed={'origin': 'Mumbai', 'destination': 'Goa', 'max_fare_inr': 1200, 'bus_type': 'AC Sleeper'} total=0 ids=[]
AI 'non ac bus Hyderabad to Pune' -> 200 parsed={'origin': 'Hyderabad', 'destination': 'Pune', 'max_fare_inr': None, 'bus_type': 'Non-AC Seater'} total=2 ids=[47, 48]
AI 'anything leaving Chennai' -> 200 parsed={'origin': 'Chennai', 'destination': None, 'max_fare_inr': None, 'bus_type': None} total=4 ids=[7, 8, 9, 10]
AI 'cheap bus to Bengaluru within 600 rupees' -> 200 parsed={'origin': None, 'destination': 'Bengaluru', 'max_fare_inr': 600, 'bus_type': None} total=3 ids=[8, 9, 10]
AI 'hello there' -> 502 {'detail': 'The model returned an empty reply'}
AI 'Delhi to Jaipur under 500' -> 502 {'detail': 'The model returned an empty reply'}
AI invalid body: 422 422
TT a=Coastline b=Highway -> 200 [(2, 'Highway Kings', '2026-12-01 18:00:00'), (3, 'Coastline Express', '2026-12-02 06:15:00'), (4, 'Highway Kings', '2026-12-02 21:45:00'), (5, 'Coastline Express', '2026-12-03 10:00:00')]
TT swapped identical: True
TT Highway+Nobody -> 200 [2, 4]
TT route 999: 404 | missing operator_b: 422
ADV refund for cancelling a ticket -> 200 [(1, 'Cancellation and refund policy', 0.4042), (3, 'Boarding time', 0.3397), (8, 'Delayed departure', 0.2981)]
ADV luggage kg allowance -> 200 [(2, 'Luggage allowance', 0.6236), (6, 'Rest stops', 0.2722), (3, 'Boarding time', 0.2265)]
ADV pay seat hold within minutes -> 200 [(5, 'Seat hold timer', 0.6025), (7, 'Child fares', 0.2683), (3, 'Boarding time', 0.2631)]
ADV child ticket -> 200 [(7, 'Child fares', 0.4243), (3, 'Boarding time', 0.2774), (8, 'Delayed departure', 0.1826)]
ADV q=ab: 422 | no q: 422 | top_k=0: 422 | top_k=9: 422 | default top_k len: 3
```

### Part D: F1 to F10

Method and limit of this evidence: no browser was available while this log was produced. The real `web/js/api.js` and `web/js/app.js` were run under Node.js with a small stand-in for the page's DOM objects (elements and `localStorage`), calling the real running API with the real `fetch`. This exercises the page logic (requests, messages, cards, token storage and the single click listener), but not the browser's rendering or its CORS enforcement. CORS was checked separately with the preflight requests above. Repeat F1 to F10 once by hand in a browser on a freshly loaded database to confirm.

```text
click listeners registered on #trip-list: 1
F1 cards: 10 | message: "40 trips found" | request: GET http://127.0.0.1:8000/trips
F2 cards: 4 | message: "4 trips found" | request: GET http://127.0.0.1:8000/trips?origin=Pune&destination=Goa | first title: Pune to Goa
F3 messages: "Max fare must be a positive whole number" "Max fare must be a positive whole number" | new requests: 0
F4 message: "12 trips found" | cards: 10 | request: GET http://127.0.0.1:8000/trips?max_fare=600
F5 cards: 0 | empty elements: 1 ["No trips found"] | message: "0 trips found"
F6 message: "Please log in first" | new requests: 0 (click on non-button also ignored)
F7 message: "Wrong email or password" | seatdesk_token stored: false
F8 message: "Logged in as diya@mail.test" | token dots: 2 | token length: 144
F9 clicking trip id: 42 | card before: Pune to Goa / Highway Kings - Non-AC Seater / 2026-12-01 18:00:00 / INR 620 / 41 seats left / Book 1 seat
F9 message after reload settled: "Seat held: booking #111, INR 620"
F10 card after: Pune to Goa / Highway Kings - Non-AC Seater / 2026-12-01 18:00:00 / INR 620 / 40 seats left / Book 1 seat | message still: "Seat held: booking #111, INR 620"
requests:
  GET http://127.0.0.1:8000/trips
  GET http://127.0.0.1:8000/trips?origin=Pune&destination=Goa
  GET http://127.0.0.1:8000/trips?max_fare=600
  GET http://127.0.0.1:8000/trips?origin=Delhi
  GET http://127.0.0.1:8000/trips?origin=Pune&destination=Goa
  POST http://127.0.0.1:8000/auth/login
  POST http://127.0.0.1:8000/auth/login
  POST http://127.0.0.1:8000/bookings
  GET http://127.0.0.1:8000/trips?origin=Pune&destination=Goa
```

Static checks on the client: `innerHTML` appears 0 times in `web/js`, `web/index.html` has no `style=` attribute and no inline event handler, and exactly one `addEventListener("click", ...)` exists, on `#trip-list`. After F5 the page shows `0 trips found` in `#message` beside the single `No trips found` element.
