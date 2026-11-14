"""Fake Light: a virtual light that mirrors the features of a real light.

Fake lights are configured as a YAML light platform. This module only exists so
Home Assistant can load the integration (and so other integrations can depend
on it); all the logic lives in ``light.py``.
"""
from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.typing import ConfigType

from .const import DOMAIN

CONFIG_SCHEMA = cv.platform_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Fake Light integration."""
    return True
