from typing import Dict, Any, List, Optional
from models.base import CRUDModel
from config import TABLES

class WorkoutPlanModel(CRUDModel):
    def create(self, data: Dict[str, Any]) -> int:
        sql = f"INSERT INTO {TABLES['workout_plans']}(plan_name, price_rs, description) VALUES (%s, %s, %s)"
        params = (data.get('plan_name'), data.get('price_rs'), data.get('description'))
        return self.db.execute(sql, params, commit=True)

    def update(self, plan_id: int, data: Dict[str, Any]) -> int:
        sql = f"UPDATE {TABLES['workout_plans']} SET plan_name=%s, price_rs=%s, description=%s WHERE plan_id=%s"
        params = (data.get('plan_name'), data.get('price_rs'), data.get('description'), plan_id)
        return self.db.execute(sql, params, commit=True)

    def delete(self, plan_id: int) -> int:
        sql = f"DELETE FROM {TABLES['workout_plans']} WHERE plan_id=%s"
        return self.db.execute(sql, (plan_id,), commit=True)

    def list(self) -> list:
        sql = f"SELECT plan_id, plan_name, price_rs, description FROM {TABLES['workout_plans']} ORDER BY plan_id"
        return self.db.query_all(sql)

class PlanSubscriptionModel(CRUDModel):
    def create(self, data: Dict[str, Any]) -> int:
        # Use stored proc sp_assign_plan if present
        try:
            # sp_assign_plan(IN p_member_id INT, IN p_plan_name ENUM('BASIC','GOLD','PLATINUM'))
            self.db.callproc('sp_assign_plan', (data.get('member_id'), data.get('plan_name')))
            return 1
        except Exception:
            # Fallback to direct insert: inactivate previous, then insert new ACTIVE
            self.db.execute(
                f"UPDATE {TABLES['plan_subscription']} SET status='INACTIVE', end_date=CURRENT_DATE WHERE member_id=%s AND status='ACTIVE'" ,
                (data.get('member_id'),),
                commit=True
            )
            # find plan_id
            row = self.db.query_one(f"SELECT plan_id FROM {TABLES['workout_plans']} WHERE plan_name=%s", (data.get('plan_name'),))
            plan_id = row[0] if row else None
            self.db.execute(
                f"INSERT INTO {TABLES['plan_subscription']}(member_id, plan_id, status) VALUES (%s, %s, 'ACTIVE')",
                (data.get('member_id'), plan_id),
                commit=True
            )
            return 1

    def update(self, member_id: int, data: Dict[str, Any]) -> int:
        # change active plan
        return self.create({"member_id": member_id, "plan_name": data.get("plan_name")})

    def delete(self, member_id: int) -> int:
        # Not typical: set INACTIVE
        sql = f"UPDATE {TABLES['plan_subscription']} SET status='INACTIVE', end_date=CURRENT_DATE WHERE member_id=%s AND status='ACTIVE'"
        return self.db.execute(sql, (member_id,), commit=True)

    def list(self) -> list:
        sql = f"""
        SELECT wps.member_id, m.full_name, wp.plan_name, wp.price_rs, wps.assigned_at, wps.status
          FROM {TABLES['plan_subscription']} wps
          JOIN {TABLES['members']} m ON m.member_id=wps.member_id
          JOIN {TABLES['workout_plans']} wp ON wp.plan_id=wps.plan_id
          ORDER BY wps.assigned_at DESC
        """
        return self.db.query_all(sql)
