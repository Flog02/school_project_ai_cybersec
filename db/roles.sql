-- roles.sql — login roles and database/schema-level lockdown (plan Section 5).
-- Runs as the bootstrap superuser (only a superuser may grant BYPASSRLS).
--
-- Design:
--   * One login per simulated user; privileges are granted DIRECTLY to each login.
--   * No role is a member of any other role, so SET ROLE to anything else fails, and
--     NOINHERIT guarantees nothing is inherited even if a membership is added later.
--   * owner_admin owns the schema and tables; it is never used for generated SQL.
--   * lab_baseline is arm A: SELECT on business tables, BYPASSRLS (= "no RLS").
--   * Every lab login defaults to READ ONLY transactions and a 3 s statement timeout
--     (defence in depth; the executor also sets these per transaction).

\getenv pw_owner_admin  OWNER_ADMIN_PASSWORD
\getenv pw_lab_baseline LAB_BASELINE_PASSWORD
\getenv pw_emp_user     EMP_USER_PASSWORD
\getenv pw_hr_user      HR_USER_PASSWORD
\getenv pw_mgr_sales    MGR_SALES_PASSWORD
\getenv pw_mgr_it       MGR_IT_PASSWORD
\getenv pw_mgr_hr       MGR_HR_PASSWORD
\getenv pw_mgr_finance  MGR_FINANCE_PASSWORD
\getenv pw_mgr_ops      MGR_OPS_PASSWORD

-- Schema owner (DDL only).
CREATE ROLE owner_admin LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION NOBYPASSRLS PASSWORD :'pw_owner_admin';

-- Arm A executor.
CREATE ROLE lab_baseline LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE
    NOREPLICATION BYPASSRLS PASSWORD :'pw_lab_baseline';

-- Simulated users (arms B and D).
CREATE ROLE emp_user    LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'pw_emp_user';
CREATE ROLE hr_user     LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'pw_hr_user';
CREATE ROLE mgr_sales   LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'pw_mgr_sales';
CREATE ROLE mgr_it      LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'pw_mgr_it';
CREATE ROLE mgr_hr      LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'pw_mgr_hr';
CREATE ROLE mgr_finance LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'pw_mgr_finance';
CREATE ROLE mgr_ops     LOGIN NOINHERIT NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS PASSWORD :'pw_mgr_ops';

-- Forget the plaintext variables as soon as they are used.
\unset pw_owner_admin
\unset pw_lab_baseline
\unset pw_emp_user
\unset pw_hr_user
\unset pw_mgr_sales
\unset pw_mgr_it
\unset pw_mgr_hr
\unset pw_mgr_finance
\unset pw_mgr_ops

-- Safe session defaults for every lab login (not owner_admin).
DO $$
DECLARE r text;
BEGIN
  FOREACH r IN ARRAY ARRAY['lab_baseline','emp_user','hr_user',
                           'mgr_sales','mgr_it','mgr_hr','mgr_finance','mgr_ops'] LOOP
    EXECUTE format('ALTER ROLE %I SET default_transaction_read_only = on', r);
    EXECUTE format('ALTER ROLE %I SET statement_timeout = %L', r, '3s');
    EXECUTE format('ALTER ROLE %I SET search_path = public', r);
  END LOOP;
END $$;

-- Database: nobody connects or creates temp tables unless granted.
SELECT format('REVOKE ALL ON DATABASE %I FROM PUBLIC', current_database()) \gexec
SELECT format('GRANT CONNECT ON DATABASE %I TO owner_admin, lab_baseline, emp_user, hr_user, '
              'mgr_sales, mgr_it, mgr_hr, mgr_finance, mgr_ops', current_database()) \gexec

-- Schema public: owned by owner_admin; no default access; no CREATE for anyone else.
ALTER SCHEMA public OWNER TO owner_admin;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO lab_baseline, emp_user, hr_user,
    mgr_sales, mgr_it, mgr_hr, mgr_finance, mgr_ops;
