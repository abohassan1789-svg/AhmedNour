"""سجلّ الأقسام والشاشات والصلاحيات — المصدر الوحيد للشريط الأخضر والقائمة المنبثقة ومصفوفة الصلاحيات
(الفكرة نفسها في Itec).

* رمز الصلاحية دائمًا ``module.target.action`` (مثل ``pur.suppliers.view``)، و``module`` هو معرّف القسم.
* تُضاف أيّ شاشة هنا **مرّة واحدة** فتظهر في القائمة، وتتولّد صلاحياتها في ``sec.permissions``
  عند فتح البرنامج (المزامنة).
* توزيع الشاشات على الأقسام معتمد من المستخدم (2026-12-01) — القسم 2-ب في الخطّة.
* **إجراءات كلّ شاشة من شاشات الأكسس مأخوذة من أزرارها الظاهرة في الأكسس** (دراسة الأزرار
  في 2026-12-01): «جديد» = إضافة، «تعديل» = تعديل، «حفظ» = حفظ، «حذف» = حذف، «طباعة/معاينة» = طباعة،
  وحفظ PDF أو التصدير = تصدير. والعرض موجود دائمًا.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# (الرمز، العربي، الإنجليزي) — الترتيب = ترتيب أعمدة المصفوفة.
SCREEN_ACTIONS: tuple[tuple[str, str, str], ...] = (
    ("view", "عرض", "View"),
    ("create", "إضافة", "Create"),
    ("edit", "تعديل", "Edit"),
    ("save", "حفظ", "Save"),
    ("delete", "حذف", "Delete"),
    ("delete_all", "حذف الكلّ", "Delete All"),
    ("print", "طباعة", "Print"),
    ("export", "تصدير", "Export"),
    # المرحلة 8-ب (2026-12-02): إضافة مرفقات (صور و PDF) إلى السجلّ؛ والعرض والتنزيل بـ«عرض»، والحذف بـ«حذف».
    ("attach", "إرفاق", "Attach"),
)

REPORT_ACTIONS: tuple[tuple[str, str, str], ...] = (
    ("view", "عرض", "View"),
    ("preview", "معاينة", "Preview"),
    ("filter", "تصفية", "Filter"),
    ("print", "طباعة", "Print"),
    ("export", "تصدير", "Export"),
)

# إجراءات حسّاسة تُوضع لها كلمة مرور عند منحها، ويسأل البرنامج عنها قبل التنفيذ.
PASSWORD_ACTIONS: tuple[str, ...] = ("delete_all",)

ACTION_NAMES_AR = {code: ar for code, ar, _en in (*SCREEN_ACTIONS, *REPORT_ACTIONS)}
ACTION_NAMES_EN = {code: en for code, _ar, en in (*SCREEN_ACTIONS, *REPORT_ACTIONS)}

CATEGORY = {"screen": ("الشاشات", "Screens"), "report": ("التقارير", "Reports")}

# مجموعات إجراءات متكرّرة.
_MASTER = ("view", "create", "edit", "save", "delete")      # شاشات البيانات الأساسية والفواتير


@dataclass(frozen=True)
class Target:
    """شاشة أو تقرير في القائمة."""

    code: str                      # مفتاح الشاشة
    name_ar: str
    name_en: str
    kind: str = "screen"           # screen / report
    actions: tuple[str, ...] = ()  # فارغة = كلّ إجراءات النوع
    icon: str = ""

    def action_codes(self) -> tuple[str, ...]:
        all_codes = tuple(c for c, _a, _e in (REPORT_ACTIONS if self.kind == "report" else SCREEN_ACTIONS))
        if not self.actions:
            return all_codes
        unknown = set(self.actions) - set(all_codes)
        if unknown:
            raise ValueError(f"إجراءات غير معروفة للشاشة {self.code}: {sorted(unknown)}")
        return tuple(c for c in all_codes if c in self.actions)   # بترتيب الأعمدة نفسه


@dataclass(frozen=True)
class Group:
    title: str | None              # None = دون عنوان فرعي
    targets: tuple[Target, ...]
    icon: str = ""


@dataclass(frozen=True)
class Section:
    id: str                        # = module_code
    title: str
    title_en: str
    icon: str
    groups: tuple[Group, ...] = field(default_factory=tuple)
    bottom: bool = False           # «النظام والصلاحيات» منفردًا في أسفل الشريط
    separated: bool = False        # خطّ فاصل قبل القسم في الشريط (قسم «العقارات» المستقلّ)

    def targets(self) -> list[Target]:
        return [t for g in self.groups for t in g.targets]


# ---------------------------------------------------------------------------
# الأقسام بترتيب الشريط الأخضر. أسماء شاشات الأكسس = أسماء أزرار Main حرفيًّا (القاعدة 1).
# ---------------------------------------------------------------------------
SECTIONS: tuple[Section, ...] = (
    # لوحة المؤشرات (قرار المستخدم 2026-12-02، قبل التقارير): لوحتان مستقلّتان يختار المستخدم أيّهما —
    # «داشبورد 1» (النموذج 2: البطاقات الملوّنة الكبيرة) و«داشبورد 2» (النموذج 5: الداكن). كأزرار التقارير:
    # للقراءة فقط، وصلاحياتها عرض · طباعة (ومعها PDF) · تصدير (Excel من نوافذ التفاصيل).
    Section("dash", "لوحة المؤشرات", "Dashboard", "📊", groups=(
        Group(None, (
            Target("dashboard_1", "داشبورد 1", "Dashboard 1", kind="report", icon="📊",
                   actions=("view", "print", "export")),
            Target("dashboard_2", "داشبورد 2", "Dashboard 2", kind="report", icon="🌙",
                   actions=("view", "print", "export")),
        )),
    )),
    Section("proj", "المشاريع", "Projects", "🏗", groups=(
        Group(None, (
            # + طباعة وتصدير: من تطوير الشاشة المعتمد (2026-12-01)، وليسا في أزرار الأكسس.
            Target("customers", "العملاء", "Customers", icon="👤", actions=(*_MASTER, "print", "export", "attach")),
            Target("projects", "المشاريع", "Projects", icon="🏢", actions=(*_MASTER, "print", "export", "attach")),
            Target("extra_works", "أعمال إضافية", "Extra Works", icon="➕", actions=(*_MASTER, "print", "export", "attach")),
            # بقالب التقارير (المرحلة 10-أ): عرض · معاينة · طباعة · تصدير — «معاينة/طباعة» في الأكسس لـAccProject.
            Target("project_profits", "أرباح المشاريع", "Project Profits", kind="report", icon="💰",
                   actions=("view", "preview", "print", "export")),
            # «التقرير التفصيلي للمشروع» (الأكسس: AccProject من شاشة FMO3amil) — بقالب التقارير (المرحلة 10-أ).
            Target("project_detail", "التقرير التفصيلي للمشروع", "Project Detail Report", kind="report", icon="📑",
                   actions=("view", "preview", "print", "export")),
        )),
    )),
    Section("pur", "المشتريات", "Purchases", "📦", groups=(
        Group(None, (
            Target("purchase_invoice", "فاتورة شراء", "Purchase Invoice", icon="🧾",
                   actions=(*_MASTER, "print", "export", "attach")),
            # + طباعة وتصدير: من تطوير الشاشة المعتمد (2026-12-01)، وليسا في أزرار الأكسس.
            Target("suppliers", "الموردين", "Suppliers", icon="🚚", actions=(*_MASTER, "print", "export", "attach")),
            Target("purchase_items", "أصناف المشتريات", "Purchase Items", icon="🗂",
                   actions=(*_MASTER, "print", "export", "attach")),
        )),
    )),
    Section("con", "المقاولين", "Contractors", "🧱", groups=(
        Group(None, (
            # + طباعة وتصدير: من تطوير الشاشة المعتمد (2026-12-02)، وليسا في أزرار الأكسس.
            Target("contractors", "المقاولين", "Contractors", icon="👷", actions=(*_MASTER, "print", "export", "attach")),
            # «طباعة» و«معاينة + PDF» (يحفظ الفاتورة PDF).
            Target("subcontracts", "عقود مقاولي الباطن", "Subcontractor Contracts", icon="📝",
                   actions=(*_MASTER, "print", "export", "attach")),
        )),
    )),
    Section("wrk", "العمال", "Workers", "👷", groups=(
        Group(None, (
            Target("workers", "العمال", "Workers", icon="🧑", actions=(*_MASTER, "print", "export", "attach")),
            Target("worker_accounts", "حساب العمال", "Worker Accounts", icon="🧮",
                   actions=(*_MASTER, "print", "export", "attach")),
        )),
    )),
    Section("bank", "البنك", "Bank", "🏦", groups=(
        Group(None, (
            # «طباعة» إشعار حركة البنك وكشف حساب البنك، و«تصدير Excel» (تطوير؛ لا طباعة في الأكسس).
            Target("bank", "البنك", "Bank", icon="🏦", actions=(*_MASTER, "print", "export", "attach")),
            # في الأكسس لا يظهر غير «تعديل» و«حفظ».
            Target("bank_opening_balance", "رصيد أول للمدة للبنك", "Bank Opening Balance", icon="🏁",
                   actions=("view", "edit", "save", "attach")),
            # «طباعة» سند الصرف بتصميم الأكسس بالضبط (المرحلة 9-ب)، و«تصدير Excel» (تطوير).
            Target("receipt", "الإيصال", "Receipt", icon="🧾", actions=(*_MASTER, "print", "export", "attach")),
        )),
    )),
    Section("rep", "التقارير", "Reports", "📈", groups=(
        # قرار المستخدم (2026-12-02): القسم مثل بقيّة الأقسام — كلّ تقرير زرّ مستقلّ يفتح شاشته مباشرةً، ولا شاشة
        # «التقارير» وسيطة (كنموذج Reports في الأكسس). الأسماء كما في نموذج Reports حرفيًّا. وكلّ تقرير له
        # «معاينة» و«طباعة» و«PDF» و«تصدير Excel» (صلاحيات التقارير كما في Itec)؛ وشاشاتها تُبنى في مرحلة التقارير (9)، وحتى ذلك الحين «قيد الإنشاء».
        Group(None, (
            Target("purchase_report", "تقرير المشتريات", "Purchases Report", kind="report", icon="🧾",
                   actions=("view", "preview", "print", "export")),
            Target("contracts_report", "تقرير عقود المقاولين", "Contractor Contracts Report", kind="report", icon="👷",
                   actions=("view", "preview", "print", "export")),
            Target("daily_labor_report", "تقرير حساب العمالة اليومية", "Daily Labor Account Report", kind="report",
                   icon="🧮", actions=("view", "preview", "print", "export")),
            Target("supplier_statement", "كشف حساب مورد", "Supplier Statement", kind="report", icon="🚚",
                   actions=("view", "preview", "print", "export")),
            Target("contractor_statement", "كشف حساب مقاول", "Contractor Statement", kind="report", icon="👷",
                   actions=("view", "preview", "print", "export")),
            Target("worker_statement", "كشف حساب عامل", "Worker Statement", kind="report", icon="🧑",
                   actions=("view", "preview", "print", "export")),
            Target("bank_statement", "كشف حساب بنك", "Bank Statement", kind="report", icon="🏦",
                   actions=("view", "preview", "print", "export")),
            Target("customer_statement", "كشف حساب عميل", "Customer Statement", kind="report", icon="👤",
                   actions=("view", "preview", "print", "export")),
            Target("customers_projects_total", "إجمالى مشاريع العملاء", "Customers Projects Total", kind="report", icon="📊",
                   actions=("view", "preview", "print", "export")),
        )),
    )),
    # المرحلة 11 — قسم «العقارات» (طلب المستخدم 2026-12-08): قسم مستقلّ جديد لا علاقة له بالأكسس ولا يؤثّر على أيّ
    # حساب، تحت «التقارير» يفصله خطّ، وكلّ ما يخصّه (شاشاته وتقاريره) داخله وحده. «إعدادات العقارات» سجلّ واحد:
    # عرض · تعديل · حفظ.
    Section("realty", "العقارات", "Real Estate", "🏘", separated=True, groups=(
        Group(None, (
            Target("realty_customers", "عملاء العقارات", "Real Estate Customers", icon="👥",
                   actions=("view", "create", "edit", "save", "delete", "print", "export")),
            # 11-2: رأس + إشعارات العقار (لا طباعة الآن — التقارير في 11-7).
            # 11-9: و«إرفاق» (زرّ «📎 المرفقات» قبل «خروج»، بنظام المرفقات المعتمد 8-ب).
            Target("realty_properties", "تكويد العقارات", "Property Coding", icon="🏘",
                   actions=("view", "create", "edit", "save", "delete", "export", "attach")),
            # 11-3: رأس العقد + جدول الشيكات (يُوزَّع تلقائيًّا ويُعدَّل)؛ والمبالغ للعرض فقط.
            Target("realty_leases", "عقود إيجار العقارات", "Lease Contracts", icon="📝",
                   actions=("view", "create", "edit", "save", "delete", "export", "attach")),
            # 11-4: شاشة إدخال عادية (البيانات أعلى، وجدول كلّ التذكيرات للعرض)؛ «تعديل» = أيضًا «✓ تمّ» و«إرجاع».
            Target("realty_reminders", "التذكيرات والإشعارات", "Reminders & Notifications", icon="⏰",
                   actions=("view", "create", "edit", "save", "delete", "export")),
            # 11-7 تقريرا القسم (داخله لا في قسم التقارير — قرار المستخدم)، بقالب التقارير المعتمد («مثل السابق»).
            Target("realty_leases_report", "تقرير الإيجارات", "Leases Report", kind="report", icon="🧾",
                   actions=("view", "preview", "print", "export")),
            Target("realty_alerts_report", "تقرير الإشعارات", "Notifications Report", kind="report", icon="📋",
                   actions=("view", "preview", "print", "export")),
            # 11-5 «جرس الإشعارات» (الجرس في الشريط العلوي، ويُفتح من هنا أيضًا): عرض = الجرس واللوحة ·
            # تعديل = «✓ تمّ» و«إرجاع» · طباعة = معاينة PDF · تصدير = الإرسال بالواتساب والإيميل.
            Target("realty_bell", "جرس الإشعارات", "Notifications Bell", icon="🔔",
                   actions=("view", "edit", "print", "export")),
            Target("realty_settings", "إعدادات العقارات", "Real Estate Settings", icon="⚙",
                   actions=("view", "edit", "save")),
        )),
    )),
    # منقول من Itec (إضافة طلبها المستخدم فوق ما في الأكسس).
    Section("sys", "النظام والصلاحيات", "System & Security", "🔐", bottom=True, groups=(
        Group("المستخدمون والصلاحيات", (
            Target("users", "المستخدمون", "Users", icon="👥",
                   actions=("view", "create", "edit", "save", "export")),
            Target("roles", "مجموعات الصلاحيات", "Permission Groups", icon="🛡",
                   actions=("view", "create", "edit", "save", "delete", "export")),
            Target("user_permissions", "صلاحيات المستخدم", "User Permissions", icon="🔑",
                   actions=("view", "edit", "save", "export")),
        ), icon="👥"),
        Group("السجلّات", (
            Target("login_logs", "سجلّ الدخول", "Login Log", icon="🕘", actions=("view", "export")),
            Target("audit_log", "سجلّ التعديلات", "Audit Log", icon="📜", actions=("view", "export")),
        ), icon="🕘"),
        # منقولة من برنامج HrGAD (طلب المستخدم 2026-12-03): عرض = فتح الشاشة · إضافة = نسخة يدوية ·
        # حفظ = حفظ الإعدادات · حذف = حذف نسخة.
        Group("قاعدة البيانات", (
            Target("backup", "النسخ الاحتياطي", "Backup", icon="🗄", actions=("view", "create", "save", "delete")),
        ), icon="🗄"),
    )),
)


def section(section_id: str) -> Section:
    for s in SECTIONS:
        if s.id == section_id:
            return s
    raise KeyError(section_id)


def find_target(module_code: str, target_code: str) -> Target:
    for t in section(module_code).targets():
        if t.code == target_code:
            return t
    raise KeyError(f"{module_code}.{target_code}")


def permission_code(module_code: str, target_code: str, action: str) -> str:
    return f"{module_code}.{target_code}.{action}"


def build_permission_rows() -> list[dict[str, Any]]:
    """كلّ صفوف الجدول ``sec.permissions`` المتوقَّعة، بترتيب القائمة."""
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    order = 0
    for s in SECTIONS:
        for t in s.targets():
            cat_ar, cat_en = CATEGORY[t.kind]
            for action in t.action_codes():
                code = permission_code(s.id, t.code, action)
                if code in seen:
                    raise ValueError(f"رمز صلاحية مكرَّر في السجلّ: {code}")
                seen.add(code)
                order += 1
                rows.append({
                    "permission_code": code,
                    "permission_type": t.kind,
                    "module_code": s.id,
                    "module_name_ar": s.title,
                    "module_name_en": s.title_en,
                    "category_ar": cat_ar,
                    "category_en": cat_en,
                    "target_code": t.code,
                    "target_name_ar": t.name_ar,
                    "target_name_en": t.name_en,
                    "action_code": action,
                    "action_name_ar": ACTION_NAMES_AR[action],
                    "action_name_en": ACTION_NAMES_EN[action],
                    "sort_order": order,
                })
    return rows
