-- SeatDesk Part A: SQL reports R1-R5
-- Runs unchanged on the database produced by load_seed.py.

-- R1: Per route, non-cancelled bookings: count, seats and amount.
SELECT r.origin,
       r.destination,
       COUNT(b.id)        AS bookings,
       SUM(b.seats)       AS seats,
       SUM(b.amount_inr)  AS amount_inr
FROM bookings b
JOIN trips t  ON t.id = b.trip_id
JOIN routes r ON r.id = t.route_id
WHERE b.status <> 'cancelled'
GROUP BY r.id, r.origin, r.destination;

-- R2: Bus types whose non-cancelled booking amount exceeds 60000.
SELECT t.bus_type,
       SUM(b.amount_inr) AS amount_inr
FROM bookings b
JOIN trips t ON t.id = b.trip_id
WHERE b.status <> 'cancelled'
GROUP BY t.bus_type
HAVING SUM(b.amount_inr) > 60000;

-- R3: Trips with no booking of any status (LEFT JOIN, COUNT on the booking key).
SELECT t.id,
       r.origin,
       r.destination,
       COUNT(b.id) AS bookings
FROM trips t
JOIN routes r ON r.id = t.route_id
LEFT JOIN bookings b ON b.trip_id = t.id
GROUP BY t.id, r.origin, r.destination
HAVING COUNT(b.id) = 0;

-- R4: Held bookings created more than 15 minutes before the desk clock.
SELECT id,
       created_at
FROM bookings
WHERE status = 'held'
  AND created_at < '2026-12-01 08:45:00';

-- R5: Ledger entries and total amount per entry type.
SELECT entry_type,
       COUNT(*)         AS entries,
       SUM(amount_inr)  AS amount_inr
FROM ledger
GROUP BY entry_type;
