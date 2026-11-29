-- Synthetic PostgreSQL banking schema. This fixture contains DDL only.
CREATE SEQUENCE banking.account_number;
CREATE TABLE banking.branch (id integer PRIMARY KEY, code text UNIQUE);
CREATE TABLE banking.customer (id integer PRIMARY KEY, branch_id integer REFERENCES banking.branch(id));
CREATE TABLE banking.account (
    id integer PRIMARY KEY,
    customer_id integer NOT NULL REFERENCES banking.customer(id),
    branch_id integer REFERENCES banking.branch(id),
    balance numeric DEFAULT 0 CHECK (balance >= 0)
);
CREATE TABLE banking.card (id integer PRIMARY KEY, account_id integer REFERENCES banking.account(id));
CREATE TABLE banking.loan_type (id integer PRIMARY KEY, code text UNIQUE);
CREATE TABLE banking.loan (
    id integer PRIMARY KEY,
    customer_id integer REFERENCES banking.customer(id),
    loan_type_id integer REFERENCES banking.loan_type(id)
);
CREATE TABLE banking."transaction" (
    id integer PRIMARY KEY,
    account_id integer REFERENCES banking.account(id),
    amount numeric NOT NULL CHECK (amount <> 0)
);
CREATE VIEW banking.account_balances AS SELECT id, balance FROM banking.account;
CREATE INDEX banking.account_customer_idx ON banking.account(customer_id);
CREATE FUNCTION banking.minimum_balance() RETURNS trigger AS $guard$
BEGIN
    IF NEW.balance < 0 THEN
        RAISE EXCEPTION 'Balance below minimum; review account';
    END IF;
    RETURN NEW;
END;
$guard$ LANGUAGE plpgsql;
CREATE TRIGGER minimum_balance BEFORE UPDATE ON banking.account
FOR EACH ROW EXECUTE FUNCTION banking.minimum_balance();
CREATE PROCEDURE banking.review_accounts() LANGUAGE plpgsql AS $$
BEGIN
    PERFORM id FROM banking.account;
END;
$$;
