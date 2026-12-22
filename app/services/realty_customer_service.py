"""عملاء العقارات — رقم تلقائي واسم فقط."""
from psycopg.errors import UniqueViolation

from app.database.db import Database, Tx, get_db
from app.repositories.realty_customer_repository import RealtyCustomerRepository
from app.services.audit_service import AuditService
from app.services.concurrency import ConcurrencyGuard
from app.services.errors import BusinessError
from app.services.permission_service import PermissionService

ENTITY = "realty.customers"
PERM = "realty.realty_customers"
DUPLICATE = "اسم العميل موجود من قبل في عملاء العقارات."


class RealtyCustomerService:
    def __init__(self, db: Database | None = None):
        self.db = db or get_db()
        self.repository = RealtyCustomerRepository(self.db)
        self.audit = AuditService(self.db)
        self.guard = ConcurrencyGuard(self.db)

    def rows(self, keyword: str = "") -> list[dict]:
        PermissionService.require(f"{PERM}.view")
        return self.repository.rows(keyword.strip())

    def get(self, code: int) -> dict | None:
        PermissionService.require(f"{PERM}.view")
        return self.repository.get(code)

    def name_taken(self, name: str, exclude: int | None = None) -> bool:
        PermissionService.require(f"{PERM}.view")
        return self.repository.name_taken(name.strip(), exclude)

    def _locked(self, tx: Tx, code: int, version: int | None) -> dict:
        row = self.repository.get(code, tx)
        self.guard.check(tx, row, version, entity=ENTITY, entity_id=code)
        if row is None:
            raise BusinessError("عميل العقارات غير موجود.")
        return row

    def save(self, name: str, code: int | None = None, version: int | None = None) -> int:
        PermissionService.require(f"{PERM}.create" if code is None else f"{PERM}.edit")
        PermissionService.require(f"{PERM}.save")
        name = name.strip()
        if not name:
            raise BusinessError("أدخل اسم العميل.")
        if len(name) > 150:
            raise BusinessError("اسم العميل لا يزيد على 150 حرفًا.")
        try:
            with self.db.atomic() as tx:
                before = self._locked(tx, code, version) if code is not None else None
                row = self.repository.save(tx, name, code)
                self.audit.record(tx, action="create" if code is None else "update", entity=ENTITY,
                                  entity_id=row["id"], entity_label="عميل عقارات", record_label=name,
                                  before=before, after=row)
                return row["id"]
        except UniqueViolation as exc:
            if exc.diag.constraint_name != "realty_customers_name_uq":
                raise
            raise BusinessError(DUPLICATE) from None

    def delete(self, code: int, version: int | None = None) -> None:
        PermissionService.require(f"{PERM}.delete")
        with self.db.atomic() as tx:
            before = self._locked(tx, code, version)
            linked = self.repository.linked_property(tx, code)
            if linked:
                raise BusinessError(f"لا يمكن حذف العميل لارتباطه بالعقار {linked}. غيّر العميل أو أزل الربط أولًا.")
            self.repository.delete(tx, code)
            self.audit.record(tx, action="delete", entity=ENTITY, entity_id=code, entity_label="عميل عقارات",
                              record_label=before["customer_name"], before=before)
