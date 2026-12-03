# Graft UI glyphs into theme fonts at private-use codepoints

PyUI-Themes already grafted OFL glyphs into theme fonts at their Unicode codepoints. We now graft sixteen PyUI UI glyphs into private-use slots `U+E3E4..U+E3F3` so spruceOS can draw them straight from the packed theme font, without a runtime symbol font or per-glyph fallback. We graft every theme except the two donor fonts, with no license allowlist, accepting the conflicts that were already present in the repo rather than trying to filter them.

## Considered Options

- **Allowlist the 47 clean themes**: rejected because the repo has grafted every theme since commit `ed1398284`; adding a filter now would be a bigger behavioural change than continuing the existing path.
- **Keep runtime fallback/symbol font**: rejected because it leaves tofu whenever a theme font misses a codepoint and requires renderer changes in spruceOS.
- **Reuse promptfont's existing Unicode codepoints**: rejected because theme fonts often already map those codepoints to different glyphs, so the graft would overwrite real symbols.

## Consequences

- The sixteen destination/source pairs are inline in `.github/scripts/patch_theme_fonts.py` (`PUA_GLYPHS`); there is no separate map file. spruceOS consumes the resulting packed fonts and does not generate font constants from a shared data file.
- There are exactly two donors, and neither is ever a graft target:
  - `Resources/fonts/promptfont.ttf` supplies the sixteen gamepad outlines, written into `U+E3E4..U+E3F3` of every other theme font. Those slots are force-overwritten because `AdobeBlank.ttf` maps every PUA codepoint to an empty glyph.
  - `Themes/SPRUCE/nunwen.ttf` supplies the seven Unicode keyboard symbols `←↑→↓↵⇪✓` at their own Unicode codepoints, only where a target font lacks them. This restores the graft that predated the PUA work. promptfont lacks `✓` (U+2713) and cannot replace nunwen for this set.
  - Every `nunwen.ttf` and `promptfont.ttf` copy is skipped outright: no glyphs, no marker, no name changes, no save.
- The PUA graft is idempotent via a versioned marker (`PyUI-PUA-graft:1`, nameID 256); bumping the version is how a changed map is re-grafted. The seven-symbol graft keeps its missing-only check and needs no marker. Both can apply to the same font; a font is saved only when something was actually added.
- The sixteen slots cover face buttons, d-pad, Start/Select and the L1/L2/L3/R1/R2/R3 shoulder, trigger and stick-click buttons.
- `nunwen.ttf` was rejected **as a donor for the sixteen circled gamepad glyphs only**: its U+21D0..U+21D3 are `arrowdblleft/up/right/down` (plain double arrows, not circled buttons) and it has no d-pad glyphs at all. Grafting from it for that set would reproduce the wrong-glyph bug this work is meant to fix. It is the donor for the seven symbols above.
- PromptFont attribution is appended to nameID 0 only; each target font's own nameID 13/14 license metadata is preserved untouched, so the graft does not relicense the font. `Licenses/fonts/promptfont.txt` is still copied into every packed theme archive.
- **Accepted risk**: fonts declaring Reserved Font Names (`Exo`, `Oxygen`, `Press Start`, `Comfortaa`) keep their original names after grafting, and themes with non-commercial/NC licenses are grafted too. The upstream repo already did this; we follow that path knowingly.
