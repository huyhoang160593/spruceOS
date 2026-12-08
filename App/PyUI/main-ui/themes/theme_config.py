"""Ownership of a theme's config files.

A theme folder can hold three kinds of config, and each has one owner:

    config.json                 the theme's source (theme options edits it too)
    config_<W>x<H>.json         PyUI's scaled copy, or a file the theme ships
    config_<W>x<H>.json.meta    written only when PyUI generated that copy
    settings_<W>x<H>.json       the user's overrides, a diff against the loaded config
    *.prev                      a copy the unpacker saves before a theme update

A config copy with a meta file is PyUI's: it is rebuilt when config.json changes.
A copy without one belongs to the theme: it is never rebuilt, only given keys the
theme has since added. The user's settings live apart from both so no theme update
can overwrite them and no palette patch can reach them.

Everything here is stdlib and free of SDL so it can be tested without a device.
"""

import copy
import glob
import hashlib
import json
import os

META_SUFFIX = ".meta"
PREV_SUFFIX = ".prev"
META_VERSION = 1

# Keys the theme patcher scales. Kept here so scaling is one pure function.
SCALABLE_KEYS = frozenset({
    "grid1x4", "grid3x4", "FontSize", "gameSelectImgWidth", "gameSelectImgHeight",
    "gridGameSelectImgWidth", "gridGameSelectImgHeight", "listGameSelectImgWidth",
    "listGameSelectImgHeight", "gridMultiRowSelBgResizePadWidth", "gridMultiRowSelBgResizePadHeight",
    "gridMultiRowExtraYPad", "topBarInitialXOffset", "gridMultiRowImageYOffset",
    "singleRowGridTextYOffset", "multiRowGridTextYOffset", "carouselSystemXPad",
    "gridSystemImageYOffset", "gridSystemSelectImgWidth", "listSystemSelectImgWidth",
    "carouselSystemSelectPrimaryImgWidth", "gridSystemSelectImgHeight", "listSystemSelectImgHeight",
    "carouselSystemAdditionalYOffset",
})
WIDTH_SCALABLE_KEYS = frozenset({
    "gameSystemSelectColCount", "carouselSystemExternalXPad", "carouselSystemFixedWidth",
    "mainMenuColCount", "gameSelectColCount", "gameSystemSelectCarouselColCount",
    "carouselSystemSelectedOffset", "carouselSystemFixedWidth", "carouselSystemFixedSelectedWidth",
})
HEIGHT_SCALABLE_KEYS = frozenset({
    "gameSystemSelectRowCount", "gameSelectRowCount",
})
ASPECT_RATIO_RESET_KEYS = {
    "recentsEnabled": True,
}

# Top-level keys a settings menu can write. A migrated legacy config keeps only these
# (and WRITABLE_PREFIXES below); every other value is the theme's to update.
WRITABLE_KEYS = frozenset({
    "appsEnabled", "batteryPercentFontSize", "carouselGameSelectPrimaryImgWidth",
    "carouselGameSelectShrinkFurtherAway", "carouselGameSelectSidesHangOff",
    "carouselSystemAdditionalYOffset", "carouselSystemExternalXPad", "carouselSystemFixedSelectedWidth",
    "carouselSystemFixedWidth", "carouselSystemResizeType", "carouselSystemSelectPrimaryImgWidth",
    "carouselSystemSelectShrinkFurtherAway", "carouselSystemSelectSidesHangOff",
    "carouselSystemSelectedOffset", "carouselSystemUsePercentageMode",
    "carouselSystemUseSelectedImageInAnimation", "carouselSystemUseVerticalCarousel",
    "carouselSystemXPad", "collectionsEnabled", "descListFontSize", "descriptionFontSize",
    "displayBatteryIcon", "displayBatteryPercent", "displayVolumeNumbers", "favoritesEnabled",
    "fullScreenGridGameMenuResizeType", "fullScreenGridSystemSelectMenuResizeType",
    "gameSelectCarouselColCount", "gameSelectColCount", "gameSelectGridResizeType",
    "gameSelectImgHeight", "gameSelectImgWidth", "gameSelectRowCount",
    "gameSelectShowSelectedBgGridMode", "gameSelectShowTextGridMode",
    "gameSelectUseVerticalCarousel", "gameSelectionViewType", "gameSwitcherResizeType",
    "gameSwitcherSetTopBarTextToGameSelection", "gameSwitcherTrueFullScreen",
    "gameSwitcherUseVerticalCarousel", "gameSwitcherViewType", "gameSystemSelectCarouselColCount",
    "gameSystemSelectColCount", "gameSystemSelectRowCount", "gridBgOffsetToImageOffset",
    "gridGameImageYOffset", "gridGameSelectImgWidth", "gridMainMenuImgHeight",
    "gridMainMenuImgWidth", "gridMultiRowFontSize", "gridMultiRowImageYOffset",
    "gridMultiRowSelBgResizePadHeight", "gridMultiRowSelBgResizePadWidth", "gridSingleRowFontSize",
    "gridSystemImageYOffset", "gridSystemSelectImgHeight", "gridSystemSelectImgWidth",
    "grid_gameSelectImgHeight", "hint", "imgPercentTopBottomView", "indexSelectedFontSize",
    "indexTotalSize", "listFontSize", "listGameSelectImgHeight", "listGameSelectImgWidth",
    "listSystemSelectImgHeight", "listSystemSelectImgWidth", "mainMenuColCount",
    "mainMenuGridWrapAroundSingleRow", "mainMenuRowCount", "mainMenuShowTextGridMode",
    "mainMenuTitle", "mainMenuUseVerticalCarousel", "mainMenuViewType",
    "mergeMainMenuAndGameMenu", "messageFontSize", "multiRowGridTextYOffset", "recentsEnabled",
    "renderTopAndBottomBarLast", "scrollRomSelectionText", "setTopBarTextToGameSelection",
    "settingsEnabled", "shadowed", "showBottomBarButtons", "showClock",
    "showExtrasInSystemSelectMenu", "singleRowGridTextYOffset", "skipMainMenu",
    "systemSelectFullScreenGridTextOverlay", "systemSelectGridResizeType",
    "systemSelectGridWrapAroundSingleRow", "systemSelectShowSelectedBgGridMode",
    "systemSelectShowTextGridMode", "systemSelectViewType", "systemSelectionSetBottomBarText",
    "systemSelectionSetTopBarText", "textAndImageListViewMode", "themedLoadingScreens",
    "topBarFontSize", "topBarInitialXOffset", "useTextForLineHeight",
})

# A subtree a menu writes key by key, so any value below it may be the user's.
WRITABLE_PREFIXES = ("screensaver",)

_MISSING = object()


def base_name(width, height):
    return f"config_{width}x{height}.json"


def settings_name(width, height):
    return f"settings_{width}x{height}.json"


def base_path(theme_dir, width, height):
    return os.path.join(theme_dir, base_name(width, height))


def settings_path(theme_dir, width, height):
    return os.path.join(theme_dir, settings_name(width, height))


def meta_path(config_path):
    return config_path + META_SUFFIX


def prev_path(path):
    return path + PREV_SUFFIX


def read_json(path):
    with open(path, "r", encoding="utf-8") as fh:
        return json.load(fh)


def write_json(path, data):
    """Write ``data`` to ``path`` atomically, leaving no temp file behind on failure."""
    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    tmp = path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=4)
        os.replace(tmp, path)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise


def merge_into(target, override):
    """Deep-merge ``override`` into ``target``; lists are atomic. Returns ``target``."""
    if not isinstance(override, dict):
        return target
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(target.get(key), dict):
            merge_into(target[key], value)
        else:
            target[key] = copy.deepcopy(value)
    return target


def deep_diff(data, base):
    """The part of ``data`` that differs from ``base``, as a tree of the same shape."""
    diff = {}
    base = base if isinstance(base, dict) else {}
    for key, value in data.items():
        other = base.get(key, _MISSING)
        if isinstance(value, dict) and isinstance(other, dict):
            child = deep_diff(value, other)
            if child:
                diff[key] = child
        elif other is _MISSING or value != other:
            diff[key] = copy.deepcopy(value)
    return diff


def add_missing(target, source):
    """Add what only ``source`` has, never touching an existing value. True if it added."""
    added = False
    if not isinstance(source, dict):
        return added
    for key, value in source.items():
        if key not in target:
            target[key] = copy.deepcopy(value)
            added = True
        elif isinstance(value, dict) and isinstance(target[key], dict):
            added = add_missing(target[key], value) or added
    return added


def iter_leaves(obj, prefix=()):
    if isinstance(obj, dict):
        for key, value in obj.items():
            yield from iter_leaves(value, prefix + (key,))
    else:
        yield prefix


def get_path(obj, path):
    current = obj
    for key in path:
        if not isinstance(current, dict) or key not in current:
            return _MISSING
        current = current[key]
    return current


def set_path(obj, path, value):
    current = obj
    for key in path[:-1]:
        child = current.get(key)
        if not isinstance(child, dict):
            child = {}
            current[key] = child
        current = child
    current[path[-1]] = copy.deepcopy(value)


def delete_path(obj, path):
    current = obj
    for key in path[:-1]:
        current = current.get(key)
        if not isinstance(current, dict):
            return
    current.pop(path[-1], None)


def source_hash(path):
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_meta_file(path):
    try:
        meta = read_json(path)
    except (OSError, ValueError):
        return None
    return meta if isinstance(meta, dict) else None


def read_meta(config_path):
    return read_meta_file(meta_path(config_path))


def is_generated(config_path):
    return os.path.isfile(meta_path(config_path))


def mark_generated(config_path, source_path, source_width, source_height):
    """Record that ``config_path`` is PyUI's scaled copy of ``source_path``."""
    write_json(meta_path(config_path), {
        "version": META_VERSION,
        "source": os.path.basename(source_path),
        "sourceSha256": source_hash(source_path),
        "sourceWidth": int(source_width),
        "sourceHeight": int(source_height),
    })


def clear_generated(config_path):
    try:
        os.remove(meta_path(config_path))
    except OSError:
        pass


def cleanup_prev(theme_dir, width, height):
    """Drop the unpacker's pre-update copies once this resolution no longer needs them."""
    base = base_path(theme_dir, width, height)
    for path in (prev_path(base), prev_path(meta_path(base))):
        remove_quietly(path)
    # config.json is shared by every resolution, so it goes only when no size still needs it.
    if not glob.glob(os.path.join(theme_dir, "config_*.json.prev")):
        remove_quietly(prev_path(os.path.join(theme_dir, "config.json")))


def remove_quietly(path):
    try:
        os.remove(path)
    except OSError:
        pass


def source_matches(config_path, source_path):
    """True when a generated copy still matches the config.json it was made from."""
    meta = read_meta(config_path)
    if meta is None or not os.path.isfile(source_path):
        return False
    try:
        return meta.get("sourceSha256") == source_hash(source_path)
    except OSError:
        return False


def scaling_factors(theme_width, theme_height, target_width, target_height):
    """(scale, width_multiplier, height_multiplier, aspect_ratio_reset) as the patcher uses."""
    scale_width = target_width / theme_width
    scale_height = target_height / theme_height
    scale = min(scale_width, scale_height)
    if scale_width > scale_height:
        width_multiplier = ((scale_width - scale_height) / scale_height) + 1
        height_multiplier = 1.0
    else:
        height_multiplier = ((scale_height - scale_width) / scale_width) + 1
        width_multiplier = 1.0
    return scale, width_multiplier, height_multiplier, int(4 * width_multiplier) > 4


def scale_if_number(value, scale):
    return int(value * scale) if isinstance(value, (int, float)) else value


def scale_values(obj, scale, width_multiplier, height_multiplier, aspect_ratio_reset):
    if isinstance(obj, dict):
        scaled = {}
        for key, value in obj.items():
            if key in ASPECT_RATIO_RESET_KEYS and aspect_ratio_reset:
                scaled[key] = ASPECT_RATIO_RESET_KEYS[key]
            elif key in WIDTH_SCALABLE_KEYS and abs(width_multiplier - 1.0) > 1e-6:
                scaled[key] = scale_if_number(value, width_multiplier)
            elif key in HEIGHT_SCALABLE_KEYS and abs(height_multiplier - 1.0) > 1e-6:
                scaled[key] = scale_if_number(value, height_multiplier)
            elif key in SCALABLE_KEYS or key.endswith("size") or key.endswith("Size"):
                scaled[key] = scale_if_number(value, scale)
            else:
                scaled[key] = scale_values(value, scale, width_multiplier, height_multiplier,
                                           aspect_ratio_reset)
        return scaled
    if isinstance(obj, list):
        return [scale_values(item, scale, width_multiplier, height_multiplier, aspect_ratio_reset)
                for item in obj]
    return obj


def scale_config_values(config, scale, width_multiplier, height_multiplier, aspect_ratio_reset):
    """A theme config scaled with factors already computed. The screensaver block is copied

    as is: it scales its own sizes when it draws (Theme._default_multiplier).
    """
    config = dict(config)
    screensaver = config.pop("screensaver", None)
    scaled = scale_values(config, scale, width_multiplier, height_multiplier, aspect_ratio_reset)
    if screensaver is not None:
        scaled["screensaver"] = copy.deepcopy(screensaver)
    return scaled


def scale_config(config, theme_width, theme_height, target_width, target_height):
    """config.json scaled for a device of the target size."""
    return scale_config_values(config, *scaling_factors(theme_width, theme_height,
                                                       target_width, target_height))


def user_overrides(legacy, fresh):
    """The values in a legacy config that a settings menu could have written.

    Used for the one-time migration: everything else is the theme's and takes the
    theme's current value.
    """
    overrides = {}
    legacy = legacy if isinstance(legacy, dict) else {}
    fresh = fresh if isinstance(fresh, dict) else {}
    for key, value in legacy.items():
        if key in WRITABLE_KEYS:
            if isinstance(value, dict):
                # A menu writes inside these (hint.size, shadowed.shadowedFont*, …); a
                # whole-block copy would freeze the theme's colours and fonts with it.
                diff = deep_diff(value, fresh.get(key) if isinstance(fresh.get(key), dict) else {})
                if diff:
                    overrides[key] = diff
            elif fresh.get(key, _MISSING) != value:
                overrides[key] = copy.deepcopy(value)
        elif key in WRITABLE_PREFIXES and isinstance(value, dict):
            diff = deep_diff(value, fresh.get(key) if isinstance(fresh.get(key), dict) else {})
            if diff:
                overrides[key] = diff
    return overrides


def apply_overrides_to_base(base, fresh, overrides):
    """Point ``base`` at the theme's value under every overridden path.

    After a migration the loaded base still holds the user's old values, so without
    this the next save would see them as unchanged and drop the overrides.
    """
    for path in iter_leaves(overrides):
        value = get_path(fresh, path)
        if value is _MISSING:
            delete_path(base, path)
        else:
            set_path(base, path, value)
