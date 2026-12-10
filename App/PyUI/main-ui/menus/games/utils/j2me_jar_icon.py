import hashlib
import json
import os
import zipfile

from utils.cached_exists import CachedExists
from utils.logger import PyUiLogger

MANIFEST_ENTRY = "META-INF/MANIFEST.MF"

# Directory (under the saves cache dir) holding extracted embedded icons.
# The builder creates it; is_embedded_icon_path keys off this name so the
# views can tell an extracted icon apart from regular artwork by path.
EMBEDDED_ICON_CACHE_DIRNAME = "j2me-icons"

# Raster formats the display pipeline loads (SDL_image sniffs content, so the
# cached file only needs to keep the entry's original extension). This is the
# embedded-icon acceptance list: it includes .gif, and .jpeg alongside .jpg
# (an accepted minor deviation; see ADR 0003). It is intentionally NOT the
# same list as NON_QOI_EXTS in rom_select_options_builder.py (external
# boxart discovery, which excludes .gif); do not merge the two.
ALLOWED_ICON_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")

# Conventional root-level PNG names tried, in order, when the manifest
# yields no usable icon (ticket 02). ``icon.png`` is the name J2ME jars
# overwhelmingly use; the rest are common variants. Matching among root
# entries is case-insensitive. The root fallback is PNG-only, so every
# name here ends in .png by construction.
CONVENTIONAL_ROOT_ICON_NAMES = (
    "icon.png",
    "icons.png",
    "midlet-icon.png",
    "logo.png",
)


def _log_debug(message):
    """Debug-log without ever raising: extraction is log-and-None, so a
    missing/broken logger must not break that contract."""
    try:
        logger = PyUiLogger.get_logger()
        if logger is not None:
            logger.debug(message)
    except Exception:
        pass


def is_j2me_jar(system_name, rom_file_path):
    """Gate for embedded-icon extraction: canonical J2ME system, .jar rom."""
    return (
        system_name == "J2ME"
        and bool(rom_file_path)
        and rom_file_path.lower().endswith(".jar")
    )


def is_embedded_icon_path(image_path):
    """True when image_path is an extracted embedded icon in our cache.

    Views use this to limit the upscale cap to embedded J2ME icons only;
    regular artwork (user boxart, theme art, savestate screenshots) is
    never capped.
    """
    return bool(image_path) and os.path.basename(os.path.dirname(image_path)) == EMBEDDED_ICON_CACHE_DIRNAME


def _decode_manifest(raw_bytes):
    """The sole unfold stage: unwrap continuation lines at the byte level,
    then decode as UTF-8.

    JAR wrapping happens on octets, so a multi-byte character may be split
    across a continuation boundary; unfolding bytes first keeps it intact.
    """
    logical = []
    for physical in raw_bytes.splitlines():
        if physical.startswith(b" ") and logical and logical[-1] != b"":
            logical[-1] += physical[1:]
        else:
            logical.append(physical)
    return b"\n".join(logical).decode("utf-8", errors="replace")


def parse_first_midlet_icon(manifest_text):
    """Icon path declared for the first MIDlet, or None.

    ``manifest_text`` must already be unfolded by ``_decode_manifest`` (the
    sole unfold stage). The icon normally lives in the second field of
    MIDlet-1 (``name,icon,class``); a standalone MIDlet-Icon attribute is
    also accepted when the first MIDlet's icon field is empty -- an
    accepted minor deviation / intentional liberality (ADR 0003). Keys are
    matched case-insensitively and only the main manifest section (before
    the first blank line) is read. The returned path has any leading "/"
    or "./" removed.
    """
    attributes = {}
    for line in manifest_text.splitlines():
        if line == "":
            break
        key, sep, value = line.partition(":")
        if not sep:
            continue
        key = key.strip().lower()
        if key not in attributes:
            attributes[key] = value.strip()

    icon = None
    midlet_1 = attributes.get("midlet-1")
    if midlet_1:
        parts = [part.strip() for part in midlet_1.split(",")]
        if len(parts) >= 2 and parts[1]:
            icon = parts[1]
    if not icon:
        icon = attributes.get("midlet-icon") or None
    if not icon:
        return None

    icon = icon.strip().strip('"')
    while icon.startswith("/"):
        icon = icon[1:]
    while icon.startswith("./"):
        icon = icon[2:]
    return icon or None


def _root_entry_name(filename):
    """Entry name when it sits in the jar root, else None.

    Root means no "/" in the name other than a possible single leading "/".
    """
    name = filename[1:] if filename.startswith("/") else filename
    if not name or "/" in name:
        return None
    return name


def _read_entry(archive, entry_name):
    """Entry bytes, or None when unreadable or empty. Never raises."""
    try:
        return archive.read(entry_name) or None
    except Exception as e:
        _log_debug(f"Unable to read J2ME jar entry {entry_name}: {e}")
        return None


def _manifest_icon(archive, names_by_lower):
    """(bytes, extension) of the first MIDlet's manifest icon, or None.

    Guard-clause chain: every unusable step (no manifest entry, unreadable
    manifest, no declared icon, unsupported extension, missing entry,
    unreadable entry) returns None so the caller falls through to the root
    fallback.
    """
    manifest_name = names_by_lower.get(MANIFEST_ENTRY.lower())
    if manifest_name is None:
        return None
    raw_manifest = _read_entry(archive, manifest_name)
    if not raw_manifest:
        return None
    icon_path = parse_first_midlet_icon(_decode_manifest(raw_manifest))
    if not icon_path:
        return None
    extension = os.path.splitext(icon_path)[1].lower()
    if extension not in ALLOWED_ICON_EXTENSIONS:
        return None
    entry_name = names_by_lower.get(icon_path.lower())
    if entry_name is None:
        return None
    data = _read_entry(archive, entry_name)
    if not data:
        return None
    return data, extension


def _root_fallback_icon(archive, infos):
    """(bytes, ".png") from conventional root names, then the largest root
    PNG, or None. PNG-only; see extract_icon_bytes for the selection order.
    """
    # Root PNG candidates. The first entry wins per lowercased root name,
    # mirroring names_by_lower.
    root_png_infos = []
    root_png_by_lower = {}
    for info in infos:
        root_name = _root_entry_name(info.filename)
        if root_name is None or not root_name.lower().endswith(".png"):
            continue
        root_png_infos.append(info)
        root_png_by_lower.setdefault(root_name.lower(), info)

    # Conventional root names, in documented order.
    for conventional_name in CONVENTIONAL_ROOT_ICON_NAMES:
        info = root_png_by_lower.get(conventional_name)
        if info is None:
            continue
        data = _read_entry(archive, info.filename)
        if data:
            return data, ".png"

    # Largest root PNG; ties by entry name ascending.
    for info in sorted(
        root_png_infos,
        key=lambda info: (-info.file_size, info.filename.lower(), info.filename),
    ):
        data = _read_entry(archive, info.filename)
        if data:
            return data, ".png"

    return None


def extract_icon_bytes(jar_path):
    """(icon_bytes, extension) for the jar's embedded icon, or None.

    Selection order (ticket 02 extends ticket 01):
    1. The first MIDlet's manifest icon (any allowed raster extension,
       any path in the jar).
    2. Conventional root PNG names (CONVENTIONAL_ROOT_ICON_NAMES, in
       order, case-insensitive).
    3. The largest root PNG by uncompressed entry size; ties are broken
       by entry name ascending (case-insensitive, then exact name).

    The root fallback (steps 2-3) is PNG-only and only sees root entries,
    so a non-PNG or subdirectory image is never picked by fallback even
    when it is the largest image in the jar. A manifest icon that is
    missing, unsupported, empty or unreadable falls through to the root
    fallback instead of failing. Any other failure (not a zip, unreadable
    jar) returns None (logged at debug; never surfaced to the user).
    """
    try:
        if not zipfile.is_zipfile(jar_path):
            return None
        with zipfile.ZipFile(jar_path) as archive:
            infos = [info for info in archive.infolist() if not info.is_dir()]
            names_by_lower = {}
            for info in infos:
                names_by_lower.setdefault(info.filename.lower(), info.filename)

            # 1. Manifest icon of the first MIDlet; else root fallback.
            icon = _manifest_icon(archive, names_by_lower)
            if icon is not None:
                return icon
            return _root_fallback_icon(archive, infos)
    except Exception as e:
        _log_debug(f"Unable to extract J2ME icon from {jar_path}: {e}")
        return None


def _cache_base_name(cache_key):
    return hashlib.sha256(cache_key.encode("utf-8")).hexdigest()[:32]


def _read_metadata(metadata_path):
    try:
        with open(metadata_path, "r", encoding="utf-8") as f:
            metadata = json.load(f)
    except (OSError, ValueError):
        return None
    if not isinstance(metadata, dict):
        return None
    if not isinstance(metadata.get("jar_mtime_ns"), int):
        return None
    if not isinstance(metadata.get("jar_size"), int):
        return None
    icon = metadata.get("icon")
    if icon is not None and (
        not isinstance(icon, str) or icon != os.path.basename(icon)
    ):
        return None
    return metadata


def _write_metadata(metadata_path, jar_mtime_ns, jar_size, icon_name):
    metadata = {
        "jar_mtime_ns": jar_mtime_ns,
        "jar_size": jar_size,
        # Icon filename inside the cache dir, or null for a negative entry
        # (no usable icon found; ticket 02 writes these so the jar is not
        # reopened until its own mtime+size change).
        "icon": icon_name,
    }
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f)


def _remove_stale_icons(cache_dir, base_name, keep_name=None):
    """Drop cached icon files for this entry other than ``keep_name``."""
    for name in os.listdir(cache_dir):
        if (
            name.startswith(base_name + ".")
            and name != keep_name
            and not name.endswith(".json")
        ):
            try:
                os.remove(os.path.join(cache_dir, name))
            except OSError:
                pass


def get_or_extract_cached_icon(jar_path, cache_dir, cache_key):
    """Cached path of the jar's embedded icon, extracting lazily, or None.

    ``cache_key`` identifies the rom entry (system + relative rom path).
    The icon is reused while the jar's mtime+size are unchanged and
    re-extracted when they change. When extraction finds no usable icon
    (including a corrupt/non-zip jar), a negative sidecar entry
    (``"icon": null``, same mtime+size validation) is cached instead, so
    rebuilding the list does not reopen the jar until the jar itself
    changes. Never raises.
    """
    try:
        try:
            jar_stat = os.stat(jar_path)
        except OSError:
            return None
        jar_mtime_ns = jar_stat.st_mtime_ns
        jar_size = jar_stat.st_size

        base_name = _cache_base_name(cache_key)
        metadata_path = os.path.join(cache_dir, base_name + ".json")

        metadata = _read_metadata(metadata_path)
        if (
            metadata is not None
            and metadata["jar_mtime_ns"] == jar_mtime_ns
            and metadata["jar_size"] == jar_size
        ):
            icon_name = metadata["icon"]
            if icon_name is None:
                return None
            cached_path = os.path.join(cache_dir, icon_name)
            if os.path.isfile(cached_path):
                return cached_path

        extracted = extract_icon_bytes(jar_path)
        if extracted is None:
            # Negative entry: same mtime+size validation as a positive
            # one, so the jar is not reopened on every list rebuild and
            # is re-extracted as soon as the jar itself changes.
            os.makedirs(cache_dir, exist_ok=True)
            _write_metadata(metadata_path, jar_mtime_ns, jar_size, None)
            _remove_stale_icons(cache_dir, base_name)
            CachedExists.invalidate_dir(cache_dir)
            return None
        data, extension = extracted

        os.makedirs(cache_dir, exist_ok=True)
        icon_name = base_name + extension
        icon_path = os.path.join(cache_dir, icon_name)
        with open(icon_path, "wb") as f:
            f.write(data)
        _write_metadata(metadata_path, jar_mtime_ns, jar_size, icon_name)

        # Drop stale icons cached under a previous extension for this entry.
        _remove_stale_icons(cache_dir, base_name, keep_name=icon_name)

        CachedExists.invalidate_dir(cache_dir)
        return icon_path
    except Exception as e:
        _log_debug(f"Unable to get or extract J2ME icon for {jar_path}: {e}")
        return None
