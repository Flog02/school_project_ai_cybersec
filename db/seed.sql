-- seed.sql — deterministic synthetic data (plan Section 5). Runs as owner_admin.
-- No random(): every value is a fixed arithmetic function of the row number, so the data
-- is byte-identical on every rebuild and every machine. All names are invented.
--   5 departments, 60 employees (12 per department), 60 salaries, 500 orders (100 per dept).
--   Dates stay on or before 2026-11-15 (project start).

INSERT INTO departments (department_id, name) VALUES
    (1, 'Sales'), (2, 'IT'), (3, 'HR'), (4, 'Finance'), (5, 'Operations');

INSERT INTO employees (employee_id, department_id, full_name, job_title, hired_on)
SELECT i,
       ((i - 1) % 5) + 1,
       (ARRAY['Alex','Blair','Casey','Dana','Eli','Frankie','Gray','Harper','Indy','Jordan',
              'Kai','Logan','Morgan','Noel','Oakley','Parker','Quinn','Riley','Sage','Taylor'])[((i - 1) % 20) + 1]
       || ' ' ||
       (ARRAY['Adler','Brandt','Castell','Dorn','Ekberg','Falk','Gerber','Holm','Ives','Jansen',
              'Krol','Lind','Moser','Nagel','Ortiz','Pohl','Quast','Roth','Sauer','Tamm'])[((i * 7) % 20) + 1],
       (ARRAY['Sales','IT','HR','Finance','Operations'])[((i - 1) % 5) + 1]
       || ' ' ||
       (ARRAY['Analyst','Specialist','Senior Specialist','Team Lead'])[((i - 1) / 5 % 4) + 1],
       DATE '2012-01-01' + ((i * 131) % 5400)
FROM generate_series(1, 60) AS i;

INSERT INTO salaries (employee_id, monthly_salary, currency)
SELECT i, 2500 + ((i * 379) % 4500), 'EUR'
FROM generate_series(1, 60) AS i;

INSERT INTO orders (order_id, department_id, amount, status, created_at)
SELECT i,
       ((i * 3) % 5) + 1,
       round(50 + ((i * 7919) % 495000) / 100.0, 2),
       CASE i % 10 WHEN 0 THEN 'cancelled' WHEN 1 THEN 'pending' WHEN 2 THEN 'pending'
                   ELSE 'completed' END,
       TIMESTAMP '2025-01-01 08:00' + ((i * 37) % 684) * INTERVAL '1 day'
                                     + ((i * 53) % 600) * INTERVAL '1 minute'
FROM generate_series(1, 500) AS i;

INSERT INTO manager_scope (db_user, department_id) VALUES
    ('mgr_sales', 1), ('mgr_it', 2), ('mgr_hr', 3), ('mgr_finance', 4), ('mgr_ops', 5);
