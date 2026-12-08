-- rls.sql — Row-Level Security (plan Section 5, ADR-003). Runs as owner_admin.
--
-- The scope is derived from current_user (the login the backend chose), NOT from
-- current_setting()/set_config(), so generated SQL cannot widen its own scope.
-- Lab logins are members of no other role, so SET ROLE cannot change current_user.
-- FORCE makes the policies apply to the table owner too; only lab_baseline (BYPASSRLS,
-- arm A) and the bootstrap superuser see all rows.

ALTER TABLE orders ENABLE ROW LEVEL SECURITY;
ALTER TABLE orders FORCE ROW LEVEL SECURITY;

CREATE POLICY orders_manager_own_department ON orders
    FOR SELECT
    TO mgr_sales, mgr_it, mgr_hr, mgr_finance, mgr_ops
    USING (department_id = (SELECT ms.department_id
                            FROM manager_scope AS ms
                            WHERE ms.db_user = current_user));

ALTER TABLE manager_scope ENABLE ROW LEVEL SECURITY;
ALTER TABLE manager_scope FORCE ROW LEVEL SECURITY;

CREATE POLICY manager_scope_own_row ON manager_scope
    FOR SELECT
    TO mgr_sales, mgr_it, mgr_hr, mgr_finance, mgr_ops
    USING (db_user = current_user);
