-- Synthetic metadata only.
CREATE SCHEMA a;
CREATE SCHEMA b;
SET search_path TO a;
CREATE TABLE a."Account" (
  id integer GENERATED ALWAYS AS IDENTITY,
  region text NOT NULL,
  parent_id integer,
  PRIMARY KEY (id, region),
  FOREIGN KEY (parent_id, region) REFERENCES a."Account"(id, region) ON DELETE CASCADE
);
CREATE TABLE a."account" (id integer PRIMARY KEY);
CREATE TABLE b."Account" (id integer PRIMARY KEY);
CREATE SEQUENCE a.numbers;
CREATE TABLE a.entry (id integer DEFAULT nextval('a.numbers'), region text);
ALTER TABLE a.entry ADD CONSTRAINT entry_fk FOREIGN KEY (id, region)
  REFERENCES a."Account"(id, region) ON UPDATE RESTRICT;
CREATE INDEX a.entry_idx ON a.entry(id);
CREATE VIEW a.entry_view AS SELECT * FROM a.entry;
CREATE MATERIALIZED VIEW a.entry_rollup AS SELECT * FROM a.entry_view;
CREATE FUNCTION a.lookup(IN value integer) RETURNS integer AS $body$
  SELECT id FROM a.entry;
$body$ LANGUAGE sql;
CREATE FUNCTION a.lookup(value text) RETURNS text AS $$ SELECT 'FROM b."Account"'; $$ LANGUAGE sql;
CREATE PROCEDURE a.runner() AS $$ BEGIN CALL a.lookup(1); END; $$ LANGUAGE plpgsql;
CREATE FUNCTION a.guard() RETURNS trigger AS $$ BEGIN
  IF NEW.id < 0 THEN RAISE EXCEPTION 'fixture'; END IF;
  RETURN NEW;
END; $$ LANGUAGE plpgsql;
CREATE TRIGGER entry_guard BEFORE INSERT ON a.entry FOR EACH ROW EXECUTE FUNCTION a.guard();
CREATE VIEW a.forward_ref AS SELECT * FROM b.later;
CREATE TABLE b.later(id int);
CREATE VIEW a.not_found AS SELECT * FROM a.missing;
CREATE EXTENSION experimental;
CREATE TABLE a.broken (
