import re
from typing import Callable, Dict, List, Any, Tuple, Optional
from db import ValidationError
from config import TABLES
from datetime import datetime

def member_exists(value, field, data, ctx) -> Optional[str]:
    if value is None:
        return "member_id is required"
    row = ctx.db.query_one(f"SELECT 1 FROM {TABLES['members']} WHERE member_id=%s", (value,))
    if not row:
        return f"Member {value} does not exist"
    return None

def plan_exists_by_id(value, field, data, ctx) -> Optional[str]:
    # plan_id is optional. If provided, it must exist.
    if value in (None, ""):
        return None
    row = ctx.db.query_one(f"SELECT 1 FROM {TABLES['workout_plans']} WHERE plan_id=%s", (value,))
    if not row:
        return f"Plan with id {value} does not exist"
    return None

def valid_enum(choices: Tuple[str, ...]):
    s = set(choices)
    def _validator(value, field, data, ctx) -> Optional[str]:
        if value is None:
            return f"{field} cannot be empty"
        if value not in s:
            return f"{field} must be one of {sorted(s)}"
        return None
    return _validator

def valid_date(fmt: str):
    def _validator(value, field, data, ctx) -> Optional[str]:
        if value in (None, "",):
            # allow null/empty (DB has default CURRENT_DATE), unless you want to force it
            return None
        try:
            if isinstance(value, (datetime,)):
                return None
            datetime.strptime(str(value), fmt)
            return None
        except Exception:
            return f"{field} must be a date in format {fmt}"
    return _validator

def meets_minimum_payment(value, field, data, ctx) -> Optional[str]:
    """
    Enforce >= 1/30th of the plan price.
    If a plan_id is provided in payload, use it; otherwise use ACTIVE plan via v_member_active_plan.
    """
    try:
        amount = float(value)
    except Exception:
        return "Invalid amount"

    if amount < 0:
        return "Amount cannot be negative"

    # Resolve plan_id and monthly fee
    plan_id = data.get("plan_id")
    fee = None
    if plan_id:
        row = ctx.db.query_one("SELECT price_rs FROM workout_plans WHERE plan_id=%s", (plan_id,))
        fee = float(row[0]) if row and row[0] is not None else None
    else:
        # fallback: active plan via view
        row = ctx.db.query_one("SELECT price_rs FROM v_member_active_plan WHERE member_id=%s", (data.get("member_id"),))
        fee = float(row[0]) if row and row[0] is not None else None

    if fee is None:
        # if no active plan and no plan_id supplied
        return "Active plan not found and plan_id not provided"

    min_required = fee / 30.0
    if amount + 1e-9 < min_required:   # tiny epsilon
        return f"Minimum payment is 1/30 of plan price (₹{min_required:.2f})"
    return None

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_RE = re.compile(r"^\+?[0-9]{10,15}$")

def validate_inputs(schema_getter: Callable):
    """
    Decorator that validates payloads for both:
      - create(self, data)
      - update(self, <id>, data)
    It looks for the first dict positional arg (or 'data' kwarg).
    """
    def _decorate(func):
        def _wrapper(self, *args, **kwargs):
            # locate the data dict
            data = None
            data_idx = None
            for i, a in enumerate(args):
                if isinstance(a, dict):
                    data = a
                    data_idx = i
                    break
            if data is None and isinstance(kwargs.get("data"), dict):
                data = kwargs["data"]

            if not isinstance(data, dict):
                raise TypeError("validate_inputs: couldn't find 'data' dict in args/kwargs")

            # If this is a MemberModel.update(self, member_id, data), inject exclude id
            # Find the first int positional arg BEFORE the data dict and treat it as the entity id
            if self.__class__.__name__ == "MemberModel":
                # try to detect member_id from args
                for i, a in enumerate(args):
                    if isinstance(a, int):
                        data.setdefault("_exclude_member_id", a)
                        break

            # run schema and validations
            errors: List[str] = []
            schema = schema_getter(self, data) if callable(schema_getter) else {}
            for field, validators in (schema or {}).items():
                value = data.get(field)
                for vf in validators:
                    err = vf(value, field, data, self)
                    if err:
                        errors.append(err)
            if errors:
                raise ValidationError(errors)

            return func(self, *args, **kwargs)
        return _wrapper
    return _decorate


# ---------- Generic validators ----------

def not_empty(value, field, data, ctx) -> Optional[str]:
    if value is None or (isinstance(value, str) and value.strip() == ""):
        return f"{field} cannot be empty"
    return None

def is_email(value, field, data, ctx) -> Optional[str]:
    if value and not EMAIL_RE.match(value):
        return "Invalid email format"
    return None

def is_phone(value, field, data, ctx) -> Optional[str]:
    if value and not PHONE_RE.match(str(value)):
        return "Invalid phone number (10-15 digits, optional +)"
    return None

def is_decimal(value, field, data, ctx) -> Optional[str]:
    try:
        float(value)
        return None
    except Exception:
        return f"{field} must be a number"

def unique_member_email(value, field, data, ctx) -> Optional[str]:
    if value is None:
        return "email cannot be empty"
    sql = f"SELECT COUNT(*) FROM {TABLES['members']} WHERE email=%s"
    row = ctx.db.query_one(sql, (value,))
    if row and row[0] > 0 and not data.get("_allow_existing_email"):
        return "Email already exists"
    return None

def unique_member_phone(value, field, data, ctx) -> Optional[str]:
    if value is None:
        return "phone cannot be empty"
    sql = f"SELECT COUNT(*) FROM {TABLES['members']} WHERE phone=%s"
    row = ctx.db.query_one(sql, (value,))
    if row and row[0] > 0 and not data.get("_allow_existing_phone"):
        return "Phone already exists"
    return None

def trainer_capacity(value, field, data, ctx) -> Optional[str]:
    # Ensure trainer has < 10 members currently assigned.
    if value is None:
        return "trainer_id is required"
    sql = f"SELECT COUNT(*) FROM {TABLES['trainer_assignment']} WHERE trainer_id=%s"
    row = ctx.db.query_one(sql, (value,))
    count = row[0] if row else 0
    if count >= 10:
        return "Trainer has reached maximum capacity (10 members)"
    return None

def one_trainer_per_member(value, field, data, ctx) -> Optional[str]:
    #\"\"\"Ensure a member is not already assigned a trainer.\"\"\"
    member_id = data.get("member_id")
    if member_id is None:
        return "member_id is required"
    sql = f"SELECT COUNT(*) FROM {TABLES['trainer_assignment']} WHERE member_id=%s"
    row = ctx.db.query_one(sql, (member_id,))
    if row and row[0] > 0:
        return "Member already has a trainer assigned"
    return None

def valid_amount(value, field, data, ctx) -> Optional[str]:
    try:
        v = float(value)
        if v < 0:
            return "Amount cannot be negative"
        return None
    except Exception:
        return "Invalid amount"


def not_over_fee(value, field, data, ctx):
    # Allow empty handling to fail earlier in not_empty/valid_amount
    try:
        amt = float(value)
    except Exception:
        return "Invalid amount"

    # Resolve plan price
    fee = None
    if data.get("plan_id"):
        row = ctx.db.query_one(f"SELECT price_rs FROM {TABLES['workout_plans']} WHERE plan_id=%s",
                               (data["plan_id"],))
        fee = float(row[0]) if row else None
    else:
        row = ctx.db.query_one("SELECT price_rs FROM v_member_active_plan WHERE member_id=%s",
                               (data.get("member_id"),))
        fee = float(row[0]) if row else None

    if fee is None:
        return "Active plan not found and plan_id not provided"

    if amt > fee + 1e-9:
        return f"Amount (₹{amt:.2f}) exceeds plan price (₹{fee:.2f})"
    return None
