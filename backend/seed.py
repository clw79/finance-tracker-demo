"""
Demo data — loaded on first start so the app has something to show.

Runs only when the database is empty and SEED_DEMO_DATA is not "false".
All names, companies and amounts are made up.
"""

import os
from datetime import date

import models


DEMO_BILLS = [
    # Everyday bills
    dict(company="City Power & Light", amount=145, frequency="monthly", due_day=12, bill_type="bill", owner="Alex"),
    dict(company="Water & Sewer", amount=68, frequency="monthly", due_day=18, bill_type="bill", owner="Alex"),
    dict(company="Home Internet", amount=75, frequency="monthly", due_day=3, bill_type="bill", owner="Jordan"),
    dict(company="Phone Plan", amount=110, frequency="monthly", due_day=22, bill_type="bill", owner="Jordan"),
    dict(company="Car Insurance", amount=640, frequency="yearly", due_day=15, due_month=2, bill_type="bill", owner="Alex"),
    dict(company="Streaming Service", amount=16, frequency="monthly", due_day=9, bill_type="bill", owner="Jordan"),
    # Debts
    dict(company="Home Mortgage", amount=1650, frequency="monthly", due_day=1, bill_type="loan", owner="Alex",
         balance=248000, rate=6.25, category="mortgage"),
    dict(company="Auto Loan", amount=385, frequency="monthly", due_day=20, bill_type="loan", owner="Jordan",
         balance=11200, rate=7.40, category="loan"),
    dict(company="Student Loan", amount=210, frequency="monthly", due_day=25, bill_type="loan", owner="Alex",
         balance=14500, rate=5.05, category="student", federal=True),
    dict(company="Rewards Visa", amount=120, frequency="monthly", due_day=14, bill_type="cc", owner="Jordan",
         balance=3150, credit_limit=8000, rate=24.99, category="cc"),
    dict(company="Store Card", amount=45, frequency="monthly", due_day=27, bill_type="cc", owner="Alex",
         balance=860, credit_limit=2500, rate=29.99, category="cc"),
]

DEMO_SAVINGS = [
    dict(name="Bills Checking", type="checking", institution="Demo Bank", owner="Alex", balance=1850, role="bills"),
    dict(name="Bills Savings", type="savings", institution="Demo Bank", owner="Alex", balance=1200, role="bills_savings"),
    dict(name="Everyday Checking", type="checking", institution="Demo Credit Union", owner="Jordan", balance=640, role="expenses"),
    dict(name="Expenses Savings", type="savings", institution="Demo Credit Union", owner="Jordan", balance=900, role="expense_savings"),
    dict(name="Emergency Fund", type="savings", institution="Demo Online Bank", owner="Alex", balance=5400, role="rainy_day"),
    dict(name="Workplace 401(k)", type="401k", institution="Demo Retirement Co.", owner="Alex", balance=38500),
    dict(name="Roth IRA", type="ira", institution="Demo Brokerage", owner="Jordan", balance=12750),
]

DEMO_INCOMES = [
    dict(name="Side gig", amount=250, date="2026-01-10", source="Jordan", is_recurring=True, frequency="monthly"),
    dict(name="Tax refund", amount=1400, date="2027-03-15", source="Joint", is_recurring=False),
]


def seed_demo_data(db):
    if os.getenv("SEED_DEMO_DATA", "true").lower() == "false":
        return
    if db.query(models.Bill).first() or db.query(models.Savings).first():
        return  # never touch a database that already has data

    today = str(date.today())
    for b in DEMO_BILLS:
        db.add(models.Bill(balance_history=[], **b))
    for s in DEMO_SAVINGS:
        db.add(models.Savings(balance_date=today, balance_history=[], **s))
    for i in DEMO_INCOMES:
        db.add(models.Income(**i))
    db.commit()
