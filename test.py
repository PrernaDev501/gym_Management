#!/usr/bin/env python3
# gym_cli.py — Simple terminal-based Gym Management System (all-in-one)
# Storage: SQLite (gym.db in current folder). No external dependencies.
#
# Features
# - Members: add, update, delete, list, details
# - Trainers: add, update, delete, list, assign to member (1 trainer per member; capacity=10 members)
# - Plans: add, update, delete, list, subscribe member (auto-inactivates previous plan)
# - Transactions: record payment (computes next due date and pending dues)
# - Attendance: clock-in / clock-out (prevents double open sessions)
# - Maintenance: close stale open attendance (optional helper)
#
# Run: python gym_cli.py
# Notes:
# - This is intentionally minimal and self-contained. It does not use stored procedures or views.
# - Email/phone validation is very light. Adjust as needed.
#
# Author: ChatGPT
# Date: 2025-09-13

import sqlite3
from dataclasses import dataclass
from datetime import datetime, date, timedelta
import os
import re
import sys
from typing import Optional, List, Tuple

DB_FILE = "gym.db"

EMAIL_RE = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")
PHONE_RE = re.compile(r"^\+?[0-9]{10,15}$")

# ------------------------------ DB Helpers ------------------------------

def get_conn():
    return sqlite3.connect(DB_FILE)

def init_db():
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("PRAGMA foreign_keys = ON;")

        cur.execute("""
        CREATE TABLE IF NOT EXISTS members (
            member_id       INTEGER PRIMARY KEY AUTOINCREMENT,
            full_name       TEXT NOT NULL,
            email           TEXT NOT NULL UNIQUE,
            phone           TEXT NOT NULL UNIQUE,
            gender          TEXT NOT NULL,
            membership_type TEXT DEFAULT 'BASIC',
            height_cm       REAL,
            weight_kg       REAL,
            join_date       DATE DEFAULT (DATE('now'))
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS trainers (
            trainer_id     INTEGER PRIMARY KEY,
            full_name      TEXT NOT NULL,
            specialization TEXT,
            phone          TEXT NOT NULL,
            email          TEXT NOT NULL
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS trainer_assignment (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            trainer_id INTEGER NOT NULL,
            member_id  INTEGER NOT NULL UNIQUE,
            FOREIGN KEY(trainer_id) REFERENCES trainers(trainer_id) ON DELETE CASCADE,
            FOREIGN KEY(member_id)  REFERENCES members(member_id)  ON DELETE CASCADE
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS workout_plans (
            plan_id     INTEGER PRIMARY KEY AUTOINCREMENT,
            plan_name   TEXT NOT NULL UNIQUE,
            price_rs    REAL NOT NULL,
            description TEXT
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS plan_subscription (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id   INTEGER NOT NULL,
            plan_id     INTEGER NOT NULL,
            status      TEXT NOT NULL DEFAULT 'ACTIVE', -- ACTIVE/INACTIVE
            assigned_at DATE NOT NULL DEFAULT (DATE('now')),
            end_date    DATE,
            FOREIGN KEY(member_id) REFERENCES members(member_id) ON DELETE CASCADE,
            FOREIGN KEY(plan_id)   REFERENCES workout_plans(plan_id) ON DELETE CASCADE
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS transactions (
            transaction_id   INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id        INTEGER NOT NULL,
            plan_id          INTEGER,
            amount_rs        REAL NOT NULL,
            payment_type     TEXT NOT NULL, -- CASH/CARD/UPI/OTHER
            last_payment_date DATE,
            next_payment_date DATE,
            pending_dues_rs   REAL DEFAULT 0,
            FOREIGN KEY(member_id) REFERENCES members(member_id) ON DELETE CASCADE,
            FOREIGN KEY(plan_id)   REFERENCES workout_plans(plan_id) ON DELETE SET NULL
        );
        """)

        cur.execute("""
        CREATE TABLE IF NOT EXISTS attendance (
            attendance_id INTEGER PRIMARY KEY AUTOINCREMENT,
            member_id     INTEGER NOT NULL,
            check_in      DATETIME NOT NULL,
            check_out     DATETIME,
            total_minutes INTEGER,
            FOREIGN KEY(member_id) REFERENCES members(member_id) ON DELETE CASCADE
        );
        """)

        conn.commit()

# ------------------------------ Validators ------------------------------

def require(v: str, label: str) -> str:
    if not v or (isinstance(v, str) and v.strip() == ""):
        raise ValueError(f"{label} cannot be empty.")
    return v.strip() if isinstance(v, str) else v

def is_email(v: str) -> str:
    if v and EMAIL_RE.match(v):
        return v
    raise ValueError("Invalid email format.")

def is_phone(v: str) -> str:
    if v and PHONE_RE.match(v):
        return v
    raise ValueError("Invalid phone number (10-15 digits, optional +).")

def is_float(v: str, label: str) -> float:
    try:
        x = float(v)
        return x
    except Exception:
        raise ValueError(f"{label} must be a number.")

def parse_date_yyyy_mm_dd(s: Optional[str]) -> Optional[str]:
    if not s:
        return None
    try:
        dt = datetime.strptime(s, "%Y-%m-%d").date()
        return dt.isoformat()
    except Exception:
        raise ValueError("Date must be YYYY-MM-DD.")

# ------------------------------ CRUD: Members ------------------------------

def member_add():
    print("\nAdd Member")
    full_name = require(input("Full name: "), "Full name")
    email = is_email(require(input("Email: "), "Email"))
    phone = is_phone(require(input("Phone: "), "Phone"))
    gender = require(input("Gender (M/F/O): "), "Gender").upper()
    height = input("Height (cm, optional): ").strip() or None
    weight = input("Weight (kg, optional): ").strip() or None

    with get_conn() as conn:
        cur = conn.cursor()
        try:
            cur.execute("""
            INSERT INTO members(full_name, email, phone, gender, membership_type, height_cm, weight_kg)
            VALUES (?, ?, ?, ?, 'BASIC', ?, ?)
            """, (full_name, email, phone, gender, float(height) if height else None, float(weight) if weight else None))
            conn.commit()
            print(f"OK: Member created with ID {cur.lastrowid}")
        except sqlite3.IntegrityError as e:
            print(f"Error: {e}")

def member_list():
    with get_conn() as conn:
        rows = conn.execute("""
        SELECT m.member_id, m.full_name, m.email, m.phone, m.gender,
               COALESCE(wp.plan_name, m.membership_type) AS plan, COALESCE(wp.price_rs, 0) AS price
        FROM members m
        LEFT JOIN plan_subscription ps ON ps.member_id=m.member_id AND ps.status='ACTIVE'
        LEFT JOIN workout_plans wp ON wp.plan_id=ps.plan_id
        ORDER BY m.member_id DESC;
        """).fetchall()
    print("\nMembers:")
    for r in rows:
        print(f"{r[0]:3} | {r[1]:20.20} | {r[2]:25.25} | {r[3]:12.12} | {r[4]:1} | {r[5]:9} | ₹{r[6]}")

def member_update():
    print("\nUpdate Member")
    mid = int(require(input("Member ID: "), "Member ID"))
    full_name = require(input("Full name: "), "Full name")
    email = is_email(require(input("Email: "), "Email"))
    phone = is_phone(require(input("Phone: "), "Phone"))
    gender = require(input("Gender (M/F/O): "), "Gender").upper()
    height = input("Height (cm, optional): ").strip() or None
    weight = input("Weight (kg, optional): ").strip() or None

    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
        UPDATE members SET full_name=?, email=?, phone=?, gender=?, height_cm=?, weight_kg=?
        WHERE member_id=?
        """, (full_name, email, phone, gender, float(height) if height else None, float(weight) if weight else None, mid))
        conn.commit()
        print(f"OK: {cur.rowcount} row(s) updated.")

def member_delete():
    print("\nDelete Member")
    mid = int(require(input("Member ID: "), "Member ID"))
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM members WHERE member_id=?", (mid,))
        conn.commit()
        print(f"OK: {cur.rowcount} member(s) deleted.")

def member_details():
    print("\nMember Details")
    mid = int(require(input("Member ID: "), "Member ID"))
    with get_conn() as conn:
        c = conn.cursor()
        m = c.execute("""
            SELECT member_id, full_name, email, phone, gender, membership_type, height_cm, weight_kg, join_date
            FROM members WHERE member_id=?
        """, (mid,)).fetchone()
        if not m:
            print("Not found."); return

        t = c.execute("""
            SELECT t.trainer_id, t.full_name, t.specialization, t.phone, t.email
            FROM trainer_assignment ta
            JOIN trainers t ON t.trainer_id=ta.trainer_id
            WHERE ta.member_id=?
        """, (mid,)).fetchone()

        vap = c.execute("""
            SELECT wp.plan_id, wp.plan_name, wp.price_rs, ps.assigned_at
            FROM plan_subscription ps
            JOIN workout_plans wp ON wp.plan_id=ps.plan_id
            WHERE ps.member_id=? AND ps.status='ACTIVE'
        """, (mid,)).fetchone()

        vpay = c.execute("""
            SELECT wp.plan_name, wp.price_rs AS monthly_fee_rs,
                   t.last_payment_date, t.next_payment_date, t.pending_dues_rs,
                   t.payment_type, t.amount_rs
            FROM transactions t
            LEFT JOIN workout_plans wp ON wp.plan_id=t.plan_id
            WHERE t.member_id=?
            ORDER BY t.last_payment_date DESC, t.transaction_id DESC
            LIMIT 1
        """, (mid,)).fetchone()

        txs = c.execute("""
            SELECT transaction_id, amount_rs, payment_type, last_payment_date, next_payment_date, pending_dues_rs
            FROM transactions
            WHERE member_id=?
            ORDER BY last_payment_date DESC, transaction_id DESC
            LIMIT 10
        """, (mid,)).fetchall()

    print("\nMember")
    print(f"ID: {m[0]} | {m[1]} | {m[2]} | {m[3]} | {m[4]} | Type={m[5]} | H={m[6]} cm | W={m[7]} kg | Joined={m[8]}")
    print("\nTrainer")
    if t:
        print(f"{t[0]} — {t[1]} ({t[2] or 'N/A'}) | {t[3]} | {t[4]}")
    else:
        print("No trainer assigned")

    print("\nPlan & Payments")
    if vap:
        print(f"Active Plan: {vap[1]} | Fee: ₹{vap[2]} | Since: {vap[3]}")
    else:
        print("No active plan")
    if vpay:
        print(f"Last Payment: ₹{vpay[6]} by {vpay[5]} on {vpay[2]} | Next Due: {vpay[3]} | Pending: ₹{vpay[4]}")
    else:
        print("No payment history")

    print("\nRecent Transactions")
    if not txs:
        print("(none)")
    else:
        for r in txs:
            print(f"{r[0]} | ₹{r[1]} | {r[2]} | last={r[3]} | next={r[4]} | pending=₹{r[5]}")

# ------------------------------ CRUD: Trainers ------------------------------

def trainer_add():
    print("\nAdd Trainer")
    trainer_id = int(require(input("Trainer ID (int): "), "Trainer ID"))
    full_name = require(input("Full name: "), "Full name")
    specialization = input("Specialization (optional): ").strip() or None
    phone = is_phone(require(input("Phone: "), "Phone"))
    email = is_email(require(input("Email: "), "Email"))

    with get_conn() as conn:
        cur = conn.cursor()
        try:
            cur.execute("""
            INSERT INTO trainers(trainer_id, full_name, specialization, phone, email)
            VALUES (?, ?, ?, ?, ?)
            """, (trainer_id, full_name, specialization, phone, email))
            conn.commit()
            print("OK: Trainer added.")
        except sqlite3.IntegrityError as e:
            print(f"Error: {e}")

def trainer_update():
    print("\nUpdate Trainer")
    trainer_id = int(require(input("Trainer ID: "), "Trainer ID"))
    full_name = require(input("Full name: "), "Full name")
    specialization = input("Specialization (optional): ").strip() or None
    phone = is_phone(require(input("Phone: "), "Phone"))
    email = is_email(require(input("Email: "), "Email"))

    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("""
        UPDATE trainers SET full_name=?, specialization=?, phone=?, email=?
        WHERE trainer_id=?
        """, (full_name, specialization, phone, email, trainer_id))
        conn.commit()
        print(f"OK: {cur.rowcount} row(s) updated.")

def trainer_delete():
    print("\nDelete Trainer")
    trainer_id = int(require(input("Trainer ID: "), "Trainer ID"))
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM trainers WHERE trainer_id=?", (trainer_id,))
        conn.commit()
        print(f"OK: {cur.rowcount} trainer(s) deleted.")

def trainer_list():
    with get_conn() as conn:
        rows = conn.execute("""
        SELECT t.trainer_id, t.full_name, t.specialization, t.phone, t.email,
               (SELECT COUNT(*) FROM trainer_assignment ta WHERE ta.trainer_id=t.trainer_id) as member_count
        FROM trainers t
        ORDER BY t.trainer_id DESC;
        """).fetchall()
    print("\nTrainers:")
    for r in rows:
        print(f"{r[0]:3} | {r[1]:20.20} | {r[2] or 'N/A':12.12} | {r[3]:12.12} | {r[4]:22.22} | members={r[5]}")

def trainer_capacity_remaining(trainer_id: int) -> int:
    with get_conn() as conn:
        row = conn.execute("SELECT COUNT(*) FROM trainer_assignment WHERE trainer_id=?", (trainer_id,)).fetchone()
    count = row[0] if row else 0
    return max(0, 10 - count)

def trainer_assign_member():
    print("\nAssign Trainer to Member")
    trainer_id = int(require(input("Trainer ID: "), "Trainer ID"))
    member_id = int(require(input("Member ID: "), "Member ID"))
    with get_conn() as conn:
        c = conn.cursor()
        # existence
        if not c.execute("SELECT 1 FROM trainers WHERE trainer_id=?", (trainer_id,)).fetchone():
            print("Trainer does not exist."); return
        if not c.execute("SELECT 1 FROM members WHERE member_id=?", (member_id,)).fetchone():
            print("Member does not exist."); return
        # capacity
        if trainer_capacity_remaining(trainer_id) <= 0:
            print("Trainer capacity full (10)."); return
        # one trainer per member
        if c.execute("SELECT 1 FROM trainer_assignment WHERE member_id=?", (member_id,)).fetchone():
            print("Member already has a trainer."); return
        # assign
        c.execute("INSERT INTO trainer_assignment(trainer_id, member_id) VALUES(?,?)", (trainer_id, member_id))
        conn.commit()
        print("OK: Trainer assigned.")

# ------------------------------ CRUD: Plans ------------------------------

def plan_add():
    print("\nAdd Plan")
    plan_name = require(input("Plan Name (e.g., BASIC/GOLD/PLATINUM): "), "Plan Name").upper()
    price_rs = is_float(require(input("Price (Rs): "), "Price"), "Price")
    description = input("Description (optional): ").strip() or None
    with get_conn() as conn:
        c = conn.cursor()
        try:
            c.execute("INSERT INTO workout_plans(plan_name, price_rs, description) VALUES (?,?,?)",
                      (plan_name, price_rs, description))
            conn.commit()
            print("OK: Plan added.")
        except sqlite3.IntegrityError as e:
            print(f"Error: {e}")

def plan_update():
    print("\nUpdate Plan")
    plan_id = int(require(input("Plan ID: "), "Plan ID"))
    plan_name = require(input("Plan Name: "), "Plan Name").upper()
    price_rs = is_float(require(input("Price (Rs): "), "Price"), "Price")
    description = input("Description (optional): ").strip() or None
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("UPDATE workout_plans SET plan_name=?, price_rs=?, description=? WHERE plan_id=?",
                    (plan_name, price_rs, description, plan_id))
        conn.commit()
        print(f"OK: {cur.rowcount} row(s) updated.")

def plan_delete():
    print("\nDelete Plan")
    plan_id = int(require(input("Plan ID: "), "Plan ID"))
    with get_conn() as conn:
        cur = conn.cursor()
        cur.execute("DELETE FROM workout_plans WHERE plan_id=?", (plan_id,))
        conn.commit()
        print(f"OK: {cur.rowcount} plan(s) deleted.")

def plan_list():
    with get_conn() as conn:
        rows = conn.execute("SELECT plan_id, plan_name, price_rs, description FROM workout_plans ORDER BY plan_id;").fetchall()
    print("\nPlans:")
    for r in rows:
        print(f"{r[0]:3} | {r[1]:10.10} | ₹{r[2]:8.2f} | {r[3] or ''}")

def subscribe_plan():
    print("\nSubscribe Member to Plan")
    member_id = int(require(input("Member ID: "), "Member ID"))
    plan_name = require(input("Plan Name (BASIC/GOLD/PLATINUM): "), "Plan Name").upper()
    with get_conn() as conn:
        c = conn.cursor()
        m = c.execute("SELECT 1 FROM members WHERE member_id=?", (member_id,)).fetchone()
        if not m:
            print("Member not found."); return
        row = c.execute("SELECT plan_id, price_rs FROM workout_plans WHERE plan_name=?", (plan_name,)).fetchone()
        if not row:
            print("Plan not found."); return
        plan_id, price = row
        # inactivate previous
        c.execute("UPDATE plan_subscription SET status='INACTIVE', end_date=DATE('now') WHERE member_id=? AND status='ACTIVE'",
                  (member_id,))
        # new active
        c.execute("INSERT INTO plan_subscription(member_id, plan_id, status) VALUES (?,?, 'ACTIVE')",
                  (member_id, plan_id))
        conn.commit()
        print(f"OK: Member {member_id} subscribed to {plan_name} (₹{price}).")

# ------------------------------ Transactions ------------------------------

def next_payment_date_from(last_payment_date: Optional[str]) -> Optional[str]:
    try:
        if not last_payment_date:
            return None
        d = datetime.strptime(last_payment_date, "%Y-%m-%d").date()
        return (d + timedelta(days=30)).isoformat()
    except Exception:
        return None

def record_payment():
    print("\nRecord Payment")
    member_id = int(require(input("Member ID: "), "Member ID"))
    amount_rs = is_float(require(input("Amount (Rs): "), "Amount"), "Amount")
    ptype = require(input("Payment Type (CASH/CARD/UPI/OTHER): "), "Payment Type").upper()
    last_date = parse_date_yyyy_mm_dd(input("Last Payment Date (YYYY-MM-DD, blank=today): ").strip() or date.today().isoformat())

    with get_conn() as conn:
        c = conn.cursor()
        # resolve active plan price
        row = c.execute("""
            SELECT wp.plan_id, wp.price_rs
            FROM plan_subscription ps
            JOIN workout_plans wp ON wp.plan_id=ps.plan_id
            WHERE ps.member_id=? AND ps.status='ACTIVE'
        """, (member_id,)).fetchone()
        plan_id = row[0] if row else None
        fee = float(row[1]) if row else None

        if fee is None:
            print("Error: No active plan for this member. Subscribe a plan first or specify a plan."); return

        # min 1/30th rule
        min_required = fee/30.0
        if amount_rs < min_required - 1e-9:
            print(f"Error: Minimum payment is 1/30 of plan price (₹{min_required:.2f}).")
            return
        # not over fee
        if amount_rs > fee + 1e-9:
            print(f"Error: Amount (₹{amount_rs:.2f}) exceeds plan price (₹{fee:.2f}).")
            return

        next_date = next_payment_date_from(last_date)
        pending = max(fee - amount_rs, 0.0)

        c.execute("""
        INSERT INTO transactions(member_id, plan_id, amount_rs, payment_type, last_payment_date, next_payment_date, pending_dues_rs)
        VALUES (?,?,?,?,?,?,?)
        """, (member_id, plan_id, amount_rs, ptype, last_date, next_date, pending))
        conn.commit()
        print(f"OK: Payment recorded. Next due: {next_date}, Pending: ₹{pending:.2f}")

def list_transactions():
    with get_conn() as conn:
        rows = conn.execute("""
        SELECT t.transaction_id, m.full_name, COALESCE(wp.plan_name, 'UNKNOWN'),
               t.amount_rs, t.payment_type, t.last_payment_date, t.next_payment_date, t.pending_dues_rs
        FROM transactions t
        JOIN members m ON m.member_id=t.member_id
        LEFT JOIN workout_plans wp ON wp.plan_id=t.plan_id
        ORDER BY t.transaction_id DESC;
        """).fetchall()
    print("\nTransactions:")
    for r in rows:
        print(f"{r[0]:3} | {r[1]:20.20} | {r[2]:9.9} | ₹{r[3]:8.2f} | {r[4]:5} | last={r[5]} | next={r[6]} | pending=₹{r[7]:.2f}")

# ------------------------------ Attendance ------------------------------

def clock_in():
    print("\nClock-in")
    member_id = int(require(input("Member ID: "), "Member ID"))
    with get_conn() as conn:
        c = conn.cursor()
        # check open
        row = c.execute("SELECT COUNT(*) FROM attendance WHERE member_id=? AND check_out IS NULL", (member_id,)).fetchone()
        if row and row[0] > 0:
            print("Error: Member already checked-in (open session exists)."); return
        c.execute("INSERT INTO attendance(member_id, check_in) VALUES (?, datetime('now'))", (member_id,))
        conn.commit()
        print("OK: Check-in recorded.")

def clock_out():
    print("\nClock-out")
    member_id = int(require(input("Member ID: "), "Member ID"))
    with get_conn() as conn:
        c = conn.cursor()
        row = c.execute("""
            SELECT attendance_id, check_in FROM attendance
            WHERE member_id=? AND check_out IS NULL
            ORDER BY check_in DESC LIMIT 1
        """, (member_id,)).fetchone()
        if not row:
            print("Error: No open attendance record for this member."); return
        att_id, check_in = row
        check_in_dt = datetime.fromisoformat(check_in)
        now = datetime.now()
        total_minutes = int((now - check_in_dt).total_seconds() // 60)
        c.execute("UPDATE attendance SET check_out=datetime('now'), total_minutes=? WHERE attendance_id=?",
                  (total_minutes, att_id))
        conn.commit()
        print(f"OK: Check-out recorded. Duration ~ {total_minutes} min.")

def list_attendance():
    with get_conn() as conn:
        rows = conn.execute("""
        SELECT a.attendance_id, m.full_name, a.check_in, a.check_out,
               CASE WHEN a.check_out IS NULL THEN 'OPEN' ELSE 'CLOSED' END AS status
        FROM attendance a
        JOIN members m ON m.member_id=a.member_id
        ORDER BY a.attendance_id DESC;
        """).fetchall()
    print("\nAttendance:")
    for r in rows:
        print(f"{r[0]:3} | {r[1]:20.20} | in={r[2]} | out={r[3] or '-'} | {r[4]}")

# ------------------------------ Maintenance ------------------------------

def close_stale_attendance():
    """Close any OPEN attendance older than 12 hours (helper; optional)."""
    with get_conn() as conn:
        c = conn.cursor()
        rows = c.execute("""
        SELECT attendance_id, check_in FROM attendance
        WHERE check_out IS NULL
        """).fetchall()
        n = 0
        for att_id, check_in in rows:
            ci = datetime.fromisoformat(check_in)
            if datetime.now() - ci > timedelta(hours=12):
                total_minutes = int((datetime.now() - ci).total_seconds() // 60)
                c.execute("UPDATE attendance SET check_out=datetime('now'), total_minutes=? WHERE attendance_id=?",
                          (total_minutes, att_id))
                n += 1
        conn.commit()
        print(f"Closed {n} stale attendance record(s).")

# ------------------------------ Menu ------------------------------

MENU = """
================= Gym Management (Terminal) =================
1.  Add Member              2.  List Members
3.  Update Member           4.  Delete Member
5.  Member Details

6.  Add Trainer             7.  List Trainers
8.  Update Trainer          9.  Delete Trainer
10. Assign Trainer -> Member

11. Add Plan                12. List Plans
13. Update Plan             14. Delete Plan
15. Subscribe Plan (Member)

16. Record Payment          17. List Transactions

18. Clock-in                19. Clock-out
20. List Attendance         21. Close stale attendance (>12h)

0.  Exit
=============================================================
"""

def main():
    init_db()
    while True:
        print(MENU)
        choice = input("Select option: ").strip()
        try:
            if choice == "1": member_add()
            elif choice == "2": member_list()
            elif choice == "3": member_update()
            elif choice == "4": member_delete()
            elif choice == "5": member_details()

            elif choice == "6": trainer_add()
            elif choice == "7": trainer_list()
            elif choice == "8": trainer_update()
            elif choice == "9": trainer_delete()
            elif choice == "10": trainer_assign_member()

            elif choice == "11": plan_add()
            elif choice == "12": plan_list()
            elif choice == "13": plan_update()
            elif choice == "14": plan_delete()
            elif choice == "15": subscribe_plan()

            elif choice == "16": record_payment()
            elif choice == "17": list_transactions()

            elif choice == "18": clock_in()
            elif choice == "19": clock_out()
            elif choice == "20": list_attendance()
            elif choice == "21": close_stale_attendance()

            elif choice == "0":
                print("Bye!"); break
            else:
                print("Invalid choice.")
        except ValueError as e:
            print(f"Input error: {e}")
        except sqlite3.IntegrityError as e:
            print(f"DB error: {e}")
        except KeyboardInterrupt:
            print("\nInterrupted.")
            break

if _name_ == "_main_":
    main()