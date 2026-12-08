-- 0011: قسم «العقارات» — الخطوة 11-3 «عقود إيجار العقارات + جدول الشيكات التلقائي»
-- (الصورة المعتمدة 2026-12-08: design_review/realty_leases/mockup.png).
-- يُمنع تعديل هذا الملف بعد تنفيذه؛ وأيّ تغيير يكون في سكريبت جديد برقم أكبر.
--
-- في المخطّط المستقلّ ``realty`` فقط — لا مساس بأيّ جدول قائم، ولا علاقة بالأكسس ولا بأيّ حساب
-- (المبالغ للعرض فقط — قرار المستخدم).
--
-- * ``realty.leases``: رأس العقد — رقم العقد (تلقائي «LE-1، LE-2…» ويُكتب يدويًّا، فريد)، والعقار، والمستأجر،
--   وتاريخ البداية، ومدّة العقد بالسنوات، وتاريخ النهاية (تلقائيًّا = البداية + المدّة − يوم، ويُعدَّل)؛
--   وبيانات «توزيع الشيكات»: طريقة التحصيل (شهري · ربع سنوي · نصف سنوي · سنوي)، ومبلغ الشيك، وتاريخ أوّل شيك،
--   ورقم أوّل شيك، واسم البنك، والتنبيه قبل الشيك بكم يوم.
-- * ``realty.lease_cheques``: جدول الشيكات — يُوزَّع تلقائيًّا من الرأس ثمّ يُعدَّل أيّ شيك: رقمه وتاريخه ومبلغه
--   وبنكه وأيّام تنبيهه وحالته (لم يُحصَّل · محصَّل · مرتجع — للعرض؛ والمحصَّل يخرج من الجرس).
-- * «✓ تمّ» لشيكات العقود في الجرس يُحفظ في ``realty.reminder_dismissals`` (السكريبت 0010) بالمصدر 'lease'.

CREATE TABLE realty.leases (
    id                 serial         PRIMARY KEY,
    lease_code         varchar(20)    NOT NULL CONSTRAINT leases_code_chk CHECK (btrim(lease_code) <> ''),
    property_id        integer        NOT NULL REFERENCES realty.properties (id) ON DELETE RESTRICT,
    tenant_name        varchar(150)   NOT NULL CONSTRAINT leases_tenant_chk CHECK (btrim(tenant_name) <> ''),
    start_date         date           NOT NULL,
    duration_years     smallint       NOT NULL CONSTRAINT leases_years_chk CHECK (duration_years BETWEEN 1 AND 99),
    end_date           date           NOT NULL,
    collection_method  varchar(12)    NOT NULL DEFAULT 'monthly'
                                      CONSTRAINT leases_method_chk
                                      CHECK (collection_method IN ('monthly', 'quarterly', 'semiannual', 'annual')),
    cheque_amount      numeric(14, 2) NOT NULL CONSTRAINT leases_amount_chk CHECK (cheque_amount > 0),
    first_cheque_date  date           NOT NULL,
    first_cheque_no    varchar(20)    NOT NULL CONSTRAINT leases_first_no_chk CHECK (btrim(first_cheque_no) <> ''),
    bank_name          varchar(100)   NOT NULL CONSTRAINT leases_bank_chk CHECK (btrim(bank_name) <> ''),
    alert_days         integer        NOT NULL DEFAULT 0
                                      CONSTRAINT leases_days_chk CHECK (alert_days BETWEEN 0 AND 3650),
    created_at         timestamptz    NOT NULL DEFAULT now(),
    row_version        integer        NOT NULL DEFAULT 1 CONSTRAINT leases_row_version_chk CHECK (row_version > 0),
    CONSTRAINT leases_dates_chk CHECK (end_date >= start_date)
);

CREATE UNIQUE INDEX leases_code_uq ON realty.leases (upper(lease_code));
CREATE INDEX leases_property_id_idx ON realty.leases (property_id);

COMMENT ON TABLE realty.leases IS 'عقود إيجار العقارات — قسم العقارات المستقلّ (المرحلة 11، الخطوة 11-3)؛ المبالغ للعرض فقط';
COMMENT ON COLUMN realty.leases.lease_code IS 'رقم العقد: تلقائي LE-1، LE-2… (اختصار Lease) ويُكتب يدويًّا؛ فريد';
COMMENT ON COLUMN realty.leases.property_id IS 'العقار (من تكويد العقارات)';
COMMENT ON COLUMN realty.leases.tenant_name IS 'اسم المستأجر';
COMMENT ON COLUMN realty.leases.start_date IS 'تاريخ بداية العقد';
COMMENT ON COLUMN realty.leases.duration_years IS 'مدّة العقد بالسنوات';
COMMENT ON COLUMN realty.leases.end_date IS 'تاريخ نهاية العقد (تلقائيًّا = البداية + المدّة − يوم، ويُعدَّل)';
COMMENT ON COLUMN realty.leases.collection_method IS 'طريقة التحصيل: monthly شهري · quarterly ربع سنوي · semiannual نصف سنوي · annual سنوي';
COMMENT ON COLUMN realty.leases.cheque_amount IS 'مبلغ الشيك (للعرض فقط)';
COMMENT ON COLUMN realty.leases.first_cheque_date IS 'تاريخ أوّل شيك';
COMMENT ON COLUMN realty.leases.first_cheque_no IS 'رقم أوّل شيك (ثمّ يزيد واحدًا لكلّ شيك)';
COMMENT ON COLUMN realty.leases.bank_name IS 'اسم البنك';
COMMENT ON COLUMN realty.leases.alert_days IS 'التنبيه قبل الشيك بكم يوم (يُطبَّق على كلّ الشيكات عند التوزيع)';
COMMENT ON COLUMN realty.leases.row_version IS 'إصدار السجلّ لحماية التعديل المتزامن';

CREATE TRIGGER zz_row_version_trg BEFORE UPDATE ON realty.leases
    FOR EACH ROW EXECUTE FUNCTION core.bump_row_version();

CREATE TABLE realty.lease_cheques (
    id           serial          PRIMARY KEY,
    lease_id     integer         NOT NULL REFERENCES realty.leases (id) ON DELETE CASCADE,
    line_no      smallint        NOT NULL DEFAULT 1,
    cheque_no    varchar(20)     NOT NULL CONSTRAINT lease_cheques_no_chk CHECK (btrim(cheque_no) <> ''),
    cheque_date  date            NOT NULL,
    amount       numeric(14, 2)  NOT NULL CONSTRAINT lease_cheques_amount_chk CHECK (amount > 0),
    bank_name    varchar(100)    NOT NULL CONSTRAINT lease_cheques_bank_chk CHECK (btrim(bank_name) <> ''),
    alert_days   integer         NOT NULL DEFAULT 0
                                 CONSTRAINT lease_cheques_days_chk CHECK (alert_days BETWEEN 0 AND 3650),
    status       varchar(10)     NOT NULL DEFAULT 'pending'
                                 CONSTRAINT lease_cheques_status_chk CHECK (status IN ('pending', 'collected', 'returned'))
);

CREATE INDEX lease_cheques_lease_id_idx ON realty.lease_cheques (lease_id, line_no);
CREATE INDEX lease_cheques_date_idx ON realty.lease_cheques (cheque_date);

COMMENT ON TABLE realty.lease_cheques IS 'جدول شيكات عقد الإيجار — يُوزَّع تلقائيًّا ويُعدَّل أيّ شيك (للعرض فقط)';
COMMENT ON COLUMN realty.lease_cheques.line_no IS 'ترتيب الشيك في جدول العقد';
COMMENT ON COLUMN realty.lease_cheques.cheque_no IS 'رقم الشيك';
COMMENT ON COLUMN realty.lease_cheques.cheque_date IS 'تاريخ الشيك (= تاريخ الاستحقاق في الجرس)';
COMMENT ON COLUMN realty.lease_cheques.amount IS 'مبلغ الشيك (للعرض فقط)';
COMMENT ON COLUMN realty.lease_cheques.bank_name IS 'اسم البنك';
COMMENT ON COLUMN realty.lease_cheques.alert_days IS 'التنبيه قبل الشيك بكم يوم (تاريخ التنبيه = تاريخ الشيك − الأيّام)';
COMMENT ON COLUMN realty.lease_cheques.status IS 'حالة الشيك: pending لم يُحصَّل · collected محصَّل (يخرج من الجرس) · returned مرتجع';
