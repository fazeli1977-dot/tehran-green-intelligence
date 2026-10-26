# -*- coding: utf-8 -*-
"""Tehran Green Intelligence — service layer (translation + shared helpers).

Kept intentionally small and safe: translate() falls back to the key itself
if a translation file or key is missing.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache

_BASE_DIR = os.path.dirname(os.path.abspath(__file__))

SUPPORTED_LANGS = ("fa", "en")


@lru_cache(maxsize=None)
def _load_lang(lang: str) -> dict:
    path = os.path.join(_BASE_DIR, f"{lang}.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def translate(lang: str, key: str, **kwargs) -> str:
    """Translate a key with optional format placeholders, safe fallback to key."""
    data = _load_lang(lang if lang in SUPPORTED_LANGS else "en")
    text = data.get(key)
    if text is None:
        text = _load_lang("en").get(key, key)
    if kwargs:
        try:
            return text.format(**kwargs)
        except Exception:
            return text
    return text


def is_rtl(lang: str) -> bool:
    return lang == "fa"
