-- عملاء العقارات مستقلون تمامًا عن عملاء المشاريع والعقود.
CREATE TABLE realty.customers (
    id integer GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    customer_name varchar(150) NOT NULL CHECK (btrim(customer_name) <> ''),
    row_version integer NOT NULL DEFAULT 1 CHECK (row_version > 0)
);
CREATE UNIQUE INDEX realty_customers_name_uq ON realty.customers (upper(btrim(customer_name)));
CREATE TRIGGER zz_row_version_trg BEFORE UPDATE ON realty.customers
    FOR EACH ROW EXECUTE FUNCTION core.bump_row_version();
COMMENT ON TABLE realty.customers IS 'عملاء العقارات';
COMMENT ON COLUMN realty.customers.id IS 'كود العميل التلقائي';
COMMENT ON COLUMN realty.customers.customer_name IS 'اسم العميل';
