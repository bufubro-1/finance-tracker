# Finance Tracker local development setup

Use a reviewed checkout on Linux with Python 3.14.x, `venv`, and pip under DEC-017. The [version file](../.python-version) records the initial 3.14.8 target. Keep both runtime paths on loopback with synthetic data. See the [Decision Log](DECISION_LOG.md), [M-009 closure](testing/M-009_CLOSURE.md), and [security policy](../SECURITY.md).

## Install dependencies

From the repository root in Bash:

~~~bash
python3.14 --version
python3.14 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock
python -m pip install --no-build-isolation --no-deps -e '.[dev]'
python -m pip check
~~~

Fish uses `source .venv/bin/activate.fish`. The install commands are otherwise the same. Initial dependency download needs network access. Local operation and tests need no provider accounts.

[pyproject.toml](../pyproject.toml) declares direct requirements, developer extras, and the setuptools build backend. [requirements.lock](../requirements.lock) pins the Linux/Python 3.14 dependencies and tools. Resolve approved dependency changes in a fresh environment, review direct and transitive changes, regenerate the pins, and rerun relevant checks. Report compatibility failures against the approved Python range. Pi ARM64, Python and driver packages, host OS, images, Compose, and storage compatibility remain under TASK-024. TASK-020 covers separately authorized deployment and recovery rehearsal.

### PostgreSQL tests

`tests/postgres` needs a real PostgreSQL 17 and creates and drops its own disposable databases (the role needs CREATEDB). Example with a throwaway container on loopback:

```bash
PW="$(python -c 'import secrets; print(secrets.token_urlsafe(24))')"  # throwaway; never reuse a real password
docker run -d --rm --name finance-tracker-pg -e POSTGRES_PASSWORD="$PW" -p 127.0.0.1:55432:5432 --tmpfs /var/lib/postgresql/data postgres:17
export FINANCE_TRACKER_TEST_POSTGRES_HOST=127.0.0.1 FINANCE_TRACKER_TEST_POSTGRES_PORT=55432 \
  FINANCE_TRACKER_TEST_POSTGRES_USER=postgres FINANCE_TRACKER_TEST_POSTGRES_PASSWORD="$PW"
python -m pytest tests/postgres
```

The recovery tests also need `gpg` and PostgreSQL 17 `pg_dump` and `pg_restore` on `PATH`. Without these variables or tools the tests skip with a reason. `FINANCE_TRACKER_REQUIRE_POSTGRES=1` makes a missing tool or an unreachable database a failure (CI sets it). Never point them at a database you care about.

`python tests/postgres/measure_workload.py` measures the response times of TC-042 with the same variables. It takes about four minutes, accepts only a loopback server that holds nothing but test databases, and creates and drops its own.

### Container checks

The test image runs the CI checks inside a container (TASK-035, DEC-035). It is not the release image. From the repository root:

~~~bash
docker build -f docker/test.Dockerfile -t finance-tracker-test:local .
docker run --rm --network none finance-tracker-test:local
~~~

The build context is an allowlist in [.dockerignore](../.dockerignore), so only the listed paths enter it, without `.git`, local `.env*` files or databases. The hosted runner shows aarch64 compatibility, not Pi 5 runtime compatibility (4K pages and a newer CPU). The hosted [ARM64 workflow](../.github/workflows/arm64.yml) runs the same image on a native ARM64 runner. To run the ARM64 variant on an x86 host, the owner first registers QEMU emulation, a privileged host change (`docker run --privileged --rm tonistiigi/binfmt:<reviewed version tag or digest> --install arm64`; pin the image before running it), then adds `--platform linux/arm64` to both commands. Emulated runs are much slower.

## Django prototype

Use a fresh shell or ensure the signing key and its `_FILE` alternative are mutually exclusive. Run the following in Bash from the reviewed checkout with its environment active:

~~~bash
umask 077
if [ ! -d data ]; then install -d -m 700 data; fi
export FINANCE_TRACKER_PROTOTYPE_DATABASE_PATH="$PWD/data/prototype.sqlite3"
export FINANCE_TRACKER_DJANGO_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_urlsafe(64))')"
export DJANGO_SETTINGS_MODULE=finance_tracker.django_app.settings
python -m django check
python -m django migrate --noinput
python -m django provision_prototype_user
python -m finance_tracker.django_app
~~~

`migrate` creates or upgrades the configured synthetic SQLite schema. Verify the target path before running it. Keep its parent owned by the process user with mode `0700` and its database private, normally `0600`. Use a separate file from the Streamlit configuration path. The default local data paths are ignored by Git. Keep the key private and out of command arguments and logs.

Provisioning prompts for a development-only password twice using hidden input and creates the ordinary `sample@example.invalid` identity. It leaves an existing identity and password intact. It requires the prototype settings module, SQLite, and explicit migrations. Run provisioning on first setup, then use the existing synthetic identity.

Open `http://127.0.0.1:8000`; use `http://localhost:8000` for anything involving the Admin (see below). The launcher forces loopback and development settings, accepts an optional `--port`, and does not run migrations or provision users. Use Ctrl+C to stop it. On later starts, reuse the database path and activate the environment. Reuse the same signing key to retain sessions across restarts.

Prices are entered by hand unless you set `FINANCE_TRACKER_PRICE_PROVIDER=frankfurter` before starting. Opening a page then fetches reference prices of the held currencies and gold at most every 30 minutes. The request carries only currency codes and dates ([DEC-052](DECISION_LOG.md#dec-052-fetched-prices-in-the-mvp)).

Automatic monthly reports need a second command, which makes every report that is due and then ends. In a new terminal, activate the environment and export the same variables first:

~~~bash
python -m django run_scheduled_jobs
~~~

A User turns the schedule on under **Raporlar**. Start the command every few minutes, for example from a host timer; nothing in the application starts it, and the timer of the server comes with TASK-020. Running it again or twice at once makes no second report. After a longer stop it makes only the latest missed report ([DEC-056](DECISION_LOG.md#dec-056-report-schedule-reminder-email-and-system-verification)). It prints counts only. An unexpected error gives a non-zero exit code; the other Users still get their reports, and the next run retries.

After the reports the same command sends the reminder emails that are due. This is off: `REMINDER_EMAIL_FROM` in `settings_common.py` is blank and no mail server is configured. The provider and the sender are chosen before TASK-020 (OQ-009). A failed or unclear email does not make the command fail; Raporlar and the Admin health page show it.

Invite-only membership uses three operator commands, run in a shell with the same environment, including `DJANGO_SETTINGS_MODULE`:

~~~bash
python -m django issue_invitation member@example.invalid
python -m django revoke_invitation member@example.invalid
python -m django suspend_user member@example.invalid
~~~

Issuing is development-only for now: `issue_invitation` refuses any other settings module, and release invitations stay closed until mail delivery to the invited address exists (DEC-032). It prints the invitation path once; open it under `http://127.0.0.1:8000`. The path is a bearer secret: hand it only to the intended person, keep it out of retained scrollback and logs, and never redirect or pipe it to a file. Issuing again revokes the earlier unused invitation. `suspend_user` deactivates the member and deletes their sessions; there is no reactivation command. Password reset mail is not delivered: the email backend is dummy.

### Application Admin and its security key

The Admin is a separate identity that signs in with a password and a WebAuthn security key or passkey ([DEC-034](DECISION_LOG.md#dec-034-admin-mfa-with-webauthn)). A password alone signs nobody in. Open every Admin page at `http://localhost:8000`, not `127.0.0.1`: a WebAuthn relying-party ID cannot be an IP address. The prototype expects port 8000, so `--port` breaks key operations. A database created before TASK-027 needs `python -m django migrate --noinput` first.

~~~bash
python -m django create_admin admin@example.invalid       # first setup; works once
python -m django reset_admin_mfa admin@example.invalid    # lost key, or an Admin created before TASK-027
~~~

1. Either command prints a single-use enrollment code, valid for 15 minutes. Keep it out of retained scrollback and logs, and never redirect or pipe it to a file.
2. Open `http://localhost:8000/login/anahtar-kaydi/`, enter the Admin email, password and code, then register the key.
3. Sign in at `http://localhost:8000/login/` and confirm with the key. This opens `/yonetim/` (members, suspension, pending-invitation revocation, system status and keys); only ordinary members can be reactivated there.
4. Under **Anahtarlar**, add a second key as a backup. This is recommended, not required. Adding or removing a key needs a key confirmation from the last five minutes, and the last key cannot be removed there. Removing a key ends every session that signed in with it, including your own.

If a code expires, run `reset_admin_mfa` again. There are no backup codes. `reset_admin_mfa` removes every Admin key, ends every Admin session and prints a new code; it grants no financial access. Until reset mail exists, the host operator recovers a lost password with `python -m django changepassword admin@example.invalid`, typing the address in lowercase in an interactive terminal. That does not remove or bypass the key.

After signing in, open **Hesaplar → Hesap oluştur**, enter a synthetic account name, choose **USD**, and enter an amount such as `1000.00`. **Ana ekran** shows the subtotal of saved openings. **Koyu tema** toggles a browser-local display preference. The opening is a starting position and produces no savings movement.

The prototype accepts nonnegative USD amounts with up to two fractional places and stores exact integer minor units. Use a decimal point without commas or exponent notation. Names are normalized and unique per owner. Treat this SQLite store as disposable development data. It MUST NOT contain real identities or records or serve as a production migration source.

## Historical Streamlit shell

The historical entry point displays validated local configuration. It does not open or create a financial database. Both provider integrations remain disabled even if integration inputs are supplied. For a synthetic run in Bash after activating the environment:

~~~bash
umask 077
if [ ! -d data ]; then install -d -m 700 data; fi
FINANCE_TRACKER_REPORTING_CURRENCY=USD \
FINANCE_TRACKER_MINOR_UNIT_SCALE=2 \
FINANCE_TRACKER_DATABASE_PATH="$PWD/data/finance_tracker.sqlite3" \
FINANCE_TRACKER_GEMINI_ENABLED=false \
FINANCE_TRACKER_TELEGRAM_ENABLED=false \
python -m finance_tracker
~~~

Open `http://127.0.0.1:8501` unless you configured another Streamlit port, and stop with Ctrl+C. The preferred launcher forces loopback, enables CORS and XSRF protection, and disables telemetry.

For Fish, activate the environment with `source .venv/bin/activate.fish` and use:

~~~fish
umask 077
if not test -d data
    install -d -m 700 data
end
begin
    set -lx FINANCE_TRACKER_REPORTING_CURRENCY USD
    set -lx FINANCE_TRACKER_MINOR_UNIT_SCALE 2
    set -lx FINANCE_TRACKER_DATABASE_PATH "$PWD/data/finance_tracker.sqlite3"
    set -lx FINANCE_TRACKER_GEMINI_ENABLED false
    set -lx FINANCE_TRACKER_TELEGRAM_ENABLED false
    python -m finance_tracker
end
~~~

The explicit supported currency/scale pairs are EUR/2, GBP/2, JPY/0, KWD/3, TRY/2, and USD/2. The database parent must be owner-owned and private. Existing files must be private, regular, and accessible to the owner. Use local storage outside synced or shared directories.

The application reads process environment variables. It does not load `.env` automatically. If you maintain a `.env`, use the nonsecret [.env.example](../.env.example) as a reference, keep the file mode `0600`, and preserve existing content. In Bash, load only your own trusted shell-compatible file with `set -a`, `source .env`, then `set +a`. In Fish, use the scoped variables above.

Earlier LAN and trusted-device guidance belongs to the historical TASK-001 scope. See superseded DEC-004 and `git show 5052b5b:docs/SETUP.md`. Keep both current local runtimes on loopback with synthetic data.

## Release configuration contract

TASK-022B implements explicit release selection through `DJANGO_SETTINGS_MODULE=finance_tracker.django_app.settings_release`. The `FINANCE_TRACKER_RELEASE_` inputs are independent of prototype keys, SQLite paths, and TASK-001 variables. Importing settings does not create directories, migrate a schema, open a database, or activate a provider. The lock currently has no PostgreSQL driver. Release initialization, system checks, startup, and deployment remain gated.

| Suffix after `FINANCE_TRACKER_RELEASE_` | Input |
|---|---|
| `SECRET_KEY` or `SECRET_KEY_FILE` | Required independent signing key. At least 50 characters after trimming whitespace and five distinct characters. Exclude line breaks and the `django-insecure-` prefix. Generate it privately. |
| `ALLOWED_HOSTS` | Required comma-separated exact lowercase hosts or IP literals. Bracket IPv6. Exclude schemes, ports, wildcards, and suffix rules. |
| `CSRF_TRUSTED_ORIGINS` | Required comma-separated exact HTTPS origins matching allowed hosts. An explicit port is allowed. Exclude paths, queries, fragments, credentials, and wildcards. |
| `WEBAUTHN_ORIGIN` | Required. The one HTTPS origin where the Admin uses a key, and the address of the link in the reminder email; it must be one of `CSRF_TRUSTED_ORIGINS`. Never derived from the request. |
| `WEBAUTHN_RP_ID` | Required domain name equal to the WebAuthn origin's host or a parent of it, never an IP address. Registered keys are bound to it; changing it requires `reset_admin_mfa` and new enrollment. |
| `DB_NAME`, `DB_USER` | Required ASCII identifiers, up to 63 characters. Start with a letter or underscore, then use letters, digits, or underscores. Review limited runtime privileges during release preparation. |
| `DB_PASSWORD` or `DB_PASSWORD_FILE` | Required nonblank password without NUL or line breaks. |
| `DB_HOST` | Required exact host or IP for the later reviewed private service. Validate network isolation separately. |
| `DB_PORT` | Integer from 1 to 65535. Defaults to 5432. |
| `STATIC_ROOT` | Required dedicated absolute directory for public static assets. Exclude the filesystem root and parent traversal. Keep it separate from secrets and private records. The settings do not create or serve it. |
| `TRUST_PROXY_HTTPS` | Exactly `true` or `false`, default `false`. Enable only after TASK-020 verifies the private proxy boundary and `X-Forwarded-Proto` handling. |
| `PRICE_PROVIDER` | Empty, the default, keeps fetched prices off; `frankfurter` turns them on. The server then needs outbound HTTPS to `api.frankfurter.dev`. No key is used. |

`FINANCE_TRACKER_DJANGO_SECRET_KEY_FILE` is the development alternative to the inline signing key. A value and its `_FILE` alternative are mutually exclusive, even if one is blank. Secret files are readable, owner-owned regular UTF-8 files of at most 4096 bytes, inaccessible to group and other users. Modes `0600` and `0400` are supported. Symlinks and special files are rejected. One terminal LF or CRLF is stripped. Protect parent directories as well.

Both settings modes keep `DEBUG=False` and configure Turkish messages, CSRF middleware, HttpOnly sessions, SameSite=Lax, and frame and content-type protections. Release adds secure cookies and HTTPS redirection, disables forwarded-host trust, and leaves HSTS disabled pending the reviewed deployment. The application console logger emits fixed level and HTTP-status metadata without request content, environment values, SQL, or exception text. Configuration errors identify the input and fixed guidance without revealing its value or secret-file path. Production server, proxy, and host logging require their own review. See the [configuration code](../src/finance_tracker/django_app/configuration.py) and [TASK-022B review](testing/TASK-022B_REVIEW.md).

## A User's own records as CSV

**Profil > Verilerinizi indirin** gives a User one `finance-tracker-YYYY-MM-DD.zip` with a CSV file per record type. It is not a backup: it cannot be restored and it is not encrypted. The backup of the next section stays an operator command that no page offers.

- The files are UTF-8 with a byte-order mark, separated by commas, with a decimal point and no thousands separator. Times are ISO 8601 in UTC, except `saat` in `rapor_zamanlama.csv`, which is the local time of the schedule. An empty cell means unknown or not applicable, never zero.
- `durum` tells current rows from replaced (`eski_surum`) and undone (`geri_alindi`) ones; the results of recurring flows keep the stored codes `posted`, `failed` and `undone`, and `zamanlanmis_isler.csv` keeps `done` and `failed` for reports and `sending`, `sent`, `failed` and `uncertain` for reminders. A balance is the state on its date, so balances of different dates must not be added up.
- The lines in `gecmis_satirlari.csv` have no state of their own: `nokta_id` leads to the point in `gecmis_noktalari.csv`.
- `islem_id` and `geri_alma_islem_id` only join the rows of one submission. The other `_id` columns point to the `id` of the matching file.
- Text that a spreadsheet could run as a formula gets an added `'` at that place: at the start, or after a semicolon or a line break inside the text.
- In Excel, import through the Data tab and choose text columns. A double click can turn `12.05` into a date.
- `raporlar.csv` holds every saved report. Its `icerik` column is the stored content as JSON, in which names ending in `_minor` are whole minor units: with two decimals, `10005` means 100.05. All other files hold plain decimal amounts.
- `aralik_onaylari.csv` lists every confirmation given. Whether one still counts after later corrections is shown on the Geçmiş page.
- A download first posts the recurring flows that are due. It makes no price request and saves no history point. When the database is busy the page says so and no file is sent.

## PostgreSQL backup and restore

Host operators back up and restore the whole PostgreSQL database with two management commands (TASK-007A). There is no web route, and the application Admin has no access to them. Use synthetic data until M-007 is accepted.

Requirements:

- PostgreSQL 17, with `pg_dump` and `pg_restore` of the same major version and GnuPG 2.4 on `PATH`.
- The release environment described above, with a database role that owns the live database, has `CREATEDB` and can connect to the `postgres` maintenance database. If the live database has `ALTER DATABASE ... SET` or `ALTER ROLE ... IN DATABASE ... SET` values that this role may not set itself, backups work, but restoring needs a role that may.
- `FINANCE_TRACKER_BACKUP_PASSPHRASE` or `FINANCE_TRACKER_BACKUP_PASSPHRASE_FILE`: at least 20 characters, under the secret-file rules above. Store a copy away from this device. A lost passphrase makes every backup made with it unusable.
- Free space for one extra copy of the database during a backup, and two during a restore.

### Back up

~~~bash
install -d -m 700 /path/to/backups
python -m django backup_database /path/to/backups
~~~

The directory must exist, belong to you and be closed to group and others. The application may keep running. The command writes `finance-tracker-<UTC time>.dump.gpg` and a `.json` manifest with row counts and checksums, but only after it has restored the new backup into a temporary database. It checks that the restore finishes without errors and compares the rows of every table and the applied migrations. It does not compare anything else, such as sequences or triggers. Keep the two files together. Existing files are never overwritten.

Scheduling, copying to another device and deleting old backups are not automated. Until you copy both files off this device, a lost disk also loses the backup. PostgreSQL roles and their passwords, the passphrase and the application's own configuration are not in the backup.

### Validate and restore

~~~bash
python -m django restore_database /path/to/backups/FILE.dump.gpg
~~~

Without `--confirm` this only restores into a temporary database, makes the same comparison and removes it. A file that is not encrypted with the passphrase is refused before any database is created. A backup whose migrations differ from the installed application version is refused. Use the application version that made it.

To replace the live database, first stop the application, the timer of `run_scheduled_jobs` and every other client, then run:

~~~bash
install -d -m 700 /path/to/safety
python -m django restore_database /path/to/backups/FILE.dump.gpg --safety-directory /path/to/safety --confirm LIVE_DB_NAME
~~~

The command refuses to continue while another session is connected or if live data changes meanwhile. The application keeps no idle connection, so a running application is not always detected: stop it yourself. The command makes a verified safety backup of the live database, then swaps the two databases in one transaction. Changes made after the backup was taken are not in the restored database.

If a step before the swap fails, the live database keeps its name and data. After the swap the command compares the previous database with the safety backup. If a late write is found, it swaps back and reports that live data changed. In rare cases, such as a lost connection or a client that already uses the restored database, it cannot finish this. The error message then says which database holds which data, or that the outcome is unknown. Before you start the application, list the databases and follow that message.

After a restore every session has ended, and Admin enrollment codes and open invitations are void. Recurring flows continue and post each missed due date once. Automatic reports are paused for every User, and **Raporlar** says so.

Passwords, suspensions and Admin security keys are those of the time of the backup. Later changes to them are lost, so an old password, a suspended member or a removed key works again. Before you allow members back:

1. With the application still stopped, repeat every later suspension: `python -m django suspend_user member@example.invalid`. If an Admin key was lost, removed or replaced since the backup, also run `python -m django reset_admin_mfa admin@example.invalid` now, so that the old key stops working.
2. For every password changed since the backup, above all one that became known to someone else, set a new random temporary password with `python -m django changepassword member@example.invalid` and hand it over safely. The member's own later password cannot be recovered. The application has no page to change a password, and reset mail is not delivered yet, so the temporary one stays in use until you set another.
3. Start the application, but keep members out.
4. If you reset an Admin key in step 1, run the same command again for a fresh code and enroll a key at once at `/login/anahtar-kaydi/`. The code is valid for 15 minutes. The reset removes all Admin keys.
5. Check the figures, end the pause of the automatic reports with `python -m django run_scheduled_jobs --resume`, then let members back in. A report that fell due before that moment is not made; the User can still make the one of the previous month by hand.

On a new server, create the roles and an empty live database with the same names first, then restore as above.

### Undo

The restore keeps the previous database and prints its name. With the application stopped:

~~~bash
python -m django restore_database --undo PREVIOUS_DB --confirm LIVE_DB_NAME
~~~

Changes made since the restore are not carried over. They stay in the database that the command keeps as `<live>_undone_<UTC time>`. Undo ends the sessions, enrollment codes and open invitations of the previous database and pauses its automatic reports too, even if the swap then fails.

After an undo, passwords, suspensions and Admin security keys are those from just before the restore. Repeat the steps above for every change made since the restore.

Kept databases use disk space and hold full financial data. Drop them yourself once you no longer need them.

If the machine or the command is killed partway, a database named `<live>_candidate_<UTC time>` or `<live>_scratch_<UTC time>` or a `.partial` file can remain. A `_scratch_` database and a `.partial` file can be deleted. Always look into a `_candidate_` database before you delete it: it may have been live for a moment and hold writes from then. If a restore was killed and a `<live>_before_<UTC time>` database of that time exists while its `_candidate_` database is gone, the backup is already live, but late writes may not have been checked.

For regression commands, prerequisites, and evidence limits, use the [testing guide](testing/TESTING.md).
