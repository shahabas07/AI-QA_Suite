-- Keeps each customer's loans apart inside the database itself (row-level security).
-- An example for a version of this project with several customers: today it has one.
--
-- The usual way is for the program to add "WHERE tenant = ..." to every query. If it is
-- forgotten once, one customer sees another's loans. Here the database adds it, always.
--
-- The program must connect as an ordinary user, because superusers skip these rules. After
-- login it sets the customer, from the login and never from anything the customer typed:
--     SELECT set_config('app.tenant', 'customer-a', true);

CREATE TABLE IF NOT EXISTS loan_files (
    tenant   text  NOT NULL CHECK (tenant <> ''),
    document text  NOT NULL,
    answers  jsonb NOT NULL,
    PRIMARY KEY (tenant, document)
);

ALTER TABLE loan_files ENABLE ROW LEVEL SECURITY;
ALTER TABLE loan_files FORCE ROW LEVEL SECURITY;  -- the owner of the table is not exempt

DROP POLICY IF EXISTS own_rows_only ON loan_files;
CREATE POLICY own_rows_only ON loan_files
    USING (tenant = current_setting('app.tenant', true))        -- which rows can be seen
    WITH CHECK (tenant = current_setting('app.tenant', true));  -- which rows can be written
