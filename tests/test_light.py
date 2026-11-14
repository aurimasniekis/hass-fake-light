"""Tests for the fake_light light platform."""
from datetime import timedelta

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.const import EVENT_CALL_SERVICE, STATE_OFF, STATE_ON, STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

ORIGINAL = "light.real"
FAKE = "light.real_fake"

ORIGINAL_ATTRS = {
    "supported_color_modes": [ColorMode.BRIGHTNESS],
    "color_mode": ColorMode.BRIGHTNESS,
    "brightness": 100,
    "supported_features": 0,
}


async def _setup(hass: HomeAssistant, **extra) -> None:
    assert await async_setup_component(
        hass,
        "light",
        {"light": [{"platform": "fake_light", "entity_id": ORIGINAL, **extra}]},
    )
    await hass.async_block_till_done()


def _track_light_calls(hass: HomeAssistant) -> list:
    calls = []

    def _listener(event):
        if event.data["domain"] == "light":
            calls.append(event.data)

    hass.bus.async_listen(EVENT_CALL_SERVICE, _listener)
    return calls


async def test_mirrors_original_features(hass: HomeAssistant) -> None:
    hass.states.async_set(ORIGINAL, STATE_ON, ORIGINAL_ATTRS)
    await _setup(hass)

    state = hass.states.get(FAKE)
    assert state is not None
    # A new fake light starts off; it only mirrors the original's features.
    assert state.state == STATE_OFF
    assert state.attributes["supported_color_modes"] == [ColorMode.BRIGHTNESS]
    assert state.attributes["initialized"] is True


async def test_turn_on_does_not_touch_original(hass: HomeAssistant) -> None:
    hass.states.async_set(ORIGINAL, STATE_OFF, ORIGINAL_ATTRS)
    await _setup(hass)
    calls = _track_light_calls(hass)

    await hass.services.async_call(
        "light", "turn_on", {"entity_id": FAKE, "brightness": 42}, blocking=True
    )

    state = hass.states.get(FAKE)
    assert state.state == STATE_ON
    assert state.attributes["brightness"] == 42
    assert [c for c in calls if c["service_data"].get("entity_id") == ORIGINAL] == []


async def test_apply_to_original(hass: HomeAssistant) -> None:
    hass.states.async_set(ORIGINAL, STATE_OFF, ORIGINAL_ATTRS)
    await _setup(hass)
    await hass.services.async_call(
        "light", "turn_on", {"entity_id": FAKE, "brightness": 42}, blocking=True
    )
    calls = _track_light_calls(hass)

    await hass.services.async_call(
        "fake_light", "apply_to_original", {"entity_id": FAKE}, blocking=True
    )
    await hass.async_block_till_done()

    applied = [c for c in calls if c["service_data"].get("entity_id") == ORIGINAL]
    assert len(applied) == 1
    assert applied[0]["service"] == "turn_on"
    assert applied[0]["service_data"]["brightness"] == 42


async def test_multiple_suffixes(hass: HomeAssistant) -> None:
    hass.states.async_set(ORIGINAL, STATE_ON, ORIGINAL_ATTRS)
    await _setup(hass, suffix=["_day", "_night"])

    assert hass.states.get("light.real_day") is not None
    assert hass.states.get("light.real_night") is not None


async def test_retry_timer_runs_on_event_loop(
    hass: HomeAssistant, caplog: pytest.LogCaptureFixture
) -> None:
    """Original light appears without features first; the retry timer picks them up."""
    hass.states.async_set(ORIGINAL, STATE_ON, {})
    await _setup(hass)
    # Without the original's features the fake light is not ready yet.
    assert hass.states.get(FAKE).state == STATE_UNAVAILABLE

    # A state change while still uninitialised starts the 5 s retry timer.
    hass.states.async_set(ORIGINAL, STATE_OFF, {})
    await hass.async_block_till_done()

    # Features become available without another state change event reaching us.
    hass.states.async_set(ORIGINAL, STATE_OFF, ORIGINAL_ATTRS, force_update=False)
    await hass.async_block_till_done()
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(seconds=6))
    await hass.async_block_till_done()

    state = hass.states.get(FAKE)
    assert state.state != STATE_UNAVAILABLE
    assert state.attributes["initialized"] is True
    assert "thread other than the event loop" not in caplog.text
