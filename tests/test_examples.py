"""The example dashboard is the configuration the integration creates."""

from __future__ import annotations

from pathlib import Path
import re

import yaml

from custom_components.arbeitszeit_steuer.dashboard import build_dashboard_config

ROOT = Path(__file__).parent.parent
DASHBOARD = ROOT / "examples" / "lovelace" / "arbeitszeit.yaml"
ENTITY_ID = re.compile(r"\b(?:sensor|binary_sensor|switch|select|script)\.[a-z0-9_]+")


def test_example_matches_the_created_dashboard() -> None:
    """examples/lovelace/arbeitszeit.yaml equals the generated configuration."""
    text = DASHBOARD.read_text(encoding="utf-8")
    assert yaml.safe_load(text) == build_dashboard_config("de")


def test_example_has_no_entity_ids() -> None:
    """Only @key references; nothing breaks when entities are renamed."""
    body = "\n".join(
        line
        for line in DASHBOARD.read_text(encoding="utf-8").splitlines()
        if not line.startswith("#")
    )
    assert ENTITY_ID.findall(body) == []
    assert "'@work_today'" in body
