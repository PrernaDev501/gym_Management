import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from datetime import date
from db import DB, DatabaseError, ValidationError
from models.member import MemberModel
from models.trainer import TrainerModel
from models.plan import WorkoutPlanModel, PlanSubscriptionModel
from models.transaction import TransactionModel
from models.attendance import AttendanceModel
from ui.widgets import labeled_entry, tree_with_scroll
from config import TABLES

class GymApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Gym Management System")
        self.geometry("1200x780")
        self.db = DB()

        # Models
        self.member_model = MemberModel(self.db)
        self.trainer_model = TrainerModel(self.db)
        self.plan_model = WorkoutPlanModel(self.db)
        self.sub_model = PlanSubscriptionModel(self.db)
        self.tx_model = TransactionModel(self.db)
        self.att_model = AttendanceModel(self.db)

        # Notebook (tabs)
        nb = ttk.Notebook(self)
        self.members_tab = ttk.Frame(nb)
        self.trainers_tab = ttk.Frame(nb)
        self.plans_tab = ttk.Frame(nb)
        self.transactions_tab = ttk.Frame(nb)
        self.attendance_tab = ttk.Frame(nb)
        nb.add(self.members_tab, text="Members")
        nb.add(self.trainers_tab, text="Trainers")
        nb.add(self.plans_tab, text="Plans")
        nb.add(self.transactions_tab, text="Transactions")
        nb.add(self.attendance_tab, text="Attendance")
        nb.pack(fill='both', expand=True)

        self._build_members_tab()
        self._build_trainers_tab()
        self._build_plans_tab()
        self._build_transactions_tab()
        self._build_attendance_tab()

        # Menu for maintenance
        menubar = tk.Menu(self)
        maint = tk.Menu(menubar, tearoff=0)
        maint.add_command(label="Close stale attendance (sp_close_stale_attendance)", command=self._close_stale_attendance)
        maint.add_command(label="Recalc pending dues (sp_recalc_pending_dues)", command=self._recalc_dues)
        menubar.add_cascade(label="Maintenance", menu=maint)
        self.config(menu=menubar)
    def view_member_details(self):
        sel = self.member_tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a member row first.")
            return
        member_id = int(self.member_tree.item(sel[0])["values"][0])
    
        try:
            info = self.member_model.details(member_id)
        except Exception as e:
            messagebox.showerror("Error", str(e))
            return
    
        m = info.get("member")
        t = info.get("trainer")
        vap = info.get("active_plan")
        vpay = info.get("payment_status")
        txs = info.get("transactions") or []
    
        win = tk.Toplevel(self)
        win.title(f"Member Details — ID {member_id}")
        win.geometry("720x520")
    
        # Top: Member core
        top = ttk.LabelFrame(win, text="Member")
        top.pack(fill='x', padx=10, pady=8)
        if m:
            (mid, full_name, email, phone, gender, mtype, hcm, wkg, jdate) = m
            ttk.Label(top, text=f"Name: {full_name}  |  Gender: {gender}  |  Joined: {jdate}").pack(anchor='w', padx=8, pady=2)
            ttk.Label(top, text=f"Email: {email}  |  Phone: {phone}").pack(anchor='w', padx=8, pady=2)
            ttk.Label(top, text=f"Membership Type: {mtype}  |  Height: {hcm or '-'} cm  |  Weight: {wkg or '-'} kg").pack(anchor='w', padx=8, pady=2)
        else:
            ttk.Label(top, text="(Member record not found)").pack(anchor='w', padx=8, pady=2)
    
        # Trainer
        sec1 = ttk.LabelFrame(win, text="Trainer")
        sec1.pack(fill='x', padx=10, pady=8)
        if t:
            (tid, tname, tspec, tphone, temail) = t
            ttk.Label(sec1, text=f"{tid} — {tname}  ({tspec or 'N/A'})").pack(anchor='w', padx=8, pady=2)
            ttk.Label(sec1, text=f"Phone: {tphone}  |  Email: {temail}").pack(anchor='w', padx=8, pady=2)
        else:
            ttk.Label(sec1, text="No trainer assigned").pack(anchor='w', padx=8, pady=2)
    
        # Plan & Payment snapshot
        sec2 = ttk.LabelFrame(win, text="Plan & Payments")
        sec2.pack(fill='x', padx=10, pady=8)
        if vap:
            (plan_id, plan_name, price_rs, assigned_at) = vap
            ttk.Label(sec2, text=f"Active Plan: {plan_name}  |  Monthly Fee: ₹{price_rs}  |  Since: {assigned_at}").pack(anchor='w', padx=8, pady=2)
        else:
            ttk.Label(sec2, text="No active plan").pack(anchor='w', padx=8, pady=2)
    
        if vpay:
            (pname, monthly_fee, last_dt, next_dt, pending_rs, pay_type, amt_rs) = vpay
            ttk.Label(sec2, text=f"Last Payment: ₹{amt_rs} by {pay_type} on {last_dt}  |  Next Due: {next_dt}  |  Pending: ₹{pending_rs}").pack(anchor='w', padx=8, pady=2)
        else:
            ttk.Label(sec2, text="No payment history yet").pack(anchor='w', padx=8, pady=2)
    
        # Recent transactions list
        sec3 = ttk.LabelFrame(win, text="Recent Transactions")
        sec3.pack(fill='both', expand=True, padx=10, pady=8)
        cols = ("txid", "amount", "type", "last_date", "next_date", "pending")
        tree = ttk.Treeview(sec3, columns=cols, show="headings", height=8)
        for c, h in zip(cols, ("ID","Amount","Type","Last Payment","Next Payment","Pending")):
            tree.heading(c, text=h)
            tree.column(c, width=110, anchor='center')
        tree.pack(fill='both', expand=True, padx=8, pady=4)
    
        for (txid, amount, ptype, lastd, nextd, pending) in txs:
            tree.insert("", "end", values=(txid, float(amount), ptype, lastd, nextd, float(pending)))

    # ------------------ Members ------------------
    def _build_members_tab(self):
        frm = self.members_tab

        # Form
        form = ttk.LabelFrame(frm, text="Add / Update Member")
        form.pack(side='top', fill='x', padx=10, pady=10)

        (f_name, self.en_member_name) = labeled_entry(form, "Full Name")
        (f_email, self.en_member_email) = labeled_entry(form, "Email")
        (f_phone, self.en_member_phone) = labeled_entry(form, "Phone")
        (f_gender, self.en_member_gender) = labeled_entry(form, "Gender (M/F/O)")
        (f_height, self.en_member_height) = labeled_entry(form, "Height (cm)")
        (f_weight, self.en_member_weight) = labeled_entry(form, "Weight (kg)")
        f_name.pack(fill='x'); f_email.pack(fill='x'); f_phone.pack(fill='x')
        f_gender.pack(fill='x'); f_height.pack(fill='x'); f_weight.pack(fill='x')

        btns = ttk.Frame(form)
        ttk.Button(btns, text="Add Member", command=self.add_member).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Update Selected", command=self.update_member).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Delete Selected", command=self.delete_member).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Refresh", command=self.load_members).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="View Details", command=self.view_member_details).pack(side='left', padx=6, pady=6)

        btns.pack(fill='x')

        # Table
        table_frame, self.member_tree = tree_with_scroll(
            frm,
            columns=("id","name","email","phone","gender","type","plan","price"),
            headings=("ID","Name","Email","Phone","Gender","Member Type","Active Plan","Plan Price"),
            height=15
        )
        table_frame.pack(fill='both', expand=True, padx=10, pady=10)
        self.member_tree.bind("<Double-1>", lambda e: self.prompt_assignments())  # lambda usage

        self.load_members()

    def get_member_form(self):
        return {
            "full_name": self.en_member_name.get(),
            "email": self.en_member_email.get(),
            "phone": self.en_member_phone.get(),
            "gender": self.en_member_gender.get().upper(),
            "height_cm": self.en_member_height.get() or None,
            "weight_kg": self.en_member_weight.get() or None,
        }

    def add_member(self):
        data = self.get_member_form()
        try:
            member_id = self.member_model.create(data)
            self.load_members()
            if messagebox.askyesno("Assign", "Member added. Assign trainer and plan now?"):
                self.prompt_assignments(member_id=member_id)
        except (DatabaseError, ValidationError) as e:
            messagebox.showerror("Error", str(e))

    def update_member(self):
        sel = self.member_tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a member row to update.")
            return
        member_id = int(self.member_tree.item(sel[0])["values"][0])
        data = self.get_member_form()
        try:
            self.member_model.update(member_id, data)
            self.load_members()
            messagebox.showinfo("Updated", "Member updated successfully.")
        except (DatabaseError, ValidationError) as e:
            messagebox.showerror("Error", str(e))

    def delete_member(self):
        sel = self.member_tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a member to delete.")
            return
        member_id = int(self.member_tree.item(sel[0])["values"][0])
        if not messagebox.askyesno("Confirm", f"Delete member ID {member_id}?"):
            return
        try:
            self.member_model.delete(member_id)
            self.load_members()
        except DatabaseError as e:
            messagebox.showerror("Error", str(e))

    def load_members(self):
        for r in self.member_tree.get_children():
            self.member_tree.delete(r)
        try:
            rows = self.member_model.list()
            for row in rows:
                self.member_tree.insert("", "end", values=row)
        except DatabaseError as e:
            messagebox.showerror("Error", str(e))

    def prompt_assignments(self, event=None, member_id=None):
        # If invoked by double-click, try to get selected member
        if member_id is None:
            sel = self.member_tree.selection()
            if not sel:
                messagebox.showinfo("Select", "Select a member to assign.")
                return
            member_id = int(self.member_tree.item(sel[0])["values"][0])

        win = tk.Toplevel(self)
        win.title("Assign Trainer & Plan")
        win.geometry("480x300")
        ttk.Label(win, text=f"Member ID: {member_id}", font=("Segoe UI", 10, "bold")).pack(pady=6)

        # Trainer dropdown
        trainer_frame = ttk.Frame(win); trainer_frame.pack(fill='x', padx=10, pady=6)
        ttk.Label(trainer_frame, text="Trainer: ").pack(side='left')
        trainer_cb = ttk.Combobox(trainer_frame, state="readonly", width=40)
        try:
            trainers = self.trainer_model.list()
            trainer_cb["values"] = [f"{t[0]} - {t[1]} (Cap left: {self.trainer_model.capacity_remaining(t[0])})" for t in trainers]
        except DatabaseError as e:
            messagebox.showerror("Error", str(e))
        trainer_cb.pack(side='left', padx=6)

        # Plan dropdown
        plan_frame = ttk.Frame(win); plan_frame.pack(fill='x', padx=10, pady=6)
        ttk.Label(plan_frame, text="Plan: ").pack(side='left')
        plan_cb = ttk.Combobox(plan_frame, state="readonly", width=20)
        try:
            plans = self.plan_model.list()
            plan_cb["values"] = [p[1] for p in plans]  # plan_name
        except DatabaseError as e:
            messagebox.showerror("Error", str(e))
        plan_cb.pack(side='left', padx=6)

        def do_assign():
            try:
                # Trainer assign
                t_val = trainer_cb.get()
                if t_val:
                    t_id = int(t_val.split(" - ")[0])
                    self.trainer_model.assign_member(t_id, member_id)
                # Plan assign
                p_val = plan_cb.get()
                if p_val:
                    self.sub_model.create({"member_id": member_id, "plan_name": p_val})
                self.load_members()
                messagebox.showinfo("Assigned", "Trainer/Plan assigned successfully.")
                win.destroy()

                # Prompt transaction
                if messagebox.askyesno("Payment", "Add a transaction now?"):
                    self.prompt_transaction(member_id)
            except Exception as e:
                messagebox.showerror("Error", str(e))

        ttk.Button(win, text="Assign", command=do_assign).pack(pady=10)

    # ------------------ Trainers ------------------
    def _build_trainers_tab(self):
        frm = self.trainers_tab
        form = ttk.LabelFrame(frm, text="Add / Update Trainer")
        form.pack(side='top', fill='x', padx=10, pady=10)

        (f_tid, self.en_trainer_id) = labeled_entry(form, "Trainer ID (int)")
        (f_name, self.en_trainer_name) = labeled_entry(form, "Full Name")
        (f_spec, self.en_trainer_spec) = labeled_entry(form, "Specialization")
        (f_phone, self.en_trainer_phone) = labeled_entry(form, "Phone")
        (f_email, self.en_trainer_email) = labeled_entry(form, "Email")
        f_tid.pack(fill='x'); f_name.pack(fill='x'); f_spec.pack(fill='x')
        f_phone.pack(fill='x'); f_email.pack(fill='x')

        btns = ttk.Frame(form)
        ttk.Button(btns, text="Add Trainer", command=self.add_trainer).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Update Selected", command=self.update_trainer).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Delete Selected", command=self.delete_trainer).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Refresh", command=self.load_trainers).pack(side='left', padx=6, pady=6)
        btns.pack(fill='x')

        table_frame, self.trainer_tree = tree_with_scroll(
            frm,
            columns=("id","name","spec","phone","email","count"),
            headings=("ID","Name","Specialization","Phone","Email","# Members"),
            height=15
        )
        table_frame.pack(fill='both', expand=True, padx=10, pady=10)
        self.load_trainers()

    def add_trainer(self):
        try:
            data = {
                "trainer_id": int(self.en_trainer_id.get()),
                "full_name": self.en_trainer_name.get(),
                "specialization": self.en_trainer_spec.get(),
                "phone": self.en_trainer_phone.get(),
                "email": self.en_trainer_email.get(),
            }
            self.trainer_model.create(data)
            self.load_trainers()
        except (ValueError, DatabaseError, ValidationError) as e:
            messagebox.showerror("Error", str(e))

    def update_trainer(self):
        sel = self.trainer_tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a trainer row to update.")
            return
        trainer_id = int(self.trainer_tree.item(sel[0])["values"][0])
        try:
            data = {
                "full_name": self.en_trainer_name.get(),
                "specialization": self.en_trainer_spec.get(),
                "phone": self.en_trainer_phone.get(),
                "email": self.en_trainer_email.get(),
            }
            self.trainer_model.update(trainer_id, data)
            self.load_trainers()
            messagebox.showinfo("Updated", "Trainer updated successfully.")
        except (DatabaseError, ValidationError) as e:
            messagebox.showerror("Error", str(e))

    def delete_trainer(self):
        sel = self.trainer_tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a trainer to delete.")
            return
        trainer_id = int(self.trainer_tree.item(sel[0])["values"][0])
        if not messagebox.askyesno("Confirm", f"Delete trainer ID {trainer_id}?"):
            return
        try:
            self.trainer_model.delete(trainer_id)
            self.load_trainers()
        except DatabaseError as e:
            messagebox.showerror("Error", str(e))

    def load_trainers(self):
        for r in self.trainer_tree.get_children():
            self.trainer_tree.delete(r)
        try:
            rows = self.trainer_model.list()
            for row in rows:
                self.trainer_tree.insert("", "end", values=row)
        except DatabaseError as e:
            messagebox.showerror("Error", str(e))

    # ------------------ Plans ------------------
    def _build_plans_tab(self):
        frm = self.plans_tab
        form = ttk.LabelFrame(frm, text="Add / Update Workout Plan")
        form.pack(side='top', fill='x', padx=10, pady=10)
        (f_name, self.en_plan_name) = labeled_entry(form, "Plan Name (BASIC/GOLD/PLATINUM)")
        (f_price, self.en_plan_price) = labeled_entry(form, "Price (Rs)")
        (f_desc, self.en_plan_desc) = labeled_entry(form, "Description")
        f_name.pack(fill='x'); f_price.pack(fill='x'); f_desc.pack(fill='x')

        btns = ttk.Frame(form)
        ttk.Button(btns, text="Add Plan", command=self.add_plan).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Update Selected", command=self.update_plan).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Delete Selected", command=self.delete_plan).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Refresh", command=self.load_plans).pack(side='left', padx=6, pady=6)
        btns.pack(fill='x')

        table_frame, self.plan_tree = tree_with_scroll(
            frm,
            columns=("id","name","price","desc"),
            headings=("ID","Plan Name","Price (Rs)","Description"),
            height=15
        )
        table_frame.pack(fill='both', expand=True, padx=10, pady=10)
        self.load_plans()

    def add_plan(self):
        try:
            data = {
                "plan_name": self.en_plan_name.get().upper(),
                "price_rs": float(self.en_plan_price.get() or 0),
                "description": self.en_plan_desc.get(),
            }
            self.plan_model.create(data)
            self.load_plans()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def update_plan(self):
        sel = self.plan_tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a plan to update.")
            return
        plan_id = int(self.plan_tree.item(sel[0])["values"][0])
        try:
            data = {
                "plan_name": self.en_plan_name.get().upper(),
                "price_rs": float(self.en_plan_price.get() or 0),
                "description": self.en_plan_desc.get(),
            }
            self.plan_model.update(plan_id, data)
            self.load_plans()
            messagebox.showinfo("Updated", "Plan updated successfully.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def delete_plan(self):
        sel = self.plan_tree.selection()
        if not sel:
            messagebox.showinfo("Select", "Please select a plan to delete.")
            return
        plan_id = int(self.plan_tree.item(sel[0])["values"][0])
        if not messagebox.askyesno("Confirm", f"Delete plan ID {plan_id}?"):
            return
        try:
            self.plan_model.delete(plan_id)
            self.load_plans()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def load_plans(self):
        for r in self.plan_tree.get_children():
            self.plan_tree.delete(r)
        try:
            rows = self.plan_model.list()
            for row in rows:
                self.plan_tree.insert("", "end", values=row)
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # ------------------ Transactions ------------------
    def _build_transactions_tab(self):
        frm = self.transactions_tab
        form = ttk.LabelFrame(frm, text="Add / Update Transaction")
        form.pack(side='top', fill='x', padx=10, pady=10)

        (f_mid, self.en_tx_member_id) = labeled_entry(form, "Member ID")
        (f_amt, self.en_tx_amount) = labeled_entry(form, "Amount (Rs)")
        # Payment type
        pt_frame = ttk.Frame(form); pt_frame.pack(fill='x')
        ttk.Label(pt_frame, text="Payment Type", width=18, anchor='w').pack(side='left', padx=4, pady=2)
        self.cb_payment_type = ttk.Combobox(pt_frame, state="readonly", values=["CASH","CARD","UPI","OTHER"], width=28)
        self.cb_payment_type.current(0)
        self.cb_payment_type.pack(side='left', padx=4, pady=2)
        (f_date, self.en_tx_date) = labeled_entry(form, "Last Payment Date (YYYY-MM-DD)")
        f_mid.pack(fill='x'); f_amt.pack(fill='x'); f_date.pack(fill='x')

        btns = ttk.Frame(form)
        ttk.Button(btns, text="Add Transaction", command=self.add_transaction).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Refresh", command=self.load_transactions).pack(side='left', padx=6, pady=6)
        btns.pack(fill='x')

        table_frame, self.tx_tree = tree_with_scroll(
            frm,
            columns=("id","member","plan","amount","type","last","next","dues"),
            headings=("ID","Member","Plan","Amount","Type","Last Payment","Next Payment","Pending Dues"),
            height=15
        )
        table_frame.pack(fill='both', expand=True, padx=10, pady=10)
        self.load_transactions()

    def prompt_transaction(self, member_id: int):
        # quick dialog to add amount and payment type
        amt = simpledialog.askstring("Payment", "Amount (Rs):", parent=self)
        if not amt:
            return
        try:
            self.tx_model.create({
                "member_id": member_id,
                "amount_rs": float(amt),
                "payment_type": "CASH",
                "last_payment_date": str(date.today()),
            })
            self.load_transactions()
            messagebox.showinfo("Saved", "Transaction saved.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def add_transaction(self):
        try:
            data = {
                "member_id": int(self.en_tx_member_id.get()),
                "amount_rs": float(self.en_tx_amount.get() or 0),
                "payment_type": self.cb_payment_type.get(),
                "last_payment_date": (self.en_tx_date.get() or None),
            }
            self.tx_model.create(data)
            self.load_transactions()
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def load_transactions(self):
        for r in self.tx_tree.get_children():
            self.tx_tree.delete(r)
        try:
            rows = self.tx_model.list()
            for row in rows:
                self.tx_tree.insert("", "end", values=row)
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # ------------------ Attendance ------------------
    def _build_attendance_tab(self):
        frm = self.attendance_tab
        form = ttk.LabelFrame(frm, text="Clock-in / Clock-out")
        form.pack(side='top', fill='x', padx=10, pady=10)

        (f_mid, self.en_att_member_id) = labeled_entry(form, "Member ID")
        f_mid.pack(fill='x')

        btns = ttk.Frame(form); btns.pack(fill='x')
        ttk.Button(btns, text="Clock-in", command=self.clock_in).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Clock-out", command=self.clock_out).pack(side='left', padx=6, pady=6)
        ttk.Button(btns, text="Refresh", command=self.load_attendance).pack(side='left', padx=6, pady=6)

        table_frame, self.att_tree = tree_with_scroll(
            frm,
            columns=("id","member","in","out","status"),
            headings=("ID","Member","Check-in","Check-out","Status"),
            height=16
        )
        table_frame.pack(fill='both', expand=True, padx=10, pady=10)
        self.load_attendance()

    def clock_in(self):
        try:
            member_id = int(self.en_att_member_id.get())
            self.att_model.create({"member_id": member_id})
            self.load_attendance()
            messagebox.showinfo("Clock-in", "Clock-in recorded.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def clock_out(self):
        try:
            member_id = int(self.en_att_member_id.get())
            self.att_model.update(member_id, {})
            self.load_attendance()
            messagebox.showinfo("Clock-out", "Clock-out recorded.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def load_attendance(self):
        for r in self.att_tree.get_children():
            self.att_tree.delete(r)
        try:
            rows = self.att_model.list()
            for row in rows:
                self.att_tree.insert("", "end", values=row)
        except Exception as e:
            messagebox.showerror("Error", str(e))

    # ------------------ Maintenance ------------------
    def _close_stale_attendance(self):
        try:
            from db import DatabaseError
            self.db.callproc('sp_close_stale_attendance', ())
            self.load_attendance()
            messagebox.showinfo("Done", "Closed stale open attendance records.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

    def _recalc_dues(self):
        try:
            self.db.callproc('sp_recalc_pending_dues', ())
            self.load_transactions()
            messagebox.showinfo("Done", "Recalculated pending dues & next payment dates.")
        except Exception as e:
            messagebox.showerror("Error", str(e))

if __name__ == "__main__":
    app = GymApp()
    app.mainloop()
