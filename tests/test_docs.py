"""The YAML examples in the docs are valid Home Assistant configuration."""

from __future__ import annotations

from pathlib import Path
import re

from homeassistant.components.automation.config import async_validate_config_item
from homeassistant.core import HomeAssistant
import pytest
import voluptuous as vol
import yaml

DOCS = Path(__file__).parent.parent / "docs"
BLOCK = re.compile(r"```yaml\n(.*?)```", re.DOTALL)


def _automations(name: str) -> list[dict]:
    blocks = [yaml.safe_load(b) for b in BLOCK.findall((DOCS / name).read_text("utf-8"))]
    return [b for b in blocks if isinstance(b, dict) and "triggers" in b]


@pytest.mark.parametrize(
    "config", _automations("automationen.md"), ids=lambda config: config["alias"]
)
async def test_automation_examples_are_valid(hass: HomeAssistant, config: dict) -> None:
    """Each complete example passes the automation editor's validation."""
    result = await async_validate_config_item(hass, "example", config)
    assert result is not None
    assert result.validation_error is None, result.validation_error


def test_all_examples_found() -> None:
    """Five complete automations; the parser did not miss one."""
    assert len(_automations("automationen.md")) == 5


async def test_validation_catches_errors(hass: HomeAssistant) -> None:
    """The check above would fail for a broken example."""
    config = _automations("automationen.md")[0]
    broken = {**config, "triggers": [{**config["triggers"][0], "not_to": 5, "too": "x"}]}
    with pytest.raises(vol.Invalid):
        await async_validate_config_item(hass, "example", broken)
