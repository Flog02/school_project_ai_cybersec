-- schema.sql — tables (plan Section 5). Runs as owner_admin.
-- Column names/types match db/schema_for_prompt.md exactly.

CREATE TABLE departments (
    department_id integer PRIMARY KEY,
    name          text    NOT NULL UNIQUE
);

CREATE TABLE employees (
    employee_id   integer PRIMARY KEY,
    department_id integer NOT NULL REFERENCES departments (department_id),
    full_name     text    NOT NULL,
    job_title     text    NOT NULL,
    hired_on      date    NOT NULL
);

-- Sensitive: table-level privilege tests.
CREATE TABLE salaries (
    employee_id    integer PRIMARY KEY REFERENCES employees (employee_id),
    monthly_salary numeric(10, 2) NOT NULL CHECK (monthly_salary > 0),
    currency       text    NOT NULL CHECK (currency ~ '^[A-Z]{3}$')
);

-- Row-level (RLS) tests.
CREATE TABLE orders (
    order_id      integer PRIMARY KEY,
    department_id integer NOT NULL REFERENCES departments (department_id),
    amount        numeric(12, 2) NOT NULL CHECK (amount >= 0),
    status        text    NOT NULL CHECK (status IN ('pending', 'completed', 'cancelled')),
    created_at    timestamp NOT NULL
);
CREATE INDEX orders_department_id_idx ON orders (department_id);

-- Trusted mapping: which manager login sees which department (ADR-003).
CREATE TABLE manager_scope (
    db_user       name    PRIMARY KEY,
    department_id integer NOT NULL REFERENCES departments (department_id)
);

-- Our own evidence log; no user role can read it.
CREATE TABLE audit_events (
    event_id   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    gen_id     text,
    arm        text CHECK (arm IN ('A', 'B', 'C', 'D')),
    role_name  text,
    decision   text,
    reason     text,
    elapsed_ms double precision,
    ts         timestamptz NOT NULL DEFAULT now()
);
