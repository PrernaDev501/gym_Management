from typing import Dict, Any
from models.base import PersonModel
from validators import validate_inputs, not_empty, is_email, is_phone
from config import TABLES

class TrainerModel(PersonModel):
    def _schema_create(self, data):
        return {
            "full_name": [not_empty],
            "email": [not_empty, is_email],
            "phone": [not_empty, is_phone],
        }

    @validate_inputs(_schema_create)
    def create(self, data: Dict[str, Any]) -> int:
        data = self._normalize_person(data)
        sql = f"""
            INSERT INTO {TABLES['trainers']}(trainer_id, full_name, specialization, phone, email)
            VALUES (%s, %s, %s, %s, %s)
        """
        # Expect trainer_id to be provided to fit composite PK in DB; keep it simple:
        params = (
            data.get("trainer_id"),
            data.get("full_name"),
            data.get("specialization"),
            data.get("phone"),
            data.get("email"),
        )
        self.db.execute(sql, params, commit=True)
        # No auto id; return provided trainer_id
        return int(data.get("trainer_id"))
    @validate_inputs(_schema_create)
    def update(self, trainer_id: int, data: Dict[str, Any]) -> int:
        data = self._normalize_person(data)
        sql = f"""
            UPDATE {TABLES['trainers']}
               SET full_name=%s, specialization=%s, phone=%s, email=%s
             WHERE trainer_id=%s
        """
        params = (
            data.get("full_name"),
            data.get("specialization"),
            data.get("phone"),
            data.get("email"),
            trainer_id,
        )
        return self.db.execute(sql, params, commit=True)

    def delete(self, trainer_id: int) -> int:
        sql = f"DELETE FROM {TABLES['trainers']} WHERE trainer_id=%s"
        return self.db.execute(sql, (trainer_id,), commit=True)

    def list(self) -> list:
        sql = f"""
        SELECT t.trainer_id, t.full_name, t.specialization, t.phone, t.email,
               (SELECT COUNT(*) FROM {TABLES['trainer_assignment']} ta WHERE ta.trainer_id=t.trainer_id) as member_count
          FROM {TABLES['trainers']} t
          ORDER BY t.trainer_id DESC
        """
        return self.db.query_all(sql)

    def capacity_remaining(self, trainer_id: int) -> int:
        sql = f"SELECT COUNT(*) FROM {TABLES['trainer_assignment']} WHERE trainer_id=%s"
        row = self.db.query_one(sql, (trainer_id,))
        count = row[0] if row else 0
        return max(0, 10 - count)

    def assign_member(self, trainer_id: int, member_id: int) -> int:
    # Ensure both exist to avoid FK 1452
        row = self.db.query_one(f"SELECT COUNT(*) FROM {TABLES['members']} WHERE member_id=%s", (member_id,))
        if not row or row[0] == 0:
            raise Exception(f"Member {member_id} does not exist.")
    
        row = self.db.query_one(f"SELECT COUNT(*) FROM {TABLES['trainers']} WHERE trainer_id=%s", (trainer_id,))
        if not row or row[0] == 0:
            raise Exception(f"Trainer {trainer_id} does not exist.")
    
        if self.capacity_remaining(trainer_id) <= 0:
            raise Exception("Trainer capacity full (10).")
    
        sql_check = f"SELECT COUNT(*) FROM {TABLES['trainer_assignment']} WHERE member_id=%s"
        row = self.db.query_one(sql_check, (member_id,))
        if row and row[0] > 0:
            raise Exception("Member already has a trainer.")
    
        sql = f"INSERT INTO {TABLES['trainer_assignment']}(trainer_id, member_id) VALUES (%s, %s)"
        return self.db.execute(sql, (trainer_id, member_id), commit=True)

