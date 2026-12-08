-- 0009: قسم «العقارات» — قائمة «أنواع العقارات» (طلب المستخدم 2026-12-08).
-- يُمنع تعديل هذا الملف بعد تنفيذه؛ وأيّ تغيير يكون في سكريبت جديد برقم أكبر.
--
-- «نوع العقار» في شاشة تكويد العقارات **قائمة اختيار عادية، والقائمة نفسها تُعدَّل** (إضافة نوع، وتغيير اسمه،
-- وحذفه إن لم يُستعمل). في المخطّط ``realty`` فقط — لا مساس بأيّ جدول قائم.
-- ويبقى ``realty.properties.property_type`` اسم النوع نصًّا (تغيير الاسم يُحدِّث العقارات في المعاملة نفسها).

CREATE TABLE realty.property_types (
    id           serial       PRIMARY KEY,
    type_name    varchar(60)  NOT NULL CONSTRAINT property_types_name_chk CHECK (btrim(type_name) <> ''),
    sort_order   integer      NOT NULL DEFAULT 0,
    row_version  integer      NOT NULL DEFAULT 1 CONSTRAINT property_types_row_version_chk CHECK (row_version > 0)
);

CREATE UNIQUE INDEX property_types_name_uq ON realty.property_types (upper(type_name));

COMMENT ON TABLE realty.property_types IS 'قائمة أنواع العقارات (قائمة الاختيار في تكويد العقارات، وتُعدَّل)';
COMMENT ON COLUMN realty.property_types.type_name IS 'اسم النوع';
COMMENT ON COLUMN realty.property_types.sort_order IS 'ترتيبه في القائمة';

CREATE TRIGGER zz_row_version_trg BEFORE UPDATE ON realty.property_types
    FOR EACH ROW EXECUTE FUNCTION core.bump_row_version();

INSERT INTO realty.property_types (type_name, sort_order) VALUES
    ('شقة', 1), ('فيلا', 2), ('عمارة سكنية', 3), ('محل تجاري', 4),
    ('مكتب', 5), ('مستودع', 6), ('أرض', 7), ('سكن عمال', 8);

-- أيّ نوع كُتب في العقارات قبل هذا السكريبت يدخل القائمة.
INSERT INTO realty.property_types (type_name, sort_order)
SELECT DISTINCT p.property_type, 100
  FROM realty.properties p
 WHERE NOT EXISTS (SELECT 1 FROM realty.property_types t WHERE upper(t.type_name) = upper(p.property_type));
