# Finance Tracker: Gemma code rules

1. Write Python 3.14 and Django 5.2. Use pytest 9 for tests.
2. Add no new dependencies. Use only the standard library, Django, webauthn, psycopg and streamlit.
3. Use snake_case for modules, functions and variables, PascalCase for classes and UPPER_CASE for constants.
4. Indent with 4 spaces (2 in YAML, JSON and shell). Use LF line endings and end every file with a newline.
5. Start each module with a one-line English `"""docstring"""` that states its scope. Write comments in English and only for the why.
6. Write user-facing text (form labels, validation messages, templates) in Turkish. Keep internal error messages and code identifiers in English.
7. Never use `float` for money or quantities. Use `Decimal` and integer minor units (`int`). Reject excess digits instead of rounding.
8. Take time as an injected `clock=utc_now` keyword argument. Do not call `datetime.now()` inside business rules.
9. In services, call `require_owner(owner)` first. Scope every query to that owner. Wrap writes in `transaction.atomic()`.
10. Keep views and templates thin. Put validation in rule modules such as `account_rules.py` and ORM writes in `services.py`.
11. Templates extend `'prototype/base.html'`. Use only the vendored Tabler and Chart.js under `static/vendor`, never a CDN.
12. Write tests as plain pytest functions with no `TestCase` classes. Use sentence-like names such as `test_replay_and_key_conflict`.
13. Use `@pytest.mark.parametrize` for input tables and `pytest.raises(ValueError, match=...)` for rejections.
14. In Django tests, use the `run_django` and `migrated_prototype` fixtures and pass the scenario as a script string: `run_django(SETUP + r'''...''')`.
15. Use only synthetic test data (`owner@example.invalid`, `secrets.token_urlsafe`), with no real credentials or personal data.
