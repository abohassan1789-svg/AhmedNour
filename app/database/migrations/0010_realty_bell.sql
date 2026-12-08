-- 0010: قسم «العقارات» — «جرس الإشعارات» (المرحلة 11، الخطوة 11-5 — الصورة المعتمدة 2026-12-08).
-- يُمنع تعديل هذا الملف بعد تنفيذه؛ وأيّ تغيير يكون في سكريبت جديد برقم أكبر.
--
-- زرّ «✓ تمّ» في لوحة الجرس يُخفي الإشعار من الجرس (ويُرى من «ما عُلِّم تمّ» ويُرجَع منها). يُحفظ هنا وحده —
-- **دون مساس بجدول الإشعارات** ``realty.property_reminders`` ولا بأيّ جدول قائم.
--
-- المفتاح: العقار + بيان الإشعار + تاريخ الاستحقاق — لا رقم سطر الإشعار، لأنّ حفظ شاشة «تكويد العقارات»
-- يُعيد كتابة سطور الإشعارات بأرقام جديدة. فإن تغيّر بيان الإشعار أو تاريخ استحقاقه عاد إلى الجرس من جديد.
-- و``source`` مصدر الإشعار ('property' = إشعارات «تكويد العقارات»)، وتُضاف المصادر اللاحقة (الإيجارات 11-3،
-- والتذكيرات 11-4) في سكريبتاتها.

CREATE TABLE realty.reminder_dismissals (
    id            serial        PRIMARY KEY,
    source        varchar(20)   NOT NULL DEFAULT 'property'
                                CONSTRAINT reminder_dismissals_source_chk CHECK (btrim(source) <> ''),
    property_id   integer       NOT NULL REFERENCES realty.properties (id) ON DELETE CASCADE,
    description   varchar(300)  NOT NULL,
    due_date      date          NOT NULL,
    dismissed_by  integer       REFERENCES sec.app_users (id) ON DELETE SET NULL,
    dismissed_at  timestamptz   NOT NULL DEFAULT now()
);

CREATE UNIQUE INDEX reminder_dismissals_key_uq
    ON realty.reminder_dismissals (source, property_id, description, due_date);

COMMENT ON TABLE realty.reminder_dismissals IS 'جرس الإشعارات: ما عُلِّم «تمّ» فخرج من الجرس (دون مساس بجدول الإشعارات)';
COMMENT ON COLUMN realty.reminder_dismissals.source IS 'مصدر الإشعار: property = إشعارات تكويد العقارات';
COMMENT ON COLUMN realty.reminder_dismissals.property_id IS 'العقار';
COMMENT ON COLUMN realty.reminder_dismissals.description IS 'بيان الإشعار وقت التعليم';
COMMENT ON COLUMN realty.reminder_dismissals.due_date IS 'تاريخ الاستحقاق وقت التعليم (إن تغيّر عاد الإشعار إلى الجرس)';
COMMENT ON COLUMN realty.reminder_dismissals.dismissed_by IS 'من علّمه «تمّ»';
COMMENT ON COLUMN realty.reminder_dismissals.dismissed_at IS 'وقت التعليم';
