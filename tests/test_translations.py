"""Translation files follow the rules hassfest enforces."""

from __future__ import annotations

import json
from pathlib import Path
import re
from typing import Any

import pytest

from custom_components.arbeitszeit_steuer.const import CONF_EV_FACTOR, DEFAULT_OPTIONS
from custom_components.arbeitszeit_steuer.settings import Settings

TRANSLATIONS = (
    Path(__file__).parent.parent / "custom_components" / "arbeitszeit_steuer" / "translations"
)
KEY_RE = re.compile(r"^(?![-_])[a-z0-9-_]+(?<![-_])$")


def _keys(node: Any, path: str = "") -> list[tuple[str, str]]:
    if not isinstance(node, dict):
        return []
    found = []
    for key, value in node.items():
        found.append((path, key))
        found += _keys(value, f"{path}.{key}" if path else key)
    return found


@pytest.mark.parametrize("language", ["de", "en"])
def test_translation_keys_are_valid(language: str) -> None:
    """Every key is a valid translation key ([a-z0-9-_], no leading/trailing - or _)."""
    data = json.loads((TRANSLATIONS / f"{language}.json").read_text(encoding="utf-8"))
    invalid = [f"{path}: {key}" for path, key in _keys(data) if not KEY_RE.match(key)]
    assert invalid == []


def test_both_languages_have_the_same_keys() -> None:
    """German and English translate the same strings."""
    de = json.loads((TRANSLATIONS / "de.json").read_text(encoding="utf-8"))
    en = json.loads((TRANSLATIONS / "en.json").read_text(encoding="utf-8"))
    assert set(_keys(de)) == set(_keys(en))


@pytest.mark.parametrize(
    ("stored", "factor"), [("1", 1.0), ("0_5", 0.5), ("0_25", 0.25), ("0.25", 0.25)]
)
def test_ev_factor_option_values(stored: str, factor: float) -> None:
    """Option keys and the older dotted values give the factor."""
    settings = Settings.from_options({**DEFAULT_OPTIONS, CONF_EV_FACTOR: stored})
    assert settings.ev_factor == factor
