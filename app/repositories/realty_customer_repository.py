"""سجل مستقل لعملاء العقارات."""
from app.database.db import Database, Tx


class RealtyCustomerRepository:
    def __init__(self, db: Database):
        self.db = db

    def rows(self, keyword: str) -> list[dict]:
        return self.db.fetch_all(
            "SELECT id, customer_name FROM realty.customers "
            "WHERE strpos(id::text, %s) > 0 OR strpos(upper(customer_name), upper(%s)) > 0 ORDER BY id",
            [keyword, keyword])

    def get(self, code: int, tx: Tx | None = None) -> dict | None:
        return (tx or self.db).fetch_one(
            "SELECT * FROM realty.customers WHERE id = %s" + (" FOR UPDATE" if tx else ""), [code])

    def name_taken(self, name: str, exclude: int | None) -> bool:
        return bool(self.db.fetch_value(
            "SELECT EXISTS (SELECT 1 FROM realty.customers WHERE upper(btrim(customer_name)) = upper(%s) "
            "AND id <> %s)", [name, exclude or 0]))

    def save(self, tx: Tx, name: str, code: int | None) -> dict:
        if code is None:
            return tx.fetch_one("INSERT INTO realty.customers (customer_name) VALUES (%s) RETURNING *", [name])
        return tx.fetch_one("UPDATE realty.customers SET customer_name = %s WHERE id = %s RETURNING *", [name, code])

    def linked_property(self, tx: Tx, code: int) -> str | None:
        return tx.fetch_value("SELECT property_code FROM realty.properties WHERE customer_id = %s "
                              "ORDER BY id LIMIT 1", [code])

    def delete(self, tx: Tx, code: int) -> None:
        tx.execute("DELETE FROM realty.customers WHERE id = %s", [code])
