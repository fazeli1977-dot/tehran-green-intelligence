from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

EXPECTED_DIRECTORIES = (
    "config",
    "data/raw",
    "data/processed",
    "data/sample",
    "i18n",
    "ui",
    "views",
    "tests",
    "src/data",
    "src/gis",
    "src/satellite",
    "src/climate",
    "src/vegetation",
    "src/heat",
    "src/recommendations",
    "src/scenarios",
    "src/validation",
)


def test_expected_directories_exist():
    missing = [d for d in EXPECTED_DIRECTORIES if not (ROOT / d).is_dir()]
    assert not missing, missing


def test_footer_email_is_single_source():
    from config.constants import DEVELOPER_EMAIL

    assert DEVELOPER_EMAIL == "alirezafazeli@live.con"
