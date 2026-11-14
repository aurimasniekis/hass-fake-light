# Fake Light

[![Validate](https://github.com/aurimasniekis/hass-fake-light/actions/workflows/validate.yml/badge.svg)](https://github.com/aurimasniekis/hass-fake-light/actions/workflows/validate.yml)
[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/docs/faq/custom_repositories)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

A Home Assistant integration that creates **virtual lights that mirror a real light**.

A fake light copies the real light's capabilities (color modes, supported features, effect list,
color temperature range), but turning it on, off or changing its color **only changes the fake
light**. Nothing is sent to the real light until you call `fake_light.apply_to_original`.

That makes fake lights useful as editable presets: set up how a light should look with the normal
light controls, then apply it to the real light when you want it.

Fake Light is also the base of [Automation Light](https://github.com/aurimasniekis/hass-automation-light),
which uses it for its "auto" light and its state presets.

## Installation

### HACS (recommended)

1. In HACS, open the menu (⋮) → **Custom repositories**.
2. Add `https://github.com/aurimasniekis/hass-fake-light` with type **Integration**.
3. Install **Fake Light** and restart Home Assistant.

### Manual

Copy `custom_components/fake_light` into your Home Assistant `config/custom_components/` folder and
restart Home Assistant.

## Configuration

Fake lights are configured in YAML as a `light` platform:

```yaml
light:
  - platform: fake_light
    entity_id: light.living_room
    suffix:
      - _evening
      - _night
```

This creates `light.living_room_evening` and `light.living_room_night`.

| Option                          | Required | Description                                                                                                                                  |
| ------------------------------- | -------- | -------------------------------------------------------------------------------------------------------------------------------------------- |
| `entity_id`                     | yes      | The real light to mirror.                                                                                                                    |
| `suffix`                        | no       | A suffix or list of suffixes. One fake light is created per suffix, named `light.<real light object id><suffix>`. Defaults to `_fake`.       |
| `name`                          | no       | Friendly name. The suffix is appended.                                                                                                       |
| `unique_id`                     | no       | Unique ID, so the entity can be managed in the UI. The suffix is appended. Defaults to `<entity_id><suffix>`.                                |
| `synced_attributes`             | no       | Extra attributes to copy from the real light, on top of `supported_color_modes`, `supported_features`, `effect_list` and the kelvin range.   |
| `track_original_light_features` | no       | Shown as an attribute; kept for compatibility.                                                                                               |

## How it behaves

- **Starts unavailable** until the real light has reported its supported color modes and features.
  If they are still missing after the real light changes state, the fake light keeps checking every
  5 seconds until they appear.
- **Starts off.** It keeps its own on/off state, brightness and color, and restores them after a
  restart.
- **Turning it on or off never touches the real light.**
- Brightness and color are remembered while it is off and restored when it is turned on again.

## Service: `fake_light.apply_to_original`

Applies the fake light's current state to the real light.

- If the fake light is **on**, the real light is turned on with the fake light's brightness, the
  color for its current color mode, and its effect. Values the real light already has are not
  re-sent.
- If the fake light is **off**, the real light is turned off.

| Field        | Description                                                         |
| ------------ | ------------------------------------------------------------------- |
| `transition` | Optional transition in seconds (for lights that support it).        |

```yaml
action: fake_light.apply_to_original
target:
  entity_id: light.living_room_evening
data:
  transition: 2
```

## Debug logging

```yaml
logger:
  logs:
    custom_components.fake_light: debug
```

## Development

Tests run against a real Home Assistant instance with
[pytest-homeassistant-custom-component](https://github.com/MatthewFlamm/pytest-homeassistant-custom-component):

```sh
pip install -r requirements_test.txt
python -m pytest
```

## License

[MIT](LICENSE)
