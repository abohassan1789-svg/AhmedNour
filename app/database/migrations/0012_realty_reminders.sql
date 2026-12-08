-- 0012: قسم «العقارات» — الخطوة 11-4 «التذكيرات والإشعارات»
-- (الصورة المعتمدة 2026-12-08: design_review/realty_reminders/mockup.png).
-- يُمنع تعديل هذا الملف بعد تنفيذه؛ وأيّ تغيير يكون في سكريبت جديد برقم أكبر.
--
-- في المخطّط المستقلّ ``realty`` فقط — لا مساس بأيّ جدول قائم، ولا علاقة بالأكسس ولا بأيّ حساب.
--
-- * ``realty.reminders``: تذكيرات أخرى غير الإيجار تُضاف يدويًّا (شاشة إدخال عادية — قرار المستخدم)، **مرّة واحدة
--   لكلّ تذكير بلا تكرار** (قراره): رقم التذكير (تلقائي «RM-1، RM-2…» ويُكتب يدويًّا، فريد)، والبيان، والعقار
--   (اختياري: الفارغ = تذكير عامّ)، ونوع التذكير، وتاريخ الاستحقاق، والتنبيه قبلها بكم يوم (0 افتراضيًّا = تاريخ
--   التنبيه هو تاريخ الاستحقاق، ويُعدَّل أيٌّ منهما)، والملاحظات؛ و**«✓ تمّ»** (من الشاشة ومن الجرس) في السجلّ نفسه
--   (``done_at`` و``done_by``)، و«إرجاع» يُفرغهما. وما تمّ يبقى في الشاشة ويخرج من الجرس.
--   (لا يُستعمل ``realty.reminder_dismissals`` لأنّ عقاره إلزامي، والتذكير قد يكون عامًّا بلا عقار.)
-- * ``realty.reminder_types``: قائمة «أنواع التذكيرات» (قائمة اختيار تُعدَّل بالزرّ ✎ كأنواع العقارات).
-- * التذكيرات مصدر ثالث لجرس الإشعارات (المصدر 'manual') على تاريخ التنبيه.

CREATE TABLE realty.reminder_types (
    id           serial       PRIMARY KEY,
    type_name    varchar(60)  NOT NULL CONSTRAINT reminder_types_name_chk CHECK (btrim(type_name) <> ''),
    sort_order   integer      NOT NULL DEFAULT 0,
    row_version  integer      NOT NULL DEFAULT 1 CONSTRAINT reminder_types_row_version_chk CHECK (row_version > 0)
);

CREATE UNIQUE INDEX reminder_types_name_uq ON realty.reminder_types (upper(type_name));

COMMENT ON TABLE realty.reminder_types IS 'قائمة أنواع التذكيرات (قائمة الاختيار في شاشة التذكيرات والإشعارات، وتُعدَّل)';
COMMENT ON COLUMN realty.reminder_types.type_name IS 'اسم النوع';
COMMENT ON COLUMN realty.reminder_types.sort_order IS 'ترتيبه في القائمة';

CREATE TRIGGER zz_row_version_trg BEFORE UPDATE ON realty.reminder_types
    FOR EACH ROW EXECUTE FUNCTION core.bump_row_version();

INSERT INTO realty.reminder_types (type_name, sort_order) VALUES
    ('تجديد رخصة', 1), ('صيانة', 2), ('تأمين', 3), ('كهرباء وماء', 4), ('رسوم', 5),
    ('فحص', 6), ('عقود خدمات', 7), ('أخرى', 8);

CREATE TABLE realty.reminders (
    id             serial         PRIMARY KEY,
    reminder_code  varchar(20)    NOT NULL CONSTRAINT reminders_code_chk CHECK (btrim(reminder_code) <> ''),
    description    varchar(300)   NOT NULL CONSTRAINT reminders_desc_chk CHECK (btrim(description) <> ''),
    property_id    integer        REFERENCES realty.properties (id) ON DELETE RESTRICT,
    reminder_type  varchar(60)    NOT NULL CONSTRAINT reminders_type_chk CHECK (btrim(reminder_type) <> ''),
    due_date       date           NOT NULL,
    alert_days     integer        NOT NULL DEFAULT 0
                                  CONSTRAINT reminders_days_chk CHECK (alert_days BETWEEN 0 AND 3650),
    notes          varchar(1000),
    done_at        timestamptz,
    done_by        integer        REFERENCES sec.app_users (id) ON DELETE SET NULL,
    created_at     timestamptz    NOT NULL DEFAULT now(),
    row_version    integer        NOT NULL DEFAULT 1 CONSTRAINT reminders_row_version_chk CHECK (row_version > 0)
);

CREATE UNIQUE INDEX reminders_code_uq ON realty.reminders (upper(reminder_code));
CREATE INDEX reminders_property_id_idx ON realty.reminders (property_id);
CREATE INDEX reminders_due_date_idx ON realty.reminders (due_date);

COMMENT ON TABLE realty.reminders IS 'التذكيرات والإشعارات — تذكيرات أخرى غير الإيجار تُضاف يدويًّا، مرّة واحدة (المرحلة 11، الخطوة 11-4)';
COMMENT ON COLUMN realty.reminders.reminder_code IS 'رقم التذكير: تلقائي RM-1، RM-2… (اختصار Reminder) ويُكتب يدويًّا؛ فريد';
COMMENT ON COLUMN realty.reminders.description IS 'بيان التذكير';
COMMENT ON COLUMN realty.reminders.property_id IS 'العقار (اختياري: الفارغ = تذكير عامّ)';
COMMENT ON COLUMN realty.reminders.reminder_type IS 'نوع التذكير (من قائمة أنواع التذكيرات)';
COMMENT ON COLUMN realty.reminders.due_date IS 'تاريخ الاستحقاق';
COMMENT ON COLUMN realty.reminders.alert_days IS 'التنبيه قبلها بكم يوم (0 = تاريخ التنبيه هو تاريخ الاستحقاق)';
COMMENT ON COLUMN realty.reminders.notes IS 'ملاحظات';
COMMENT ON COLUMN realty.reminders.done_at IS '«✓ تمّ»: وقت التعليم (الفارغ = لم يتمّ؛ وما تمّ يخرج من الجرس)';
COMMENT ON COLUMN realty.reminders.done_by IS 'من علّمه «تمّ»';
COMMENT ON COLUMN realty.reminders.row_version IS 'إصدار السجلّ لحماية التعديل المتزامن';

CREATE TRIGGER zz_row_version_trg BEFORE UPDATE ON realty.reminders
    FOR EACH ROW EXECUTE FUNCTION core.bump_row_version();
