-- 0004: فهارس للعمل على عدّة أجهزة وعبر الشبكة (ومنها Tailscale).
-- يُمنع تعديل هذا الملف بعد تنفيذه؛ وأيّ تغيير يكون في سكريبت جديد برقم أكبر.
--
-- لا حقول جديدة ولا علاقات جديدة (قرار المستخدم: حقول الجداول كما في الأكسس، ولا تُطبَّق إلا العلاقات
-- التي يفرضها الأكسس)؛ فهذا السكريبت يضيف فهارس فقط، وهي لا تغيّر البيانات ولا نتائج الحسابات.
--
-- القاعدة: كلّ عمود رقم مرجعي (ينتهي بـ _id) في المخطّطين biz و sec أوّلُ عمودٍ في فهرس، لأنّه يُستخدم في:
--   * الحسابات والكروت (مثلًا حساب العميل والمشروع من bank_transactions وبنود الفواتير الثلاثة)؛
--   * فحص «ما يمنع الحذف» (عدّ السجلّات في 14 جدولًا فيها project_id، و10 فيها customer_id، …)؛
--   * ربط البنود بالمشروع والعميل والوحدة.
-- فتبقى سرعة الشاشات ثابتة مهما كبرت البيانات، ولا يقفل فحصٌ طويل جدولًا عن الأجهزة الأخرى.
-- (الفهارس الموجودة من 0002 و0003 لا تُكرَّر — IF NOT EXISTS بأسمائها نفسها لو وُجدت.)

-- ---- الحركات البنكية (حساب العميل والمورد والمقاول والعامل والمشروع) ----------------
CREATE INDEX IF NOT EXISTS bank_transactions_project_id_idx          ON biz.bank_transactions (project_id);
CREATE INDEX IF NOT EXISTS bank_transactions_customer_id_idx         ON biz.bank_transactions (customer_id);
CREATE INDEX IF NOT EXISTS bank_transactions_supplier_id_idx         ON biz.bank_transactions (supplier_id);
CREATE INDEX IF NOT EXISTS bank_transactions_contractor_id_idx       ON biz.bank_transactions (contractor_id);
CREATE INDEX IF NOT EXISTS bank_transactions_worker_id_idx           ON biz.bank_transactions (worker_id);
CREATE INDEX IF NOT EXISTS bank_transactions_company_employee_id_idx ON biz.bank_transactions (company_employee_id);
CREATE INDEX IF NOT EXISTS bank_transactions_transaction_date_idx    ON biz.bank_transactions (transaction_date);

-- ---- بنود الفواتير الثلاثة (المشروع والعميل والوحدة) ---------------------------------
CREATE INDEX IF NOT EXISTS purchase_invoice_lines_project_id_idx    ON biz.purchase_invoice_lines (project_id);
CREATE INDEX IF NOT EXISTS purchase_invoice_lines_customer_id_idx   ON biz.purchase_invoice_lines (customer_id);
CREATE INDEX IF NOT EXISTS purchase_invoice_lines_unit_id_idx       ON biz.purchase_invoice_lines (unit_id);

CREATE INDEX IF NOT EXISTS contractor_invoice_lines_project_id_idx  ON biz.contractor_invoice_lines (project_id);
CREATE INDEX IF NOT EXISTS contractor_invoice_lines_customer_id_idx ON biz.contractor_invoice_lines (customer_id);
CREATE INDEX IF NOT EXISTS contractor_invoice_lines_unit_id_idx     ON biz.contractor_invoice_lines (unit_id);

CREATE INDEX IF NOT EXISTS worker_account_lines_project_id_idx      ON biz.worker_account_lines (project_id);
CREATE INDEX IF NOT EXISTS worker_account_lines_customer_id_idx     ON biz.worker_account_lines (customer_id);
CREATE INDEX IF NOT EXISTS worker_account_lines_unit_id_idx         ON biz.worker_account_lines (unit_id);

-- ---- رؤوس الفواتير --------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS purchase_invoices_customer_id_idx        ON biz.purchase_invoices (customer_id);
CREATE INDEX IF NOT EXISTS contractor_invoices_project_id_idx       ON biz.contractor_invoices (project_id);
CREATE INDEX IF NOT EXISTS contractor_invoices_customer_id_idx      ON biz.contractor_invoices (customer_id);
CREATE INDEX IF NOT EXISTS worker_account_entries_voucher_type_id_idx ON biz.worker_account_entries (voucher_type_id);

-- ---- المشاريع والأعمال الإضافية والدفعات ----------------------------------------------
CREATE INDEX IF NOT EXISTS projects_customer_id_idx                 ON biz.projects (customer_id);
CREATE INDEX IF NOT EXISTS project_extra_works_project_id_idx       ON biz.project_extra_works (project_id);
CREATE INDEX IF NOT EXISTS project_extra_works_customer_id_idx      ON biz.project_extra_works (customer_id);
CREATE INDEX IF NOT EXISTS contractor_payments_contractor_id_idx    ON biz.contractor_payments (contractor_id);
CREATE INDEX IF NOT EXISTS contractor_payments_project_id_idx       ON biz.contractor_payments (project_id);
CREATE INDEX IF NOT EXISTS consultant_accounts_consultant_id_idx    ON biz.consultant_accounts (consultant_id);
CREATE INDEX IF NOT EXISTS consultant_accounts_project_id_idx       ON biz.consultant_accounts (project_id);
CREATE INDEX IF NOT EXISTS consultant_payments_consultant_id_idx    ON biz.consultant_payments (consultant_id);
CREATE INDEX IF NOT EXISTS consultant_payments_project_id_idx       ON biz.consultant_payments (project_id);
CREATE INDEX IF NOT EXISTS old_customer_payments_customer_id_idx    ON biz.old_customer_payments (customer_id);
CREATE INDEX IF NOT EXISTS old_customer_payments_project_id_idx     ON biz.old_customer_payments (project_id);

-- ---- سندات الصرف -------------------------------------------------------------------------
CREATE INDEX IF NOT EXISTS payment_vouchers_voucher_no_idx          ON biz.payment_vouchers (voucher_no);
CREATE INDEX IF NOT EXISTS payment_vouchers_voucher_date_idx        ON biz.payment_vouchers (voucher_date);

-- ---- الجداول القديمة (نوع السند) -----------------------------------------------------------
CREATE INDEX IF NOT EXISTS old_expenses_voucher_type_id_idx          ON biz.old_expenses (voucher_type_id);
CREATE INDEX IF NOT EXISTS old_receipt_vouchers_voucher_type_id_idx  ON biz.old_receipt_vouchers (voucher_type_id);
CREATE INDEX IF NOT EXISTS old_supplier_vouchers_voucher_type_id_idx ON biz.old_supplier_vouchers (voucher_type_id);

-- ---- الصلاحيات: حذف صلاحية يحذف ما يتبعها (ON DELETE CASCADE) دون مسح الجدول كلّه -----------
CREATE INDEX IF NOT EXISTS role_permissions_permission_id_idx ON sec.role_permissions (permission_id);
CREATE INDEX IF NOT EXISTS user_permissions_permission_id_idx ON sec.user_permissions (permission_id);

-- ---- إحصاءات المخطِّط بعد الفهارس (ليختار الفهرس المناسب من أوّل تشغيل) ------------------
ANALYZE biz.bank_transactions, biz.purchase_invoice_lines, biz.contractor_invoice_lines,
        biz.worker_account_lines, biz.purchase_invoices, biz.contractor_invoices, biz.worker_account_entries,
        biz.projects, biz.project_units, biz.project_extra_works, biz.customers, biz.suppliers,
        biz.purchase_items, biz.contractors, biz.workers, biz.payment_vouchers,
        sec.role_permissions, sec.user_permissions;
