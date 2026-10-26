import json
from functools import lru_cache
from pathlib import Path

from config.constants import SUPPORTED_LANGUAGES

DIRECTORY = Path(__file__).resolve().parent


@lru_cache(maxsize=2)
def load_messages(language: str) -> dict[str, str]:
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Unsupported language: {language}")
    path = DIRECTORY / f"{language}.json"
    messages = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(messages, dict):
        raise ValueError(f"Invalid translation file: {path.name}")
    if not all(isinstance(k, str) and isinstance(v, str) for k, v in messages.items()):
        raise ValueError(f"Translation keys and values must be strings: {path.name}")
    return messages


def translate(language: str, key: str) -> str:
    messages = load_messages(language)
    if key not in messages:
        raise KeyError(f"Missing translation: {language}.{key}")
    return messages[key]
