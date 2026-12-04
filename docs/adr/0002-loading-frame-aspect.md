# Keep loading frames in proportion when patching theme art

Theme patching scales source art to the target screen. A loading frame is full-height but narrow, so the generic "top-to-bottom" branch stretched it to the target height without preserving its width ratio, squashing the indicator on 1:1 screens. Loading frames now get their own branch: they keep the source aspect ratio and fill the target height, using the prefix declared in the theme's `loadingScreens` config (default `app_loading`). Runtime rendering still draws frames at native size, so no renderer change is needed.

## Considered Options

- **Uniform `min(scale_w, scale_h)` scaling**: rejected because on 1:1 screens it makes the indicator shorter than on 16:9 screens.
- **Hardcode `app_loading` in the patcher**: rejected because themes can declare `loadingPrefix` and per-screen overrides; the patcher reads the config instead.
- **Fix in the renderer or convert art to QOI**: rejected because the stretch is baked into the patched PNG before rendering, and QOI conversion is unrelated to the geometry.
