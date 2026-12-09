# Family Finance Tracker

A self-hosted budgeting app for a two-income household. It tracks bills, paychecks, savings and debt in one place, and plans each pay period so you know what every check has to cover.

This is a public demo copy of an app I run on my own home server. Names, amounts and accounts are made up, and the app loads sample data on first start so you can click around right away.

I built it with AI coding agents (Claude Code). I wrote the feature requirements, broke the work into tasks, reviewed the generated code and tested each feature before adopting it.

## Features

- **Dashboard** — current and next pay cycle, income vs. bills, surplus carryover and due-soon alerts
- **Bills** — recurring bills (monthly, yearly, weekly, bi-weekly), credit cards and loans; mark paid and log actual amounts
- **Budget** — multi-cycle view for two paychecks on different schedules (bi-weekly and semi-monthly), with surplus rolled forward
- **Paycheck Plan** — a checklist of transfers between accounts for each paycheck
- **Monthly Bills** — list or calendar view of bills due each month
- **Income** — regular paychecks plus side income and one-time payments
- **Savings** — checking, savings, IRA and 401(k) accounts with balance history
- **Debt Tracker** — card and loan balances with utilization bars and history
- **Debt Freedom Plan** — avalanche payoff simulation with projected payoff dates, milestones, extra payments and lump sums
- **Savings Goals** — goals with progress bars and monthly contribution estimates
- **Annual Cash Flow** — 12-month projection of income vs. bills
- **Expenses** — weekly discretionary spending by category, budget vs. actual
- **Light / dark mode**

## Tech stack

| Layer | Tech |
|---|---|
| Backend | Python, FastAPI, SQLAlchemy |
| Database | PostgreSQL 16 |
| Frontend | Vanilla HTML, CSS and JavaScript (single file) |
| Deploy | Docker and Docker Compose |

## Run it

You need Docker Desktop (or Docker Engine with Compose).

```bash
git clone https://github.com/clw79/finance-tracker-demo.git
cd finance-tracker-demo
cp .env.example .env        # then set your own database password
docker compose up -d --build
```

Open http://localhost:8000.

The demo data loads only into an empty database. To start with a blank app instead, add `SEED_DEMO_DATA=false` to the `app` service's environment in `docker-compose.yml` before the first start.

## Project structure

```
finance-tracker-demo/
├── backend/
│   ├── main.py            # FastAPI routes (REST API + serves the frontend)
│   ├── models.py          # SQLAlchemy models
│   ├── database.py        # database connection
│   ├── seed.py            # sample data for the demo
│   ├── requirements.txt
│   └── Dockerfile
├── frontend/
│   └── index.html         # the whole UI
├── docker-compose.yml
└── .env.example
```

## How it fits together

The browser loads `index.html`, which calls the FastAPI endpoints under `/api/*`. FastAPI reads and writes PostgreSQL through SQLAlchemy. `GET /api/state` returns everything the page needs in one response; each change goes back through its own endpoint (for example `POST /api/bills` or `PUT /api/savings/{id}`). Docker Compose runs the app and the database as two containers, with the data kept in a named volume.
