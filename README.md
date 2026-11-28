# Finance Tracker

Finance Tracker is an invite-only, self-hosted savings, wealth, and investment portfolio tracker in development. The approved MVP centers on manually maintained balances and holdings, simple savings movements, valuation history, account-linked goals, optional estimates, and private monthly reports.

## Available today

- The owner-accepted M-009 Django prototype runs locally with synthetic data. Use its Turkish interface to sign in, create an owned USD savings account with an opening balance, see account cards and a dashboard subtotal, and sign out. Private SQLite preserves these openings between local restarts.
- TASK-022B adds separate development and release configuration. The release configuration selects PostgreSQL. A PostgreSQL driver, release infrastructure, and system verification remain later work.
- The historical TASK-001 Streamlit launcher remains available as a local configuration shell.

Use both runtimes on loopback with synthetic data. Real users and sensitive data require the full release gate, including authentication and authorization, Admin MFA, privacy, PostgreSQL integrity, recovery, and deployment verification. See the [M-009 closure](docs/testing/M-009_CLOSURE.md) and [configuration review](docs/testing/TASK-022B_REVIEW.md).

## Run locally

Use Linux, Python 3.14.x, `venv`, and pip. The [setup guide](docs/SETUP.md) covers dependency installation, a private synthetic database, and the development login. After setup, start Django with `python -m finance_tracker.django_app` and open `http://127.0.0.1:8000`.

Sign in with the locally provisioned synthetic user. Open **Hesaplar → Birikim hesabı oluştur**, enter a synthetic name and USD amount such as `1000.00`, then visit **Genel Bakış** to see the subtotal.

## Repository map

| Path | Purpose |
|---|---|
| `src/finance_tracker/` | Python package and historical Streamlit configuration shell |
| `src/finance_tracker/django_app/` | Server-rendered Django prototype, identity, services, and ORM |
| `tests/` | pytest checks for both runtimes |
| `docs/` | Decisions, requirements, design, planning, and evidence |

The approved target is a Django modular monolith with PostgreSQL on Raspberry Pi 5 (8 GB), CasaOS, Docker Compose, and Cloudflare Tunnel with HTTPS. The host and deployment remain unverified. See [current architecture](docs/design/CURRENT_ARCHITECTURE.md) and the [documentation index](docs/README.md).

See [contributing](CONTRIBUTING.md) for task preparation and review, and [security](SECURITY.md) for reporting and data handling.
