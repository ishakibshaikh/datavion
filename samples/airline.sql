CREATE TABLE bookings.airports (code char(3) PRIMARY KEY, city text NOT NULL);
CREATE TABLE bookings.aircraft (id integer PRIMARY KEY, model text NOT NULL, capacity integer CHECK (capacity > 0));
CREATE TABLE bookings.seats (aircraft_id integer REFERENCES bookings.aircraft(id), seat_no text, PRIMARY KEY(aircraft_id,seat_no));
CREATE TABLE bookings.flights (id integer PRIMARY KEY, aircraft_id integer REFERENCES bookings.aircraft(id), departure char(3) REFERENCES bookings.airports(code), arrival char(3) REFERENCES bookings.airports(code), status text CHECK (status IN ('scheduled','departed','cancelled')), scheduled_at timestamp NOT NULL);
CREATE TABLE bookings.customers (id integer PRIMARY KEY, name text NOT NULL);
CREATE TABLE bookings.bookings (id integer PRIMARY KEY, customer_id integer REFERENCES bookings.customers(id), booked_at timestamp NOT NULL);
CREATE TABLE bookings.tickets (id integer PRIMARY KEY, booking_id integer REFERENCES bookings.bookings(id), flight_id integer REFERENCES bookings.flights(id), fare numeric CHECK (fare >= 0));
CREATE TABLE bookings.payments (id integer PRIMARY KEY, booking_id integer REFERENCES bookings.bookings(id), amount numeric CHECK (amount > 0));
CREATE TABLE bookings.boarding_passes (ticket_id integer REFERENCES bookings.tickets(id), seat_no text NOT NULL, PRIMARY KEY(ticket_id));
CREATE TABLE bookings.baggage (id integer PRIMARY KEY, ticket_id integer REFERENCES bookings.tickets(id), weight numeric CHECK (weight >= 0));
CREATE TABLE bookings.refunds (id integer PRIMARY KEY, payment_id integer REFERENCES bookings.payments(id), amount numeric CHECK (amount > 0));
CREATE VIEW bookings.flight_manifest AS SELECT f.id,t.id AS ticket_id FROM bookings.flights f JOIN bookings.tickets t ON t.flight_id=f.id;
CREATE FUNCTION bookings.validate_ticket(p_id integer) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
 IF NOT EXISTS (SELECT 1 FROM bookings.tickets WHERE id=p_id) THEN
 RAISE EXCEPTION 'Ticket not found';
 END IF;
END;
$$;
CREATE INDEX ticket_flight_idx ON bookings.tickets(flight_id);
