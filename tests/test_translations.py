from config.constants import SUPPORTED_LANGUAGES
from i18n.service import load_messages, translate


def test_languages_have_identical_keys():
    fa = set(load_messages("fa"))
    en = set(load_messages("en"))
    assert fa == en, sorted(fa ^ en)


def test_no_empty_translations():
    for language in SUPPORTED_LANGUAGES:
        empty = [k for k, v in load_messages(language).items() if not v.strip()]
        assert not empty, (language, empty)


def test_translate_rejects_unknown_key():
    import pytest

    with pytest.raises(KeyError, match="Missing translation"):
        translate("en", "__missing__")


def test_language_selector_label_is_translated():
    assert translate("fa", "language_label") == "زبان"
    assert translate("en", "language_label") == "Language"
