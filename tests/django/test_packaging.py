"""TASK-025B: installed wheels must carry every template and static file."""

from pathlib import Path
import tomllib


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
