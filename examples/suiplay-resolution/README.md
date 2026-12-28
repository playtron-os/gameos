# Select a game resolution from the power source on SuiPlay0X1

This optional example selects a virtual display mode when a GE-Proton game starts on the built-in panel.
It leaves the system interface at its original size. No system image, game file or Cloud setting changes.

| Power at launch | Requested game display |
|---|---|
| External power, including a full battery | 1920 × 1200 |
| Battery | 1280 × 800 |

The example uses the stock Gamescope session layout on SuiPlay0X1. It runs once during startup. Quit and
relaunch after changing power sources to apply a different mode. Games can still choose a different internal
resolution or render scale. Borderless games usually follow the virtual desktop. A fullscreen game can keep
its own mode, and a borderless menu can retain a previous fullscreen selection.

## Scope

- Tested with GameOS 1.3.2.1, GE-Proton10-33, Gamescope 3.16.19 and gamescope-dbus 1.13.2.
- Applies to games using this ProtonFixes default hook. Native Linux games and runtimes that skip
  ProtonFixes retain the system behavior.
- Stops on unknown power state, an unexpected display layout or an external monitor.
  If the display is already the right size, it does nothing.
- Uses the installed runtime's Python, GIO and xrandr. The mode request targets XWayland server 1,
  while the system interface uses server 0. It sends no network traffic and starts no persistent service.
- A local default normally replaces the bundled store default. This example invokes the bundled store
  defaults for both stages when enabled. ProtonFixes continues to select each title's fix independently.
  This uses a private loader function. Recheck after runtime updates and disable the example if the loader
  changes. Avoid combining it with any other local default.

## Try it

Close all games. Read [the complete launch file](default.py) before using it. It runs as your normal user
for every supported game. Keep any existing local configuration. If a local default already exists, stop
and review it first. Use the example from a private checkout on the device, as the normal GameOS user.

From this example directory, the following commands refuse to overwrite an existing file.

```sh
(
    set -eu
    umask 077
    folder="$HOME/.config/protonfixes/localfixes"
    mkdir -p -- "$folder"
    test "$(realpath "$folder")" = "$folder"
    test ! -e "$folder/default.py"
    test ! -L "$folder/default.py"
    set -C
    cat default.py > "$folder/default.py"
    cmp default.py "$folder/default.py"
)
```

In GameOS, leave **Settings → Display → Limit Game Resolution** enabled to keep 1280 × 800 as the fallback.
Launch a game in borderless mode. Compare actual game display sizes on two launches, one on AC and one on
battery. The default layout can be checked with the following read-only commands.

```sh
xrandr --display :0 --current | head -1
xrandr --display :1 --current | head -1
grep -F 'SuiPlay display ' "$HOME/.cache/umu-protonfixes/protonfixes_test.log" | tail -3
```

The second display should follow the power source. Check the game's internal scaling in its own menu.
No change to a running game is expected when the cable is connected or disconnected.

## Undo

With games closed, move only the matching example out of the loader's search path. Run this from the same
example directory. If the files differ, inspect the changes before proceeding.

```sh
(
    set -eu
    file="$HOME/.config/protonfixes/localfixes/default.py"
    cmp default.py "$file"
    test ! -e "$file.disabled"
    test ! -L "$file.disabled"
    mv --no-clobber -- "$file" "$file.disabled"
)
```

The next launch uses the GameOS display setting. No reboot is required.

## Developer checks

Run `python3 -I -B test_profile.py` from this directory to exercise the policy and loader interactions with
simulated hardware. The tests do not require a running display server or installed game.
