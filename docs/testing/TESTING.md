# Testing Finance Tracker

Use the [local setup guide](../SETUP.md) to prepare a locked Linux/Python 3.14 environment. Use the [test plan](TEST_PLAN.md) and [RTM](../requirements/RTM.md) to select checks based on the affected requirements and acceptance criteria.

## Test organization

| Path | Coverage and isolation |
|---|---|
| [tests/](../../tests/) | Streamlit configuration validation, UI checks using AppTest, and actual loopback startup. The shared fixture supplies synthetic configuration. |
| [tests/django/](../../tests/django/) | Django shell, authentication, provisioning, owned accounts, startup/restart, and release configuration. Child interpreters isolate settings and use private temporary SQLite where required. |

Live startup and restart tests need local socket permission. The Streamlit listener check relies on Linux `/proc/net/tcp`. Tests use synthetic identities, values, and file paths. Keep provider credentials and personal data out of fixtures.

## Commands

From the repository root with the configured environment active:

~~~bash
python -m pytest -q
python -m pytest -q tests/django
python -m pytest -q tests/django/test_accounts.py
python -m pytest -q tests/django/test_release_configuration.py
python -m pytest -q tests/test_configuration.py tests/test_app.py tests/test_startup.py
python -m pip check
git diff --check
~~~

Use a focused invocation for the affected behavior and the complete suite when broader regression evidence is needed. With prototype settings and a private synthetic database path configured, Django also supports:

~~~bash
python -m django check
python -m django makemigrations --check --dry-run
~~~

Migrate only the intended isolated synthetic database when verification requires migrations. For package or asset changes, use a disposable source copy with the pinned build backend and run `python -m pip wheel --no-build-isolation --no-deps --no-index --wheel-dir "$wheel_dir" .`, where `wheel_dir` points to a private temporary output directory.

pytest settings are in [pyproject.toml](../../pyproject.toml). The repository currently defines no shared lint or format command. Follow the checked-in file conventions.

## Regression and review evidence

- Verify affected exact amounts, validation, owner boundaries, rollback, replay, history, and privacy using explicit dates and synthetic fixtures as applicable.
- For documentation-only work, verify paths, links, command syntax and applicability, policy consistency, and sensitive-data hygiene. Select application tests when a runtime claim needs fresh evidence.
- Record the revision, command, environment, outcome, covered criteria, and omitted checks with reasons. Distinguish automated tests, manual verification, document checks, and owner acceptance.
- Treat the [M-009 closure](M-009_CLOSURE.md) and [TASK-022B review](TASK-022B_REVIEW.md) as historical evidence for their recorded revisions. The TASK-001 58-pass record and the recorded M-009 and TASK-022B regressions are separate results.

Release configuration tests exercise validated inputs and selected settings behavior. The project lock lacks a PostgreSQL driver. PostgreSQL integrity and concurrency, production identity and MFA, recovery, Pi compatibility, deployment, and end-to-end release acceptance need their own evidence. CI belongs to [TASK-023](../planning/BACKLOG.md); the [workflow](../../.github/workflows/ci.yml) runs the locked install, pytest, and Django checks with synthetic data and no secrets or deployment. The [ARM64 workflow](../../.github/workflows/arm64.yml) runs the same checks inside the [test image](../../docker/test.Dockerfile) on a native ARM64 runner ([TASK-035](../planning/BACKLOG.md)). See the [Charter](../CHARTER.md) for the real-user and sensitive-data gate.
