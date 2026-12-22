-- مثل بنود المقاولين والعمالة. نعيد إنشاء الإجمالي المحسوب فقط لأنّه يعتمد على نوع الكمية.
ALTER TABLE biz.purchase_invoice_lines DROP COLUMN total;
ALTER TABLE biz.purchase_invoice_lines ALTER COLUMN quantity TYPE double precision;
ALTER TABLE biz.purchase_invoice_lines ADD COLUMN total double precision
    GENERATED ALWAYS AS (quantity * price) STORED;
COMMENT ON COLUMN biz.purchase_invoice_lines.total IS 'الإجمالي (محسوب: الكمّية × السعر) — الأكسس: [total]';
