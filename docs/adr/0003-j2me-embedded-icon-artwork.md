# ADR 0003: J2ME embedded jar icons are cached privately; savestate screenshots are skipped for J2ME jars

J2ME `.jar` games rarely come with user artwork, yet almost every jar carries a
small icon of its own: in a corpus check, 150 of 151 real jars took their icon
from the manifest. The FreeJ2ME core has no savestate support, so savestate
screenshots for these games can be black images that would otherwise cover
that icon or any artwork the user provided. Extracted icons therefore had to
be shown only as a last resort, behind all external artwork, and savestate
screenshots had to stop competing with them.

## Considered Options

- **Cache extracted icons privately, outside the user artwork folders
  (chosen).** Icons live in `<saves>/cache/j2me-icons/`, named by the sha256
  of the system plus relative rom path (truncated to 32 hex characters) plus
  the original icon extension, with a sidecar JSON recording the jar's
  `mtime_ns` and size. A match reuses the cached icon; a change re-extracts.
  Negative results (no usable icon) are cached in the same sidecar schema
  (`"icon": null`), so the jar is not reopened until the jar itself changes.
  Selection order is: the first MIDlet's manifest icon, then conventional
  root PNG names (`icon.png`, `icons.png`, `midlet-icon.png`, `logo.png`),
  then the largest root PNG; the root fallback is PNG-only. Orphaned cache
  entries left behind when a rom is deleted are accepted for v1.
  - Rejected: writing extracted icons into `Imgs`. They would look like user
    artwork, could shadow or be shadowed by user files wrongly, and would
    trigger the boxart-optimize prompt flow.
- **Skip savestate screenshots categorically for J2ME `.jar` games (chosen).**
  The gate is the canonical system name `J2ME` plus the `.jar` extension, and
  the skip applies at both resolve points: the prefer-screenshot early point
  and the fallback. Existing savestate files are never touched.
  - Rejected: detecting black images by content. Decoding at draw time costs
    time on every list build, and a darkness heuristic would false-positive
    on genuinely dark games.
  - Rejected: reordering only the fallback. That does not beat the
    prefer-savestate early point, so a black savestate would still win
    whenever screenshots are preferred.

## Accepted deviations and known limitation

- **Intentional liberality (accepted minor deviations).** A standalone
  `MIDlet-Icon` attribute is accepted when the first MIDlet's icon field is
  empty, and `.jpeg` is accepted alongside `.jpg` for embedded icons. Both
  are kept deliberately: they only widen which embedded icon is found.
- **Known limitation: "external artwork added later wins" goes through the
  pre-existing process-wide `CachedExists` directory cache**, the same as
  every other artwork path on Development. An image copied in manually
  mid-process may not appear until the scraper/restart invalidation;
  scraper-written artwork is unaffected (the scraper invalidates the cache
  after writing). `CachedExists` and artwork-path behaviour are unchanged
  by this feature.
