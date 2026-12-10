import hashlib
import json
import os
import zipfile

from utils.cached_exists import CachedExists

MANIFEST_ENTRY = "META-INF/MANIFEST.MF"

# Raster formats the display pipeline loads (SDL_image sniffs content, so the
# cached file only needs to keep the entry's original extension).
ALLOWED_ICON_EXTENSIONS = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp")


def is_j2me_jar(system_name, rom_file_path):
    """Gate for embedded-icon extraction: canonical J2ME system, .jar rom."""
    return (
        system_name == "J2ME"
        and bool(rom_file_path)
        and rom_file_path.lower().endswith(".jar")
    )


def _unfold_manifest_lines(text):
    """Undo JAR manifest line wrapping: a line starting with one space
    continues the previous logical line (the space itself is dropped)."""
    logical = []
    for physical in text.splitlines():
        if physical.startswith(" ") and logical and logical[-1] != "":
            logical[-1] += physical[1:]
        else:
            logical.append(physical)
    return logical


def _decode_manifest(raw_bytes):
    """Unwrap continuation lines at the byte level, then decode as UTF-8.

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

    The icon normally lives in the second field of MIDlet-1
    (``name,icon,class``); a standalone MIDlet-Icon attribute is accepted
    when MIDlet-1 has no icon. Keys are matched case-insensitively and only
    the main manifest section (before the first blank line) is read. The
    returned path has any leading "/" or "./" removed.
    """
    attributes = {}
    for line in _unfold_manifest_lines(manifest_text):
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


def extract_icon_bytes(jar_path):
    """(icon_bytes, extension) for the first MIDlet's manifest icon, or None.

    Any failure (not a zip, no manifest, manifest icon missing from the jar,
    unsupported extension, unreadable entry) returns None silently.
    """
    try:
        if not zipfile.is_zipfile(jar_path):
            return None
        with zipfile.ZipFile(jar_path) as archive:
            names_by_lower = {}
            for info in archive.infolist():
                if not info.is_dir():
                    names_by_lower.setdefault(info.filename.lower(), info.filename)

            manifest_name = names_by_lower.get(MANIFEST_ENTRY.lower())
            if manifest_name is None:
                return None
            manifest_text = _decode_manifest(archive.read(manifest_name))

            icon_path = parse_first_midlet_icon(manifest_text)
            if not icon_path:
                return None
            extension = os.path.splitext(icon_path)[1].lower()
            if extension not in ALLOWED_ICON_EXTENSIONS:
                return None

            entry_name = names_by_lower.get(icon_path.lower())
            if entry_name is None:
                return None
            data = archive.read(entry_name)
            if not data:
                return None
            return data, extension
    except Exception:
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
        # (no icon found). Ticket 01 writes only positive entries; the null
        # shape is reserved so ticket 02 can add negative caching without
        # changing the on-disk schema.
        "icon": icon_name,
    }
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f)


def get_or_extract_cached_icon(jar_path, cache_dir, cache_key):
    """Cached path of the jar's embedded icon, extracting lazily, or None.

    ``cache_key`` identifies the rom entry (system + relative rom path).
    The icon is reused while the jar's mtime+size are unchanged and
    re-extracted when they change. Never raises.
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
            return None
        data, extension = extracted

        os.makedirs(cache_dir, exist_ok=True)
        icon_name = base_name + extension
        icon_path = os.path.join(cache_dir, icon_name)
        with open(icon_path, "wb") as f:
            f.write(data)
        _write_metadata(metadata_path, jar_mtime_ns, jar_size, icon_name)

        # Drop stale icons cached under a previous extension for this entry.
        for name in os.listdir(cache_dir):
            if (
                name.startswith(base_name + ".")
                and name != icon_name
                and not name.endswith(".json")
            ):
                try:
                    os.remove(os.path.join(cache_dir, name))
                except OSError:
                    pass

        CachedExists.invalidate_dir(cache_dir)
        return icon_path
    except Exception:
        return None
