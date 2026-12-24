"""TASK-025B: installed wheels must carry every template and static file."""

from pathlib import Path
import re
import subprocess
import tomllib

import pytest


def test_package_data_covers_every_template_and_static_file():
    root = Path(__file__).resolve().parents[2]
    app = root / "src/finance_tracker/django_app"
    project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
    globs = project["tool"]["setuptools"]["package-data"]["finance_tracker.django_app"]
    packaged = {path for pattern in globs for path in app.glob(pattern)}
    present = {path for name in ("templates", "static") for path in (app / name).rglob("*") if path.is_file()}
    assert not sorted(str(path.relative_to(app)) for path in present - packaged)


def test_vendored_libraries_ship_their_licenses():
    static = Path(__file__).resolve().parents[2] / "src/finance_tracker/django_app/static/vendor"
    for library, asset, license_file in (("tabler", "tabler.min.css", "LICENSE"), ("chartjs", "chart.umd.min.js", "LICENSE.md")):
        assert (static / library / asset).is_file()
        assert "MIT" in (static / library / license_file).read_text(encoding="utf-8"), library


def test_no_database_backup_key_or_private_file_is_tracked():
    root = Path(__file__).resolve().parents[2]
    if not (root / ".git").exists():
        pytest.skip("no Git checkout, as in the test image; the CI test job runs this")
    listed = subprocess.run(["git", "ls-files", "-z"], cwd=root, capture_output=True, check=True).stdout
    tracked = [name for name in listed.decode().split("\0") if name]
    assert "pyproject.toml" in tracked
    private = re.compile(
        r"(^|/)(\.env(?!\.example$)[^/]*|secrets\.toml|id_(rsa|ed25519)[^/]*|(data|exports|backups)/.*)$"
        r"|\.(sqlite3?|db|dump|sql|bak|backup|gpg|pgp|asc|pem|key|p12|pfx|csv|zip|tar|t?gz|log)([-.][^/]*)?$", re.IGNORECASE)
    assert not [name for name in tracked if private.search(name)]
    # Also under a harmless name: SQLite, pg_dump, GPG text, private keys and archives show themselves in the first bytes.
    magic = (b"SQLite format 3\0", b"PGDMP", b"-----BEGIN PGP", b"PK\x03\x04", b"\x1f\x8b")
    for name in tracked:
        path = root / name
        content = path.read_bytes() if path.is_file() else b""
        assert not content.startswith(magic) and not re.match(rb"-----BEGIN [A-Z ]*PRIVATE KEY", content), name
