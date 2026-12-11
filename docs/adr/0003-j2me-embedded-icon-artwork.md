# ADR 0003: J2ME embedded jar icons are extracted into Imgs by a user-run X-menu script; savestate screenshots are skipped for J2ME jars

J2ME `.jar` games rarely come with user artwork, yet almost every jar carries a
small icon of its own: in a corpus check, 150 of 151 real jars took their icon
from the manifest. The FreeJ2ME core has no savestate support, so savestate
screenshots for these games can be black images that would otherwise cover
that icon or any artwork the user provided.

The first implementation extracted icons lazily inside PyUI while resolving
artwork, caching them in a private directory. Maintainer review rejected that
shape: a permanent runtime cost in the game list for a very niche system.
Extraction therefore happens **outside PyUI**, as a one-time action the user
runs on demand.

## Decision

- **Extraction is a launchlist script in the J2ME X menu (chosen).** Running
  "Extract jar icons" (hosted in PyUI, like the m3u generator) scans every
  `.jar` under the J2ME rom folders — canonical `J2ME` plus the alternative
  `java`/`midp`/`mobile` folders when present, subfolders included — and
  writes each game's embedded icon into `Imgs`, mirroring the rom subfolder
  layout. Selection order is unchanged: the first MIDlet's manifest icon,
  then conventional root PNG names (`icon.png`, `icons.png`,
  `midlet-icon.png`, `logo.png`), then the largest root PNG; the root
  fallback is PNG-only. `.kjx`/`.jad` are out of scope.
- **Extracted icons are ordinary artwork files in `Imgs` (chosen).** The
  script never overwrites an existing picture (mirrored or flat), so user
  artwork and gamelist images always win; re-running is idempotent and only
  fills gaps. Once written, an extracted icon is indistinguishable from any
  other artwork file: users can delete or replace it freely. There is no
  private cache, sidecar metadata or negative caching — a missing file *is*
  the negative result.
  - Rejected: still extracting lazily in PyUI but into a private cache,
    pre-warmed or not. Any jar reading or cache consultation during artwork
    resolution is the runtime cost being avoided.
  - Rejected: an offline pass inside the on-device artwork scraper. The
    scraper hard-gates on Wi-Fi and J2ME has no online artwork source at
    all, so the pass would need gate surgery to reach a purely offline
    path; the launchlist action is the same one-time cost with no gates.
- **Tiny icons are enlarged at extraction time, not at render time.** Icons
  below 256px on their longest side are written at 3× with
  nearest-neighbour scaling baked into the PNG, so no render-side cap is
  needed anywhere. The device python is not guaranteed to ship Pillow, so
  PNG enlargement uses a small stdlib PNG codec; Pillow is used
  opportunistically when present to transcode other accepted formats
  (jpg/jpeg/bmp/webp, and gif first frames) to PNG — without it, gif icons
  are skipped rather than written in a format artwork discovery ignores.
- **Skip savestate screenshots categorically for J2ME `.jar` games
  (chosen).** The gate is the canonical system name `J2ME` plus the `.jar`
  extension, applied inline at both resolve points: the prefer-screenshot
  early point and the fallback. Existing savestate files are never touched.
  - Rejected: detecting black images by content. Decoding at draw time costs
    time on every list build, and a darkness heuristic would false-positive
    on genuinely dark games.
  - Rejected: reordering only the fallback. That does not beat the
    prefer-savestate early point, so a black savestate would still win
    whenever screenshots are preferred.
- **`CachedExists` is cleared when a launchlist option returns.** Scripts
  run as child processes and cannot invalidate this process's cached
  directory listings, so files they create would stay invisible until an
  app restart. Clearing on launchlist return is generic (any script can
  create files), happens once per X-menu action, and is a no-op on the
  fallback launch path, which restarts the app anyway.

## Accepted deviations and limitations

- **Intentional liberality (accepted minor deviations).** A standalone
  `MIDlet-Icon` attribute is accepted when the first MIDlet's icon field is
  empty, and `.jpeg` is accepted alongside `.jpg` for embedded icons. Both
  are kept deliberately: they only widen which embedded icon is found.
- **Replaced jars keep their old extracted icon.** Because the script never
  overwrites, swapping a `.jar` file on the card leaves the previously
  extracted picture in `Imgs` until the user deletes it. Accepted for v1:
  distinguishing extracted files from user artwork would need metadata,
  which the no-cache design deliberately avoids.
- **Launchlist availability limits.** Like every launchlist action, the
  extraction entry is hidden in simple mode and absent on muOS; extraction
  is simply unavailable there, with no other effect.
