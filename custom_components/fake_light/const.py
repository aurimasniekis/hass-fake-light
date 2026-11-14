"""Constants for the Fake Light integration."""
import logging

DOMAIN = "fake_light"

_LOGGER = logging.getLogger(__package__)

ATTR_INITIALIZED = "initialized"
ATTR_TRACK_ORIGINAL_LIGHT_FEATURES = "track_original_light_features"
ATTR_STORE = "store"
ATTR_SYNCED_ATTRIBUTES = "synced_attributes"
ATTR_STORE_RESTORED = "store_restored"
ATTR_INHERIT_INITIAL_VALUES = "inherit_initial_values"
ATTR_INITIAL_VALUES_FOUND = "initial_values_found"

SERVICE_APPLY_TO_ORIGINAL = "apply_to_original"
