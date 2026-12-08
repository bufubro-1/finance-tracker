# TASK-027 — Required Admin MFA (WebAuthn) review

Status: **Implemented; independent review accepted `640d427` with no blocking or important findings. On 2026-12-08 the owner accepted the task and approved integration into `main` as `v0.7.0`; hosted CI and the ARM64 container run passed at `6fe7d06`.**

## Authorization and baseline

- Task: TASK-027 — Required Admin MFA; executable Must leaf.
- The owner authorized implementation and delegation on 2026-12-08 under [DEC-034](../DECISION_LOG.md#dec-034-admin-mfa-with-webauthn), as relayed by the orchestrator session, which also relayed the reviewer's pre-review requirements. The implementer did not stage, commit or push.
- Baseline: `9ddf859`. Branch `feat/TASK-027-admin-mfa`, worktree `/tmp/finance-tracker-task-027`.
- The BACKLOG status line and the project version belong to the orchestrator.

## Changes

- Admin sign-in: a correct password stores only user id, session auth hash and a five-minute expiry, in a rotated session. `login()` runs only after a key assertion. A password change, suspension or expiry voids the pending login.
- An Admin without a key and any superuser get the generic invalid-login message.
- Enrollment at `/login/anahtar-kaydi/` takes email, password and a single-use code (128-bit random, SHA-256 digest stored, constant-time comparison, 15 minutes). The code is consumed by a conditional delete in the transaction that stores the key. Success redirects to sign-in; it does not sign in.
- Challenges live in the session, one key per ceremony (login, enrollment, add, step-up), expire after five minutes and are removed before verification.
- A key must belong to the pending user. The signature counter must advance unless both stored and reported values are zero.
- `/yonetim/anahtarlar/`: list, add and remove keys. Add and remove need a key use within five minutes, which a fresh sign-in satisfies. The last key cannot be removed. Removing a key ends every session bound to it; removing the current session's own key signs out to the sign-in page.
- Every `/yonetim/` request requires a session that records a key which still exists. Sessions opened before this task are refused.
- `reset_admin_mfa` deletes the keys, decodes the session rows to delete every signed-in and pending session of that Admin, and issues a new code. The per-request key check covers a session created while a reset is running.
- `ADMIN_SURFACE_ENABLED` is removed; it existed only to keep release closed until this task.
- Release settings require `FINANCE_TRACKER_RELEASE_WEBAUTHN_RP_ID` and `_ORIGIN` and fail to load without them. System check `identity.E001` also rejects an unusable pair. `localhost` defaults exist only in the prototype settings.
- Browser code is one static file. The page posts the result with an ordinary CSRF-protected form, so there are no JSON endpoints or `fetch` calls.
- Throttles reuse the DEC-031 window: key attempts 5 per Admin and 30 per address; enrollment 5 per email and 30 per address.
- Migration `identity/0003_admin_webauthn`.

## Dependency

`webauthn==3.0.1` is a main dependency. Resolved additions, each with a wheel usable on CPython 3.14 `aarch64` (checked with `pip download --only-binary=:all:`):

| Package | Wheel |
|---|---|
| webauthn 3.0.1 | `py3-none-any` |
| cbor2 6.3.0 | `cp314-cp314-manylinux_2_28_aarch64` |
| cffi 2.1.1 | `cp314-cp314-manylinux2014_aarch64` |
| cryptography 51.0.1 | `cp311-abi3-manylinux2014_aarch64` |
| pyasn1 0.6.5, pyasn1_modules 0.4.2, pycparser 3.12, pyOpenSSL 26.5.1 | `py3-none-any` |

No build toolchain is needed. The image's C library must provide glibc 2.28 or later. The repository has no Dockerfile yet.

## Verification

| Check | Environment | Status | Outcome |
|---|---|---|---|
| Django tests before implementation | Local Linux x86_64, Python 3.14, fresh venv | EXPECTED FAILURE | 26 failed, 185 passed |
| Tests for the reviewer's pre-review requirements | Same | NOTED | Added before the implementation was written, but not run on their own beforehand. The tests for the password-reset and invitation sign-in paths cover existing behavior |
| First run after implementation | Same | FAILED, then fixed | A key attempt without a live challenge did not count toward the throttle (code fixed). Fake credential ids were not base64url, and IP-only release host cases had no usable relying party (tests fixed) |
| Locked install into a fresh venv, `pip check` | Same | PASSED | No broken requirements |
| `python -m pytest -q` | Same | PASSED | 271 passed |
| `django check`, `makemigrations --check --dry-run` | Prototype settings, temporary synthetic SQLite | PASSED | No issues; no changes |
| `django check` | Release settings, synthetic environment; `psycopg[binary]` added to a throwaway venv only | PASSED | No issues. Without the RP ID, settings fail to load |
| Browser run | Headless Chromium on `http://localhost:8000`, CDP virtual authenticator, synthetic Admin | PASSED | Code enrollment, key sign-in, second key, sign-in with the second key. The server log held no password or code |
| Own-key removal test before the fix | Same | EXPECTED FAILURE | The Admin was redirected to the key page and then refused with 403 instead of being signed out |
| `git diff --check`, including new files | Task worktree | PASSED | Clean |
| PostgreSQL concurrency | — | NOT RUN | |

## Limitations

- No physical security key, platform authenticator or password-manager passkey was tried.
- User verification stays at the library default (`preferred`, not required): the password is the other factor.
- SQLite ignores `select_for_update`. Two parallel requests replaying one assertion from a key that reports counter 0 are not serialized; both would need the same session cookie. PostgreSQL concurrency is untested.
- Requests were not served under real release settings (no PostgreSQL driver in the lock).
- Anyone who knows the Admin email can use up the enrollment throttle, and someone who knows the password can use up the key-attempt throttle, each for 15 minutes. `reset_admin_mfa` clears both, but they can be used up again. The limits stay because brute-force protection takes priority.
- Admin address verification for mail reset remains open (TASK-033).

## Review

- Independent review is required because authentication is security-critical.

### Red review

A separate session that did not write the change reviewed `640d427` and found no blockers and no important findings, as reported by the orchestrator session. Of its mutation checks M1–M14, each made tests fail except M10, which removed the redundant `cycle_key` call; no action was taken on M10.

| Finding | Disposition |
|---|---|
| N1 — the enrollment-throttle limitation said the password was needed | Limitation corrected; code unchanged |
| N2 — the passkey `user_name` is the Admin email, so a synced provider stores it | Accepted; no change |

- On 2026-12-08 the owner accepted the task and approved integration.
