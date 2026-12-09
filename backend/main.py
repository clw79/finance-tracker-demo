"""
Family Finance Tracker — FastAPI Backend
Serves both the REST API (/api/*) and the frontend SPA (index.html).
"""

from fastapi import FastAPI, Depends, HTTPException
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import text
from datetime import date
import json

from database import engine, get_db, Base, SessionLocal
import models
from seed import seed_demo_data

# Create all tables on startup
Base.metadata.create_all(bind=engine)

# Lightweight migrations — create_all() doesn't add columns to existing tables
if engine.dialect.name == "postgresql":
  with engine.begin() as conn:
      conn.execute(text("ALTER TABLE bills ADD COLUMN IF NOT EXISTS category VARCHAR(50)"))
      conn.execute(text("ALTER TABLE bills ADD COLUMN IF NOT EXISTS federal BOOLEAN"))
      conn.execute(text("ALTER TABLE bills ADD COLUMN IF NOT EXISTS sub_loans JSON"))
      conn.execute(text("ALTER TABLE savings ADD COLUMN IF NOT EXISTS role VARCHAR(30)"))
      conn.execute(text("ALTER TABLE savings ADD COLUMN IF NOT EXISTS balance_date VARCHAR(20)"))
      conn.execute(text("ALTER TABLE savings ADD COLUMN IF NOT EXISTS balance_history JSON"))
      conn.execute(text("ALTER TABLE expenses ADD COLUMN IF NOT EXISTS adjusted BOOLEAN"))

# Load sample data into an empty database (see seed.py)
with SessionLocal() as _db:
    seed_demo_data(_db)

app = FastAPI(title="Family Finance Tracker")


# ── Serialisation helpers ─────────────────────────────────────────────────────

def dec(v):
    """Convert Decimal → float for JSON; None → None."""
    return float(v) if v is not None else None


def bill_to_dict(b: models.Bill) -> dict:
    return {
        "id": b.id,
        "company": b.company,
        "amount": dec(b.amount),
        "frequency": b.frequency,
        "dueDay": b.due_day,
        "dueMonth": b.due_month,
        "startDate": b.start_date,
        "billType": b.bill_type,
        "owner": b.owner,
        "accountNumber": b.account_number,
        "balance": dec(b.balance),
        "previousBalance": dec(b.previous_balance),
        "creditLimit": dec(b.credit_limit),
        "rate": dec(b.rate),
        "balanceHistory": b.balance_history or [],
        "category": b.category,
        "federal": b.federal,
        "subLoans": b.sub_loans or [],
    }


def savings_to_dict(s: models.Savings) -> dict:
    return {
        "id": s.id,
        "name": s.name,
        "type": s.type,
        "institution": s.institution,
        "owner": s.owner,
        "balance": dec(s.balance),
        "prevBalance": dec(s.prev_balance),
        "role": s.role,
        "balanceDate": s.balance_date,
        "balanceHistory": s.balance_history or [],
    }


def expense_to_dict(e: models.Expense) -> dict:
    return {"id": e.id, "date": e.date, "amount": dec(e.amount), "category": e.category, "note": e.note,
            "adjusted": bool(e.adjusted)}


VALID_ROLES = {None, "", "bills", "bills_savings", "expense_savings", "expenses", "rainy_day"}


def clear_role_elsewhere(db: Session, role, keep_id=None):
    """Each 'used for' role belongs to one account at a time."""
    if not role:
        return
    q = db.query(models.Savings).filter(models.Savings.role == role)
    if keep_id is not None:
        q = q.filter(models.Savings.id != keep_id)
    for other in q.all():
        other.role = None


def income_to_dict(i: models.Income) -> dict:
    return {
        "id": i.id,
        "name": i.name,
        "amount": dec(i.amount),
        "date": i.date,
        "source": i.source,
        "isRecurring": i.is_recurring,
        "frequency": i.frequency,
    }


# ── GET /api/state — full state snapshot ─────────────────────────────────────

@app.get("/api/state")
def get_state(db: Session = Depends(get_db)):
    """
    Returns the entire application state as a single JSON object in the exact
    shape the frontend JavaScript expects — a drop-in replacement for the
    in-memory `state` object.
    """
    bills = db.query(models.Bill).order_by(models.Bill.id).all()
    savings = db.query(models.Savings).order_by(models.Savings.id).all()
    incomes = db.query(models.Income).order_by(models.Income.id).all()

    paid_rows = db.query(models.PaidStatus).all()
    paid_status = {
        f"{r.bill_id}-{r.due_date}": r.is_paid
        for r in paid_rows
        if r.is_paid  # only store True entries; False == not present
    }

    paycheck_rows = db.query(models.PaycheckActual).all()
    paycheck_actuals = {r.pay_key: dec(r.amount) for r in paycheck_rows}

    bill_actual_rows = db.query(models.BillAmountActual).all()
    bill_amount_actuals = {
        f"{r.bill_id}-{r.due_date}": dec(r.amount)
        for r in bill_actual_rows
    }

    income_actual_rows = db.query(models.IncomeActual).all()
    income_actuals = {
        f"inc-{r.income_id}-{r.occurrence_date}": dec(r.amount)
        for r in income_actual_rows
    }

    focus_setting = db.query(models.AppSetting).filter_by(key="focusDebtId").first()
    focus_debt_id = (
        int(focus_setting.value)
        if focus_setting and focus_setting.value
        else None
    )

    config_row = db.query(models.AppSetting).filter_by(key="config").first()
    try:
        config = json.loads(config_row.value) if config_row and config_row.value else {}
    except ValueError:
        config = {}
    transfers = {t.key: {"amount": dec(t.amount), "date": t.done_date}
                 for t in db.query(models.Transfer).all()}
    expenses = [expense_to_dict(e) for e in
                db.query(models.Expense).order_by(models.Expense.date.desc(), models.Expense.id.desc()).all()]

    return {
        "config": config,
        "transfers": transfers,
        "expenses": expenses,
        "bills": [bill_to_dict(b) for b in bills],
        "savings": [savings_to_dict(s) for s in savings],
        "incomes": [income_to_dict(i) for i in incomes],
        "paidStatus": paid_status,
        "paycheckActuals": paycheck_actuals,
        "billAmountActuals": bill_amount_actuals,
        "incomeActuals": income_actuals,
        "focusDebtId": focus_debt_id,
    }


# ── BILLS ─────────────────────────────────────────────────────────────────────

@app.post("/api/bills", status_code=201)
def create_bill(body: dict, db: Session = Depends(get_db)):
    b = models.Bill(
        company=body["company"],
        amount=body["amount"],
        frequency=body["frequency"],
        due_day=body.get("dueDay"),
        due_month=body.get("dueMonth"),
        start_date=body.get("startDate"),
        bill_type=body["billType"],
        owner=body.get("owner"),
        account_number=body.get("accountNumber"),
        balance=body.get("balance"),
        credit_limit=body.get("creditLimit"),
        rate=body.get("rate"),
        category=body.get("category"),
        federal=body.get("federal"),
        sub_loans=body.get("subLoans"),
        balance_history=[],
    )
    db.add(b)
    db.commit()
    db.refresh(b)
    return bill_to_dict(b)


@app.put("/api/bills/{bill_id}")
def update_bill(bill_id: int, body: dict, db: Session = Depends(get_db)):
    b = db.query(models.Bill).filter_by(id=bill_id).first()
    if not b:
        raise HTTPException(404, "Bill not found")
    b.company = body.get("company", b.company)
    b.amount = body.get("amount", b.amount)
    b.frequency = body.get("frequency", b.frequency)
    b.due_day = body.get("dueDay", b.due_day)
    b.due_month = body.get("dueMonth", b.due_month)
    b.start_date = body.get("startDate", b.start_date)
    b.bill_type = body.get("billType", b.bill_type)
    b.owner = body.get("owner", b.owner)
    b.account_number = body.get("accountNumber", b.account_number)
    b.balance = body.get("balance", b.balance)
    b.credit_limit = body.get("creditLimit", b.credit_limit)
    b.rate = body.get("rate", b.rate)
    b.category = body.get("category", b.category)
    b.federal = body.get("federal", b.federal)
    if b.sub_loans:
        # Grouped loans: balance/rate always come from the individual loans
        b.balance, b.rate = subloan_totals(b.sub_loans)
    db.commit()
    db.refresh(b)
    return bill_to_dict(b)


def subloan_totals(loans):
    """Total balance and balance-weighted average rate of a list of sub-loans."""
    total = round(sum(float(l.get("balance") or 0) for l in loans), 2)
    weighted = sum(float(l.get("balance") or 0) * float(l.get("rate") or 0) for l in loans)
    rate = round(weighted / total, 2) if total > 0 else round(
        max((float(l.get("rate") or 0) for l in loans), default=0), 2)
    return total, rate


def push_balance(b, new_balance, today):
    """Record the current balance in the rolling history, then set the new one."""
    history = list(b.balance_history or [])
    if b.balance is not None:
        history.append({"date": today, "balance": float(b.balance)})
    if len(history) > 10:
        history = history[-10:]
    b.previous_balance = b.balance
    b.balance = new_balance
    b.balance_history = history


@app.put("/api/bills/{bill_id}/history")
def set_bill_history(bill_id: int, body: dict, db: Session = Depends(get_db)):
    """
    Replace a debt's balance history (edit / remove past updates). Optionally also
    set the current balance (used by "undo last update").
    """
    b = db.query(models.Bill).filter_by(id=bill_id).first()
    if not b:
        raise HTTPException(404, "Bill not found")
    history = []
    for h in body.get("history") or []:
        try:
            bal = round(float(h.get("balance")), 2)
        except (TypeError, ValueError):
            raise HTTPException(400, "Each history entry needs a numeric balance")
        d = str(h.get("date") or "")[:10]
        if bal < 0 or len(d) != 10:
            raise HTTPException(400, "Each history entry needs a date and a balance of 0 or more")
        history.append({"date": d, "balance": bal})
    history.sort(key=lambda h: h["date"])
    b.balance_history = history[-10:]
    if body.get("balance") is not None and not b.sub_loans:
        b.balance = round(float(body["balance"]), 2)
    b.previous_balance = history[-1]["balance"] if history else None
    db.commit()
    db.refresh(b)
    return bill_to_dict(b)


@app.patch("/api/bills/{bill_id}/subloans")
def update_bill_subloans(bill_id: int, body: dict, db: Session = Depends(get_db)):
    """
    Replace the individual loans of a grouped loan account (e.g. a student-loan
    servicer). Balance becomes the total and rate the weighted average; the old
    total is pushed into balance history like a normal balance update.
    """
    b = db.query(models.Bill).filter_by(id=bill_id).first()
    if not b:
        raise HTTPException(404, "Bill not found")
    loans = []
    for l in body.get("subLoans") or []:
        try:
            bal = round(float(l.get("balance")), 2)
            rate = round(float(l.get("rate") or 0), 3)
        except (TypeError, ValueError):
            raise HTTPException(400, "Each loan needs a numeric balance and rate")
        if bal < 0 or rate < 0:
            raise HTTPException(400, "Balance and rate can't be negative")
        loans.append({"name": str(l.get("name") or "").strip()[:100], "balance": bal, "rate": rate})
    total, rate = subloan_totals(loans)
    if not b.balance_history and not b.balance:
        b.balance = total            # first time loans are entered: nothing to compare against yet
    else:
        push_balance(b, total, body.get("date", str(date.today())))
    b.rate = rate
    b.sub_loans = loans
    if not b.category:
        b.category = "student"
    db.commit()
    db.refresh(b)
    return bill_to_dict(b)


@app.delete("/api/bills/{bill_id}")
def delete_bill(bill_id: int, db: Session = Depends(get_db)):
    b = db.query(models.Bill).filter_by(id=bill_id).first()
    if not b:
        raise HTTPException(404, "Bill not found")
    # Cascade-delete related rows
    db.query(models.PaidStatus).filter_by(bill_id=bill_id).delete()
    db.query(models.BillAmountActual).filter_by(bill_id=bill_id).delete()
    db.delete(b)
    db.commit()
    return {"ok": True}


@app.patch("/api/bills/{bill_id}/balance")
def update_bill_balance(bill_id: int, body: dict, db: Session = Depends(get_db)):
    """
    Updates the running balance on a CC or loan.
    Pushes the CURRENT balance into history before overwriting (same logic as
    the original in-memory app).
    """
    b = db.query(models.Bill).filter_by(id=bill_id).first()
    if not b:
        raise HTTPException(404, "Bill not found")

    new_balance = body["balance"]
    today = body.get("date", str(date.today()))

    # Push current balance to rolling history
    history = list(b.balance_history or [])
    if b.balance is not None:
        history.append({"date": today, "balance": float(b.balance)})
    if len(history) > 10:
        history = history[-10:]

    b.previous_balance = b.balance
    b.balance = new_balance
    b.balance_history = history

    if body.get("rate") is not None:
        b.rate = body["rate"]
    if body.get("creditLimit") is not None:
        b.credit_limit = body["creditLimit"]

    db.commit()
    db.refresh(b)
    return bill_to_dict(b)


# ── SAVINGS ───────────────────────────────────────────────────────────────────

@app.post("/api/savings", status_code=201)
def create_savings(body: dict, db: Session = Depends(get_db)):
    s = models.Savings(
        name=body["name"],
        type=body["type"],
        institution=body.get("institution"),
        owner=body.get("owner"),
        balance=body.get("balance", 0),
        role=body.get("role") or None,
        balance_date=body.get("balanceDate") or str(date.today()),
        balance_history=[],
    )
    if s.role not in VALID_ROLES:
        raise HTTPException(400, "Unknown account role")
    clear_role_elsewhere(db, s.role)
    db.add(s)
    db.commit()
    db.refresh(s)
    return savings_to_dict(s)


@app.put("/api/savings/{savings_id}")
def update_savings(savings_id: int, body: dict, db: Session = Depends(get_db)):
    s = db.query(models.Savings).filter_by(id=savings_id).first()
    if not s:
        raise HTTPException(404, "Account not found")
    s.name = body.get("name", s.name)
    s.type = body.get("type", s.type)
    s.institution = body.get("institution", s.institution)
    s.owner = body.get("owner", s.owner)
    if "balance" in body and body["balance"] is not None and float(body["balance"]) != float(s.balance or 0):
        push_savings_balance(s, body["balance"], str(date.today()))
    if "role" in body:
        role = body["role"] or None
        if role not in VALID_ROLES:
            raise HTTPException(400, "Unknown account role")
        clear_role_elsewhere(db, role, keep_id=s.id)
        s.role = role
    db.commit()
    db.refresh(s)
    return savings_to_dict(s)


@app.delete("/api/savings/{savings_id}")
def delete_savings(savings_id: int, db: Session = Depends(get_db)):
    s = db.query(models.Savings).filter_by(id=savings_id).first()
    if not s:
        raise HTTPException(404, "Account not found")
    db.delete(s)
    db.commit()
    return {"ok": True}


@app.patch("/api/savings/{savings_id}/balance")
def update_savings_balance(savings_id: int, body: dict, db: Session = Depends(get_db)):
    """Updates balance and stores the old balance as prev_balance for delta display."""
    s = db.query(models.Savings).filter_by(id=savings_id).first()
    if not s:
        raise HTTPException(404, "Account not found")
    push_savings_balance(s, body["balance"], body.get("date") or str(date.today()))
    db.commit()
    db.refresh(s)
    return savings_to_dict(s)


def push_savings_balance(s, new_balance, today):
    """Keep the previous check-in (date + balance) so the app can compare against the plan."""
    history = list(s.balance_history or [])
    if s.balance is not None and s.balance_date:   # older accounts have no date yet — nothing to compare against
        history.append({"date": s.balance_date, "balance": float(s.balance)})
    s.balance_history = history[-30:]
    s.prev_balance = s.balance
    s.balance = new_balance
    s.balance_date = today


# ── APP CONFIG (pay amounts, weekly expense, split) ──────────────────────────

@app.put("/api/config")
def set_config(body: dict, db: Session = Depends(get_db)):
    row = db.query(models.AppSetting).filter_by(key="config").first()
    value = json.dumps(body)
    if row:
        row.value = value
    else:
        db.add(models.AppSetting(key="config", value=value))
    db.commit()
    return body


# ── PAYCHECK PLAN TRANSFERS (checklist) ──────────────────────────────────────

@app.put("/api/transfers/{key}")
def set_transfer(key: str, body: dict, db: Session = Depends(get_db)):
    try:
        amount = round(float(body.get("amount")), 2)
    except (TypeError, ValueError):
        raise HTTPException(400, "amount is required")
    t = db.query(models.Transfer).filter_by(key=key).first()
    if t:
        t.amount = amount
        t.done_date = body.get("date") or t.done_date
    else:
        db.add(models.Transfer(key=key[:100], amount=amount, done_date=body.get("date") or str(date.today())))
    db.commit()
    return {"ok": True}


@app.delete("/api/transfers/{key}")
def delete_transfer(key: str, db: Session = Depends(get_db)):
    db.query(models.Transfer).filter_by(key=key).delete()
    db.commit()
    return {"ok": True}


# ── EXPENSE LOG (optional) ───────────────────────────────────────────────────

@app.post("/api/expenses", status_code=201)
def create_expense(body: dict, db: Session = Depends(get_db)):
    try:
        amount = round(float(body.get("amount")), 2)
    except (TypeError, ValueError):
        raise HTTPException(400, "amount is required")
    e = models.Expense(date=body.get("date") or str(date.today()), amount=amount,
                       category=body.get("category"), note=(body.get("note") or "")[:255])
    # amount > 0 = purchase (money out), amount < 0 = money in (cash back, refund)
    if body.get("adjustBalance"):
        acct = db.query(models.Savings).filter_by(role="expenses").first()
        if acct:
            nudge_savings_balance(acct, -amount, body.get("today") or str(date.today()))
            e.adjusted = True
    db.add(e)
    db.commit()
    db.refresh(e)
    return expense_to_dict(e)


def nudge_savings_balance(s, delta, today):
    """Shift an account balance by a logged entry. Keeps at most one check-in per day in the history."""
    if s.balance_date and s.balance_date != today:
        history = list(s.balance_history or [])
        history.append({"date": s.balance_date, "balance": float(s.balance or 0)})
        s.balance_history = history[-30:]
    s.prev_balance = s.balance
    s.balance = round(float(s.balance or 0) + delta, 2)
    s.balance_date = today


@app.delete("/api/expenses/{expense_id}")
def delete_expense(expense_id: int, db: Session = Depends(get_db)):
    e = db.query(models.Expense).filter_by(id=expense_id).first()
    if e:
        if e.adjusted:   # put the money back
            acct = db.query(models.Savings).filter_by(role="expenses").first()
            if acct:
                nudge_savings_balance(acct, float(e.amount), str(date.today()))
        db.delete(e)
        db.commit()
    return {"ok": True}


# ── INCOMES ───────────────────────────────────────────────────────────────────

@app.post("/api/incomes", status_code=201)
def create_income(body: dict, db: Session = Depends(get_db)):
    i = models.Income(
        name=body["name"],
        amount=body["amount"],
        date=body["date"],
        source=body.get("source"),
        is_recurring=body.get("isRecurring", False),
        frequency=body.get("frequency"),
    )
    db.add(i)
    db.commit()
    db.refresh(i)
    return income_to_dict(i)


@app.put("/api/incomes/{income_id}")
def update_income(income_id: int, body: dict, db: Session = Depends(get_db)):
    i = db.query(models.Income).filter_by(id=income_id).first()
    if not i:
        raise HTTPException(404, "Income not found")
    i.name = body.get("name", i.name)
    i.amount = body.get("amount", i.amount)
    i.date = body.get("date", i.date)
    i.source = body.get("source", i.source)
    i.is_recurring = body.get("isRecurring", i.is_recurring)
    i.frequency = body.get("frequency", i.frequency)
    db.commit()
    db.refresh(i)
    return income_to_dict(i)


@app.delete("/api/incomes/{income_id}")
def delete_income(income_id: int, db: Session = Depends(get_db)):
    i = db.query(models.Income).filter_by(id=income_id).first()
    if not i:
        raise HTTPException(404, "Income not found")
    db.query(models.IncomeActual).filter_by(income_id=income_id).delete()
    db.delete(i)
    db.commit()
    return {"ok": True}


# ── PAID STATUS ───────────────────────────────────────────────────────────────

@app.post("/api/paid/{bill_id}/{due_date}")
def toggle_paid(bill_id: int, due_date: str, db: Session = Depends(get_db)):
    """Toggles paid status for a bill on a specific due date."""
    row = db.query(models.PaidStatus).filter_by(
        bill_id=bill_id, due_date=due_date
    ).first()
    if row:
        row.is_paid = not row.is_paid
    else:
        row = models.PaidStatus(bill_id=bill_id, due_date=due_date, is_paid=True)
        db.add(row)
    db.commit()
    return {"isPaid": row.is_paid}


# ── PAYCHECK ACTUALS ──────────────────────────────────────────────────────────

@app.put("/api/paycheck-actuals/{key:path}")
def set_paycheck_actual(key: str, body: dict, db: Session = Depends(get_db)):
    """
    key: YYYY-MM-DD for Alex, or jordan-YYYY-MM-DD for Jordan.
    The :path suffix lets FastAPI capture keys containing dashes correctly.
    """
    row = db.query(models.PaycheckActual).filter_by(pay_key=key).first()
    if row:
        row.amount = body["amount"]
    else:
        row = models.PaycheckActual(pay_key=key, amount=body["amount"])
        db.add(row)
    db.commit()
    return {"ok": True}


@app.delete("/api/paycheck-actuals/{key:path}")
def delete_paycheck_actual(key: str, db: Session = Depends(get_db)):
    db.query(models.PaycheckActual).filter_by(pay_key=key).delete()
    db.commit()
    return {"ok": True}


# ── BILL AMOUNT ACTUALS ───────────────────────────────────────────────────────

@app.put("/api/bill-actuals/{bill_id}/{due_date}")
def set_bill_actual(bill_id: int, due_date: str, body: dict, db: Session = Depends(get_db)):
    row = db.query(models.BillAmountActual).filter_by(
        bill_id=bill_id, due_date=due_date
    ).first()
    if row:
        row.amount = body["amount"]
    else:
        row = models.BillAmountActual(bill_id=bill_id, due_date=due_date, amount=body["amount"])
        db.add(row)
    db.commit()
    return {"ok": True}


@app.delete("/api/bill-actuals/{bill_id}/{due_date}")
def delete_bill_actual(bill_id: int, due_date: str, db: Session = Depends(get_db)):
    db.query(models.BillAmountActual).filter_by(
        bill_id=bill_id, due_date=due_date
    ).delete()
    db.commit()
    return {"ok": True}


# ── INCOME ACTUALS ────────────────────────────────────────────────────────────

@app.put("/api/income-actuals/{income_id}/{occ_date}")
def set_income_actual(income_id: int, occ_date: str, body: dict, db: Session = Depends(get_db)):
    row = db.query(models.IncomeActual).filter_by(
        income_id=income_id, occurrence_date=occ_date
    ).first()
    if row:
        row.amount = body["amount"]
    else:
        row = models.IncomeActual(income_id=income_id, occurrence_date=occ_date, amount=body["amount"])
        db.add(row)
    db.commit()
    return {"ok": True}


@app.delete("/api/income-actuals/{income_id}/{occ_date}")
def delete_income_actual(income_id: int, occ_date: str, db: Session = Depends(get_db)):
    db.query(models.IncomeActual).filter_by(
        income_id=income_id, occurrence_date=occ_date
    ).delete()
    db.commit()
    return {"ok": True}


# ── APP SETTINGS ──────────────────────────────────────────────────────────────

@app.put("/api/settings/{key}")
def set_setting(key: str, body: dict, db: Session = Depends(get_db)):
    value = str(body["value"]) if body.get("value") is not None else None
    row = db.query(models.AppSetting).filter_by(key=key).first()
    if row:
        row.value = value
    else:
        row = models.AppSetting(key=key, value=value)
        db.add(row)
    db.commit()
    return {"ok": True}


# ── STATIC FILES — serve the SPA last (catch-all) ────────────────────────────
# Must be AFTER all API routes so /api/* paths are matched first.

app.mount("/", StaticFiles(directory="frontend", html=True), name="frontend")
