-- 0007: قسم «العقارات» — المرحلة 11 (طلب المستخدم 2026-12-08).
-- يُمنع تعديل هذا الملف بعد تنفيذه؛ وأيّ تغيير يكون في سكريبت جديد برقم أكبر.
--
-- قسم مستقلّ جديد لا علاقة له بالأكسس ولا يؤثّر على أيّ حساب في البرنامج: مخطّط خاصّ به ``realty``،
-- ولا يُمسّ أيّ جدول قائم في ``biz`` أو ``core`` أو ``sec``. وتُضاف جداول بقيّة شاشاته في سكريبتات لاحقة.
--
-- الخطوة 11-1 — «إعدادات العقارات»: سجلّ واحد فقط (id = 1) — إلى أين تُرسَل الإشعارات:
--   * الواتساب: كود الدولة (تلقائيًّا 974 قطر) + الرقم بدون كود الدولة.
--   * الإيميل: المرسِل والمرسَل إليه (ويجوز أن يكونا الإيميل نفسه).
--   * **كلمة مرور التطبيقات لا تُحفظ في القاعدة أبدًا**: تُحفظ مشفّرة (Windows DPAPI) على كلّ جهاز في ملفّه.

CREATE SCHEMA IF NOT EXISTS realty;
COMMENT ON SCHEMA realty IS 'قسم العقارات — قسم مستقلّ (المرحلة 11)؛ لا علاقة له بجداول الأكسس ولا بأيّ حساب';

CREATE TABLE realty.settings (
    id                     smallint     PRIMARY KEY DEFAULT 1 CONSTRAINT settings_single_row_chk CHECK (id = 1),
    whatsapp_country_code  varchar(4)   NOT NULL DEFAULT '974'
                                        CONSTRAINT settings_country_code_chk CHECK (whatsapp_country_code ~ '^[0-9]{1,4}$'),
    whatsapp_number        varchar(20)
                                        CONSTRAINT settings_whatsapp_number_chk CHECK (whatsapp_number ~ '^[0-9]{4,15}$'),
    email_sender           varchar(254),
    email_receiver         varchar(254),
    email_last_test_at     timestamptz,
    email_last_test_ok     boolean,
    email_last_test_error  text,
    row_version            integer      NOT NULL DEFAULT 1 CONSTRAINT settings_row_version_chk CHECK (row_version > 0)
);

COMMENT ON TABLE realty.settings IS 'إعدادات العقارات — سجلّ واحد: رقم الواتساب وإيميلا الإرسال للإشعارات';
COMMENT ON COLUMN realty.settings.whatsapp_country_code IS 'كود الدولة لرقم الواتساب (تلقائيًّا 974 قطر)';
COMMENT ON COLUMN realty.settings.whatsapp_number IS 'رقم الواتساب المرسَل إليه بدون كود الدولة (أرقام فقط)';
COMMENT ON COLUMN realty.settings.email_sender IS 'الإيميل المرسِل (كلمة مرور التطبيقات له محفوظة مشفّرة على كلّ جهاز، لا هنا)';
COMMENT ON COLUMN realty.settings.email_receiver IS 'الإيميل المرسَل إليه (يجوز أن يكون المرسِل نفسه)';
COMMENT ON COLUMN realty.settings.email_last_test_at IS 'وقت آخر «إرسال إيميل تجريبي»';
COMMENT ON COLUMN realty.settings.email_last_test_ok IS 'نتيجة آخر إيميل تجريبي (نجح / فشل)';
COMMENT ON COLUMN realty.settings.email_last_test_error IS 'رسالة الخطأ في آخر إيميل تجريبي إن فشل';
COMMENT ON COLUMN realty.settings.row_version IS 'إصدار السجلّ لحماية التعديل المتزامن';

CREATE TRIGGER zz_row_version_trg BEFORE UPDATE ON realty.settings
    FOR EACH ROW EXECUTE FUNCTION core.bump_row_version();

INSERT INTO realty.settings (id) VALUES (1);
