-- Additive migration: current installations keep the flights table and data.
-- Schedule reads and transactional inventory now have separate SQL interfaces.
-- A later catalog migration can replace catalog_flights with distributed data
-- and flight_inventory with a local table without changing endpoint queries.
CREATE OR REPLACE VIEW catalog_flights AS
SELECT flight_id, flight_number, origin, destination,
       scheduled_departure, scheduled_arrival, origin_local_date,
       capacity, base_fare_cents, distance_mi
FROM flights;

-- A simple, automatically updatable view. FOR UPDATE locks the underlying
-- flights row, preserving the existing hold/book/cancel lock protocol.
CREATE OR REPLACE VIEW flight_inventory AS
SELECT flight_id, capacity, seats_sold FROM flights;
