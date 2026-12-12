# ADR 0004: A per-console achievements switch can only disable, and resolves to a launch-time mode

RetroAchievements is a device-wide mode on spruceOS: `RetroAchievements
Settings.modeToggle` picks `Disabled`, `Casual`/`Softcore`, `Hardcore` or
`Manual`, and `prepare_ra_config` copies that mode into one shared
`Saves/ra-configs/retroarch-<PLATFORM>.cfg` at every launch
(`spruce/scripts/emu/lib/ra_functions.sh`). `handle_network_services` reads the
same mode to decide whether to join Wi-Fi and pre-cache achievements, and the
standalone emulators (PPSSPP, Flycast, DSperate) each read it in their own
configure function.

Users want the opposite granularity: achievements off for chosen consoles
only, so those games open without the RetroArch sign-in prompt and without the
Wi-Fi wait that exists purely for achievements. A console is the `Emu/<name>`
folder (what the code calls a `GameSystem`); a *platform* is the handheld model
(`Brick`, `A30`), and the RetroArch config is per platform, not per console.

## Decision

- **The per-console setting is a one-way disable, stored as a top-level
  `achievements` key in `Emu/<SYS>/config.json`.** Missing key means `Default`
  (follow the global mode); `Off` disables for that console. It is deliberately
  *not* inside `menuOptions`: every `menuOptions` key is also rendered on the
  per-game `X` screen, where a console-level switch would be meaningless noise.
- **One resolver, one ceiling.** `resolve_cheevos_mode()` returns the global
  mode, or `Disabled` when the console is off. Every launcher that reads
  `rac_mode` uses it — the RetroArch path (`prepare_ra_config`), the Wi-Fi and
  cache decision (`handle_network_services`), and the PPSSPP, Flycast and
  DSperate configure functions. No branch may silently do nothing for an off
  console.
- **There is no per-console "On".** Global `Disabled` wins over every console,
  so the two sources can never contradict each other and the UI can tell the
  truth ("Off (global)") when the device is already off.
- **Off is a launch-time resolution, never stored state in RetroArch.** The
  shared per-platform config is still rewritten per launch, as today. Because
  `config_save_on_exit` is on and `Manual` mode writes nothing, the value
  `cheevos_enable` had before a forced off is saved in
  `Saves/spruce/cheevos-console-off.state` and put back on the next RetroArch
  launch that is not off, so an off console cannot leak into another console.
  The standalone emulators rewrite their ini every launch and each maps to a
  single console, so they need no state file.
  - Rejected: `menuOptions` storage. It would be free, but it leaks the row
    into the per-game config screen with no way to hide it there.
  - Rejected: letting a console re-enable past a global `Disabled`. Two sources
    of truth, and the loser is invisible to the user.
  - Rejected: a per-console `--appendconfig` file. It would not reach the
    standalone RetroArch app, which builds its own command line, and RetroArch
    saves its runtime settings back to the main config on exit anyway.
- **PyUI shows the switch in the console's own popup** (the `MENU` screen on a
  system), next to "Keep system offline", and hides its achievement entries —
  "View achievement progress", "Cache Achievements" — for a console that is
  off. The Cheevos app stays account-wide: it has no console predicate at all
  (`App/Cheevos` syncs and displays per account), so console-awareness there is
  a separate change.

## Accepted deviations and limitations

- **`Manual` mode keeps its existing drift.** A global `Disabled` launch
  already leaves `cheevos_enable=false` in the file, and a later `Manual`
  launch inherits it. The state file above fixes that case for the
  achievements switch; it is not a general repair of `Manual`.
- **The sign-in prompt is only avoided, not fixed.** `prepare_ra_config`
  writes `cheevos_enable` and the credentials but never `cheevos_token`, so
  RetroArch still asks to sign in on consoles where achievements stay on.
  Writing the token is a separate change touching the credential flow.
- **Devices that bypass `standard_launch.sh`** (Mini direct-argv mode, Rocknix)
  do not reach `prepare_ra_config` at all, so they keep whatever the shared
  config already says, as they do today for every other spruce setting.
