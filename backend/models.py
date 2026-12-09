from sqlalchemy import Column, Integer, String, Numeric, Boolean, JSON, DateTime, Text
from sqlalchemy.sql import func
from database import Base


class Bill(Base):
    __tablename__ = "bills"

    id = Column(Integer, primary_key=True, autoincrement=True)
    company = Column(String(255), nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)
    frequency = Column(String(50), nullable=False)   # monthly | yearly | weekly | biweekly
    due_day = Column(Integer)                         # day of month (monthly) or day of period
    due_month = Column(Integer)                       # 0-indexed month (yearly only)
    start_date = Column(String(20))                   # YYYY-MM-DD (weekly/biweekly)
    bill_type = Column(String(50), nullable=False)    # cc | loan | bill
    owner = Column(String(100))
    account_number = Column(String(100))
    balance = Column(Numeric(10, 2))                  # current balance owed (cc/loan)
    previous_balance = Column(Numeric(10, 2))         # balance before last update (for delta)
    credit_limit = Column(Numeric(10, 2))             # cc only
    rate = Column(Numeric(5, 2))                      # APR %
    balance_history = Column(JSON, default=list)      # [{date, balance}, ...] rolling 10
    category = Column(String(50))                     # debt category: cc | loan | student | mortgage (null = guess from name)
    federal = Column(Boolean)                         # federal student loans
    sub_loans = Column(JSON)                          # grouped loans: [{name, balance, rate}] (balance/rate above = total / weighted avg)
    created_at = Column(DateTime, server_default=func.now())


class Savings(Base):
    __tablename__ = "savings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    type = Column(String(50), nullable=False)         # savings | checking | 401k | ira
    institution = Column(String(255))
    owner = Column(String(100))
    balance = Column(Numeric(10, 2), default=0)
    prev_balance = Column(Numeric(10, 2))             # balance before last update
    role = Column(String(30))                         # used for: bills | bills_savings | expense_savings | expenses | rainy_day (null = other)
    balance_date = Column(String(20))                 # YYYY-MM-DD the current balance was entered
    balance_history = Column(JSON, default=list)      # [{date, balance}, ...] previous check-ins, rolling 30
    created_at = Column(DateTime, server_default=func.now())


class Income(Base):
    __tablename__ = "incomes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(255), nullable=False)
    amount = Column(Numeric(10, 2), nullable=False)
    date = Column(String(20), nullable=False)         # YYYY-MM-DD (first/only occurrence)
    source = Column(String(100))                      # Alex | Jordan | Joint
    is_recurring = Column(Boolean, default=False)
    frequency = Column(String(50))                    # weekly | biweekly | monthly
    created_at = Column(DateTime, server_default=func.now())


class PaidStatus(Base):
    """Tracks paid/unpaid per bill per due date."""
    __tablename__ = "paid_status"

    bill_id = Column(Integer, primary_key=True)
    due_date = Column(String(20), primary_key=True)   # YYYY-MM-DD
    is_paid = Column(Boolean, default=False)


class PaycheckActual(Base):
    """Actual paycheck amounts entered by the user."""
    __tablename__ = "paycheck_actuals"

    pay_key = Column(String(100), primary_key=True)   # YYYY-MM-DD (Alex) | jordan-YYYY-MM-DD
    amount = Column(Numeric(10, 2), nullable=False)


class BillAmountActual(Base):
    """Actual amount entered for a bill in a specific period."""
    __tablename__ = "bill_amount_actuals"

    bill_id = Column(Integer, primary_key=True)
    due_date = Column(String(20), primary_key=True)   # YYYY-MM-DD
    amount = Column(Numeric(10, 2), nullable=False)


class IncomeActual(Base):
    """Actual amount received for an additional income on a specific date."""
    __tablename__ = "income_actuals"

    income_id = Column(Integer, primary_key=True)
    occurrence_date = Column(String(20), primary_key=True)  # YYYY-MM-DD
    amount = Column(Numeric(10, 2), nullable=False)


class Transfer(Base):
    """A planned money move from the Paycheck Plan that has been marked done."""
    __tablename__ = "transfers"

    key = Column(String(100), primary_key=True)       # e.g. fri-2026-10-09, dep-2026-10-05, bsv-…, dbt-…
    amount = Column(Numeric(10, 2), nullable=False)
    done_date = Column(String(20))


class Expense(Base):
    """Optional purchase log for the weekly Expenses budget."""
    __tablename__ = "expenses"

    id = Column(Integer, primary_key=True, autoincrement=True)
    date = Column(String(20), nullable=False)         # YYYY-MM-DD
    amount = Column(Numeric(10, 2), nullable=False)
    category = Column(String(50))
    note = Column(String(255))
    adjusted = Column(Boolean)                        # True if this entry changed the Expenses account balance


class AppSetting(Base):
    """Key-value store for app-wide settings (e.g. focusDebtId)."""
    __tablename__ = "app_settings"

    key = Column(String(100), primary_key=True)
    value = Column(Text)
