from typing import Dict, Any
from models.base import CRUDModel
from validators import (
    validate_inputs, not_empty, valid_amount,
    member_exists, plan_exists_by_id, valid_enum, valid_date, meets_minimum_payment, not_over_fee
)
from config import TABLES
from db import DatabaseError

class TransactionModel(CRUDModel):
    def _schema_create(self, data):
        return {
            "member_id": [not_empty, member_exists],
            "plan_id":   [plan_exists_by_id],  # optional
            "amount_rs": [not_empty, valid_amount, meets_minimum_payment, not_over_fee],
            "payment_type": [not_empty, valid_enum(("CASH","CARD","ONLINE","UPI"))],
            "last_payment_date": [valid_date("%Y-%m-%d")],  # optional; DB default exists
        }

    @validate_inputs(_schema_create)
    def create(self, data: Dict[str, Any]) -> int:

        pay_date = data.get("last_payment_date")
        try:
            # Try stored proc if you installed it
            self.db.callproc(
                "sp_record_payment",
                (
                    int(data["member_id"]),
                    float(data["amount_rs"]),
                    data.get("payment_type", "CASH"),
                    pay_date,  # DATE string 'YYYY-MM-DD' or None
                ),
            )
            return 1
        except DatabaseError:
            # Fallback to trigger-driven insert (keeps current behavior)
            sql = f"""
                INSERT INTO {TABLES['transactions']}
                (member_id, plan_id, amount_rs, payment_type, last_payment_date)
                VALUES (%s, %s, %s, %s, %s)
            """
            params = (
                data.get("member_id"),
                data.get("plan_id"),
                float(data.get("amount_rs")),
                data.get("payment_type", "CASH"),
                pay_date,
            )
            return self.db.execute(sql, params, commit=True)

    # -------- UPDATE / DELETE --------

    def _schema_update(self, data):
        # Same validators as create, but plan_id stays optional
        return {
            "amount_rs": [not_empty, valid_amount],  # we DON’T enforce 1/30 here (could be corrective edits)
            "payment_type": [not_empty, valid_enum(("CASH","CARD","ONLINE","UPI"))],
            "last_payment_date": [valid_date("%Y-%m-%d")],
            "plan_id": [plan_exists_by_id],  # optional override
        }

    @validate_inputs(_schema_update)
    def update(self, tx_id: int, data: Dict[str, Any]) -> int:
        """
        Safely update amount/payment_type/date and keep derived fields consistent:
        - next_payment_date = fn_next_payment_date(last_payment_date)
        - pending_dues_rs = GREATEST(monthly_fee - amount, 0)
          where monthly_fee comes from plan_id (explicit -> existing -> active plan)
        """
        # We allow optional plan_id override; compute pending/next in SQL using your DB functions.
        # NOTE: We do not allow changing member_id here.
        sql = f"""
        UPDATE {TABLES['transactions']} t
        LEFT JOIN (SELECT %s AS explicit_plan_id) p ON 1=1
        LEFT JOIN {TABLES['workout_plans']} wp 
               ON wp.plan_id = COALESCE(p.explicit_plan_id, t.plan_id, fn_active_plan_id(t.member_id))
        SET
          t.amount_rs        = %s,
          t.payment_type     = %s,
          t.last_payment_date= %s,
          t.plan_id          = COALESCE(p.explicit_plan_id, t.plan_id, fn_active_plan_id(t.member_id)),
          t.next_payment_date= fn_next_payment_date(%s),
          t.pending_dues_rs  = CASE 
                                  WHEN %s < wp.price_rs THEN wp.price_rs - %s
                                  ELSE 0.00
                                END
        WHERE t.transaction_id = %s
        """
        params = (
            data.get("plan_id"),                # %s explicit_plan_id (can be None)
            float(data.get("amount_rs")),       # %s amount for SET and CASE
            data.get("payment_type"),           # %s payment_type
            data.get("last_payment_date"),      # %s last_payment_date
            data.get("last_payment_date"),      # %s for fn_next_payment_date(...)
            float(data.get("amount_rs")),       # %s for CASE compare
            float(data.get("amount_rs")),       # %s for CASE subtract
            tx_id,                              # %s WHERE id
        )
        return self.db.execute(sql, params, commit=True)

    def delete(self, tx_id: int) -> int:
        sql = f"DELETE FROM {TABLES['transactions']} WHERE transaction_id=%s"
        return self.db.execute(sql, (tx_id,), commit=True)

    def list(self) -> list:
        sql = f"""
        SELECT t.transaction_id, m.full_name, COALESCE(wp.plan_name, 'UNKNOWN') AS plan_name,
               t.amount_rs, t.payment_type, t.last_payment_date, t.next_payment_date, t.pending_dues_rs
          FROM {TABLES['transactions']} t
          JOIN {TABLES['members']} m ON m.member_id=t.member_id
          LEFT JOIN {TABLES['workout_plans']} wp ON wp.plan_id=t.plan_id
          ORDER BY t.transaction_id DESC
        """
        return self.db.query_all(sql)
