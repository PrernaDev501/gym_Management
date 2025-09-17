from typing import Dict, Any, List
from models.base import CRUDModel
from config import TABLES

class AttendanceModel(CRUDModel):
    def create(self, data: Dict[str, Any]) -> int:
        # clock-in (use check_out IS NULL to detect open session)
        member_id = data.get("member_id")
        row = self.db.query_one(
            f"SELECT COUNT(*) FROM {TABLES['attendance']} WHERE member_id=%s AND check_out IS NULL",
            (member_id,)
        )
        if row and row[0] > 0:
            raise Exception("Member already checked-in (open session exists).")
        sql = f"INSERT INTO {TABLES['attendance']}(member_id, check_in) VALUES (%s, NOW())"
        return self.db.execute(sql, (member_id,), commit=True)

    def update(self, member_id: int, data: Dict[str, Any]) -> int:
        # clock-out the most recent open record
        row = self.db.query_one(
            f"SELECT attendance_id FROM {TABLES['attendance']} WHERE member_id=%s AND check_out IS NULL ORDER BY check_in DESC LIMIT 1",
            (member_id,)
        )
        if not row:
            raise Exception("No open attendance record for this member.")
        att_id = row[0]
        # triggers in your DB compute total_minutes and prevent double checkout
        sql = f"UPDATE {TABLES['attendance']} SET check_out=NOW() WHERE attendance_id=%s"
        return self.db.execute(sql, (att_id,), commit=True)

    def delete(self, attendance_id: int) -> int:
        sql = f"DELETE FROM {TABLES['attendance']} WHERE attendance_id=%s"
        return self.db.execute(sql, (attendance_id,), commit=True)

    def list(self) -> list:
        # derive a status label for the UI from check_out NULL/NOT NULL
        sql = f"""
        SELECT a.attendance_id, m.full_name, a.check_in, a.check_out,
               CASE WHEN a.check_out IS NULL THEN 'OPEN' ELSE 'CLOSED' END AS status
          FROM {TABLES['attendance']} a
          JOIN {TABLES['members']} m ON m.member_id=a.member_id
          ORDER BY a.attendance_id DESC
        """
        return self.db.query_all(sql)
