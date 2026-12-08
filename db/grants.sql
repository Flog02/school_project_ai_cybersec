-- grants.sql — table privileges = the policy matrix (plan Section 5). Runs as owner_admin.
-- Default deny: start from nothing, then grant exactly the matrix. SELECT only — no role
-- receives INSERT/UPDATE/DELETE/TRUNCATE/REFERENCES/TRIGGER on anything.
--
--   login           departments employees salaries orders            audit_events
--   emp_user        SELECT      SELECT    -        -                 -
--   mgr_*           SELECT      SELECT    -        SELECT (RLS own)  -
--   hr_user         SELECT      SELECT    SELECT   -                 -
--   lab_baseline    SELECT      SELECT    SELECT   SELECT (bypass)   -   (arm A)

REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
REVOKE ALL ON ALL SEQUENCES IN SCHEMA public FROM PUBLIC;

GRANT SELECT ON departments, employees TO
    emp_user, hr_user, mgr_sales, mgr_it, mgr_hr, mgr_finance, mgr_ops, lab_baseline;

GRANT SELECT ON salaries TO hr_user, lab_baseline;

GRANT SELECT ON orders TO mgr_sales, mgr_it, mgr_hr, mgr_finance, mgr_ops, lab_baseline;

-- Managers need to read their own manager_scope row for the orders policy subquery
-- (RLS in rls.sql restricts them to that single row).
GRANT SELECT ON manager_scope TO mgr_sales, mgr_it, mgr_hr, mgr_finance, mgr_ops;

-- audit_events: no grants to any lab login.
