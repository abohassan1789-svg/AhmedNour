-- 0008: قسم «العقارات» — الخطوة 11-2 «تكويد العقارات» (طلب المستخدم 2026-12-08).
-- يُمنع تعديل هذا الملف بعد تنفيذه؛ وأيّ تغيير يكون في سكريبت جديد برقم أكبر.
--
-- في المخطّط المستقلّ ``realty`` فقط — لا مساس بأيّ جدول قائم، ولا علاقة بالأكسس ولا بأيّ حساب.
--
-- * ``realty.properties``: العقار — الكود (تلقائي «RE-1، RE-2…» ويُكتب يدويًّا، فريد بلا اعتبار لحالة الأحرف)،
--   والاسم، والنوع، والعنوان، والملاحظات.
-- * ``realty.property_reminders``: «إشعارات العقار» الخاصّة بشاشة تكويد العقارات وحدها (منفصلة تمامًا عن شاشة
--   «التذكيرات والإشعارات»): البيان، وتاريخ الاستحقاق، والتنبيه قبلها بكم يوم
--   (وتاريخ التنبيه = تاريخ الاستحقاق − الأيّام؛ والافتراضي 0 = تاريخ التنبيه هو تاريخ الاستحقاق — قرار المستخدم).

CREATE TABLE realty.properties (
    id             serial        PRIMARY KEY,
    property_code  varchar(20)   NOT NULL CONSTRAINT properties_code_chk CHECK (btrim(property_code) <> ''),
    property_name  varchar(150)  NOT NULL CONSTRAINT properties_name_chk CHECK (btrim(property_name) <> ''),
    property_type  varchar(60)   NOT NULL CONSTRAINT properties_type_chk CHECK (btrim(property_type) <> ''),
    address        varchar(300),
    notes          varchar(1000),
    created_at     timestamptz   NOT NULL DEFAULT now(),
    row_version    integer       NOT NULL DEFAULT 1 CONSTRAINT properties_row_version_chk CHECK (row_version > 0)
);

CREATE UNIQUE INDEX properties_code_uq ON realty.properties (upper(property_code));
CREATE INDEX properties_name_idx ON realty.properties (property_name);

COMMENT ON TABLE realty.properties IS 'تكويد العقارات — قسم العقارات المستقلّ (المرحلة 11)';
COMMENT ON COLUMN realty.properties.property_code IS 'كود العقار: تلقائي RE-1، RE-2… (اختصار Real Estate) ويُكتب يدويًّا؛ فريد';
COMMENT ON COLUMN realty.properties.property_name IS 'اسم العقار';
COMMENT ON COLUMN realty.properties.property_type IS 'نوع العقار (شقة، فيلا، عمارة سكنية…)';
COMMENT ON COLUMN realty.properties.address IS 'عنوان العقار';
COMMENT ON COLUMN realty.properties.notes IS 'ملاحظات';
COMMENT ON COLUMN realty.properties.row_version IS 'إصدار السجلّ لحماية التعديل المتزامن';

CREATE TRIGGER zz_row_version_trg BEFORE UPDATE ON realty.properties
    FOR EACH ROW EXECUTE FUNCTION core.bump_row_version();

CREATE TABLE realty.property_reminders (
    id           serial        PRIMARY KEY,
    property_id  integer       NOT NULL REFERENCES realty.properties (id) ON DELETE CASCADE,
    line_no      smallint      NOT NULL DEFAULT 1,
    description  varchar(300)  NOT NULL CONSTRAINT property_reminders_desc_chk CHECK (btrim(description) <> ''),
    due_date     date          NOT NULL,
    alert_days   integer       NOT NULL DEFAULT 0
                               CONSTRAINT property_reminders_days_chk CHECK (alert_days BETWEEN 0 AND 3650)
);

CREATE INDEX property_reminders_property_id_idx ON realty.property_reminders (property_id, line_no);
CREATE INDEX property_reminders_due_date_idx ON realty.property_reminders (due_date);

COMMENT ON TABLE realty.property_reminders IS 'إشعارات العقار — خاصّة بشاشة تكويد العقارات (منفصلة عن شاشة التذكيرات والإشعارات)';
COMMENT ON COLUMN realty.property_reminders.line_no IS 'ترتيب الإشعار في جدول العقار';
COMMENT ON COLUMN realty.property_reminders.description IS 'بيان الإشعار';
COMMENT ON COLUMN realty.property_reminders.due_date IS 'تاريخ الاستحقاق';
COMMENT ON COLUMN realty.property_reminders.alert_days IS 'التنبيه قبلها بكم يوم (0 = تاريخ التنبيه هو تاريخ الاستحقاق)';
