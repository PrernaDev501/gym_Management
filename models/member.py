from typing import Dict, Any, List, Optional
from models.base import PersonModel
from validators import validate_inputs, not_empty, is_email, is_phone, unique_member_email, unique_member_phone
from config import TABLES

class MemberModel(PersonModel):
    def _schema_create(self, data):
        return {
            "full_name": [not_empty],
            "email": [not_empty, is_email, unique_member_email],
            "phone": [not_empty, is_phone, unique_member_phone],
            "gender": [not_empty],
        }

    def _schema_update(self, data):
        # Allow same email/phone when updating same record: handled externally via _allow_* flags if needed
        return {
            "full_name": [not_empty],
            "email": [not_empty, is_email],
            "phone": [not_empty, is_phone],
            "gender": [not_empty],
        }

    @validate_inputs(_schema_create)
    def create(self, data: Dict[str, Any]) -> int:
        data = self._normalize_person(data)
        sql = f"""
            INSERT INTO {TABLES['members']}
            (full_name, email, phone, gender, membership_type, height_cm, weight_kg)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """
        params = (
            data.get("full_name"),
            data.get("email"),
            data.get("phone"),
            data.get("gender"),
            data.get("membership_type", "BASIC"),
            data.get("height_cm"),
            data.get("weight_kg"),
        )
        new_id = self.db.insert(sql, params)   # <-- get the real id from same cursor
        return new_id

    @validate_inputs(_schema_update)
    def update(self, member_id: int, data: Dict[str, Any]) -> int:
        data = self._normalize_person(data)
        sql = f"""
            UPDATE {TABLES['members']}
               SET full_name=%s, email=%s, phone=%s, gender=%s, membership_type=%s, height_cm=%s, weight_kg=%s
             WHERE member_id=%s
        """
        params = (
            data.get("full_name"),
            data.get("email"),
            data.get("phone"),
            data.get("gender"),
            data.get("membership_type", "BASIC"),
            data.get("height_cm"),
            data.get("weight_kg"),
            member_id,
        )
        return self.db.execute(sql, params, commit=True)

    def delete(self, member_id: int) -> int:
        sql = f"""DELETE FROM {TABLES['members']} WHERE member_id=%s"""
        return self.db.execute(sql, (member_id,), commit=True)

    def list(self) -> list:
        # Join with active plan (view may exist; but we build a join here)
        sql = f"""
        SELECT m.member_id, m.full_name, m.email, m.phone, m.gender, m.membership_type,
               IFNULL(wp.plan_name, m.membership_type) AS plan_name,
               IFNULL(wp.price_rs, 0) AS plan_price
          FROM {TABLES['members']} m
          LEFT JOIN {TABLES['plan_subscription']} wps
                 ON wps.member_id=m.member_id AND wps.status='ACTIVE'
          LEFT JOIN {TABLES['workout_plans']} wp
                 ON wp.plan_id=wps.plan_id
          ORDER BY m.member_id DESC
        """
        return self.db.query_all(sql)

    def member_has_trainer(self, member_id: int) -> bool:
        sql = f"SELECT COUNT(*) FROM {TABLES['trainer_assignment']} WHERE member_id=%s"
        row = self.db.query_one(sql, (member_id,))
        return (row[0] if row else 0) > 0

    def details(self, member_id: int) -> Dict[str, Any]:
        """Return trainer, active plan, latest payment status, and recent transactions."""
        # member core
        m = self.db.query_one(
            f"""
            SELECT member_id, full_name, email, phone, gender, membership_type, height_cm, weight_kg, join_date
              FROM {TABLES['members']}
             WHERE member_id=%s
            """,
            (member_id,)
        )

        # trainer (0..1 in your UI logic)
        trainer = self.db.query_one(
            f"""
            SELECT t.trainer_id, t.full_name, t.specialization, t.phone, t.email
              FROM {TABLES['trainer_assignment']} ta
              JOIN {TABLES['trainers']} t ON t.trainer_id=ta.trainer_id
             WHERE ta.member_id=%s
            """,
            (member_id,)
        )

        # active plan + price via view v_member_active_plan
        vap = self.db.query_one(
            "SELECT plan_id, plan_name, price_rs, assigned_at FROM v_member_active_plan WHERE member_id=%s",
            (member_id,)
        )

        # latest payment snapshot (amount, type, last/next, pending) via view
        vpay = self.db.query_one(
            "SELECT plan_name, monthly_fee_rs, last_payment_date, next_payment_date, pending_dues_rs, payment_type, amount_rs FROM v_member_payment_status WHERE member_id=%s",
            (member_id,)
        )

        # recent transactions (latest 10)
        tx_rows = self.db.query_all(
            f"""
            SELECT transaction_id, amount_rs, payment_type, last_payment_date, next_payment_date, pending_dues_rs
              FROM {TABLES['transactions']}
             WHERE member_id=%s
             ORDER BY last_payment_date DESC, transaction_id DESC
             LIMIT 10
            """,
            (member_id,)
        )

        return {
            "member": m,
            "trainer": trainer,
            "active_plan": vap,
            "payment_status": vpay,
            "transactions": tx_rows,
        }