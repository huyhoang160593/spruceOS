"""Locate the config file a theme actually uses for a given screen size."""

import os


def config_path(path, width, height):
    """Return ``(config_file, resolution_specific)`` for a theme directory."""
    specific = os.path.join(path, f"config_{width}x{height}.json")
    if os.path.exists(specific):
        return specific, True
    return os.path.join(path, "config.json"), False
