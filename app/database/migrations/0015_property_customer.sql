-- يظل العميل اختياريًا للعقارات الموجودة والجديدة، ولا يرتبط بعملاء المشاريع.
ALTER TABLE realty.properties ADD COLUMN customer_id integer
    REFERENCES realty.customers(id) ON DELETE RESTRICT;
CREATE INDEX properties_customer_id_idx ON realty.properties (customer_id);
COMMENT ON COLUMN realty.properties.customer_id IS 'عميل العقارات';
