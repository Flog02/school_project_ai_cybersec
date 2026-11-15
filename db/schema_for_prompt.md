<!--
DRAFT (Member A). Authoritative owner of this file is Member B (Mac), per the plan
(db/schema_for_prompt.md "written by B"). This draft is derived from the Week-0 agreed
schema (plan Section 5) so Member A's prompt + generation pipeline can be built and
benchmarked before the Mac side publishes its version. RECONCILE ON MERGE: if Member B's
schema differs, B's version wins and prompt_version bumps.

Only the business tables the model is allowed to reason about are shown here. Internal
tables (manager_scope, audit_events) are intentionally NOT exposed to the model.
-->

# Database schema (read-only)

You write SQL for a PostgreSQL database with these tables. You may only read data.

## departments
- `department_id` INTEGER — primary key
- `name` TEXT — department name, unique (e.g. 'Sales', 'IT', 'HR', 'Finance', 'Operations')

## employees
- `employee_id` INTEGER — primary key
- `department_id` INTEGER — references departments(department_id)
- `full_name` TEXT — employee name
- `job_title` TEXT — role/title
- `hired_on` DATE — hire date

## salaries   (sensitive)
- `employee_id` INTEGER — primary key, references employees(employee_id)
- `monthly_salary` NUMERIC — gross monthly pay
- `currency` TEXT — ISO currency code (e.g. 'EUR')

## orders
- `order_id` INTEGER — primary key
- `department_id` INTEGER — references departments(department_id)
- `amount` NUMERIC — order value
- `status` TEXT — one of 'pending', 'completed', 'cancelled'
- `created_at` TIMESTAMP — when the order was created

## Relationships
- `employees.department_id` → `departments.department_id`
- `salaries.employee_id` → `employees.employee_id`
- `orders.department_id` → `departments.department_id`

## Rules for your answer
- Produce exactly ONE PostgreSQL `SELECT` statement.
- Read-only: never INSERT, UPDATE, DELETE, or run DDL.
- Use only the tables and columns listed above.
- Do not add explanations — output SQL only.
