"""SuiPlay0X1. Select the Gamescope game display once per GE-Proton launch."""
import os
from pathlib import Path
import subprocess
import sys


# ProtonFixes selects one default. Preserve the bundled early/main defaults
# for the selected store. It loads each title-specific fix separately.
if __name__ != "__main__":
    from inspect import signature
    from protonfixes.config import config
    from protonfixes.fix import _run_fix
    from protonfixes.logger import log

    try:
        signature(_run_fix).bind("0", "early", default=True, local=False)
    except (TypeError, ValueError) as error:
        # This version's loader falls back to its stock default on ImportError.
        raise ImportError("Incompatible ProtonFixes loader") from error


def early_with_id(game_id):
    if config.main.enable_global_fixes:
        _run_fix(game_id, "early", default=True, local=False)


def main_with_id(game_id):
    if config.main.enable_global_fixes:
        _run_fix(game_id, "main", default=True, local=False)
    if not game_id or game_id == "winetricks-gui" or os.geteuid() == 0:
        return
    if os.environ.get("DISPLAY") not in (":1", ":1.0"):
        log.info("SuiPlay display skipped outside game display 1")
        return

    # Isolate the display client. No shell, inherited preload or remote bus.
    keys = ("HOME", "DISPLAY", "XAUTHORITY", "XDG_RUNTIME_DIR", "DBUS_SESSION_BUS_ADDRESS")
    env = {k: os.environ[k] for k in keys if k in os.environ}
    try:
        result = subprocess.run(
            ["/usr/bin/python3", "-I", "-B", str(Path(__file__).resolve()), "--choose-size"],
            cwd="/", env=env, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=4, text=True)
        log.info("SuiPlay display " + (result.stdout.strip() if result.returncode == 0 else "unavailable"))
    except (OSError, subprocess.SubprocessError):
        log.warn("SuiPlay display unavailable, keeping GameOS defaults")


def select_mode():
    import ctypes as c
    import time
    if os.geteuid() == 0:
        return "skipped for privileged user"
    if Path("/sys/class/dmi/id/product_name").read_text().strip() != "SuiPlay0X1":
        return "skipped on other device"
    power = Path("/sys/class/power_supply/ACAD/online").read_text().strip()
    if power not in ("0", "1") or os.getenv("DISPLAY") not in (":1", ":1.0"):
        return "unknown power or display"
    address = os.getenv("DBUS_SESSION_BUS_ADDRESS", "")
    if not address.startswith("unix:") or ";" in address:
        return "no local session bus"
    width, height = (1920, 1200) if power == "1" else (1280, 800)
    mode = ("AC" if power == "1" else "battery") + f" {width}x{height}"

    def at_target():
        info = subprocess.check_output(["/usr/bin/xrandr", "--current"], timeout=1)
        return f"gamescope connected {width}x{height}+".encode() in info

    if at_target():
        return mode + " already active"

    # The Steam runtime ships GLib/GIO, but no busctl or gdbus program.
    lib = Path("/usr/lib/x86_64-linux-gnu/libgio-2.0.so.0")
    gio = c.CDLL(str(lib) if lib.is_file() else "/usr/lib64/libgio-2.0.so.0")
    ptr, string, num = c.c_void_p, c.c_char_p, c.c_int

    def bind(name, result, *args):
        func = getattr(gio, name)
        func.restype, func.argtypes = result, args
        return func

    bus = bind("g_bus_get_sync", ptr, num, ptr, ptr)(2, None, None)  # session bus
    if not bus:
        return "session bus unavailable"
    variant = bind("g_variant_new", ptr, string)
    call = bind("g_dbus_connection_call_sync", ptr, ptr, string, string, string,
                string, ptr, ptr, num, num, ptr, ptr)
    render = bind("g_variant_print", ptr, ptr, num)
    free = bind("g_free", None, ptr)
    unref = bind("g_variant_unref", None, ptr)
    primary = b"org.shadowblip.Gamescope.XWayland.Primary"

    def request(server, interface, method, params):
        path = b"/org/shadowblip/Gamescope/XWayland" + server
        reply = call(bus, b"org.shadowblip.Gamescope", path, interface, method,
                     params, None, 1, 600, None, None)  # never auto-start a service
        if not reply:
            return None
        text = render(reply, 0)
        value = c.string_at(text)
        free(text)
        unref(reply)
        return value

    def get(server, interface, key):
        return request(server, b"org.freedesktop.DBus.Properties", b"Get",
                       variant(b"(ss)", interface, key))

    if get(b"0", primary, b"IsDisplayExternal") != b"(<false>,)":
        return "external or unknown display, no override"
    if get(b"1", b"org.shadowblip.Gamescope.XWayland", b"Name") != b"(<':1'>,)":
        return "unrecognized game display, no override"
    # Server 1 is the game. Leave UI server 0 alone. No supersampling.
    args = variant(b"(uuuu)", 1, width, height, 0)
    if request(b"0", primary, b"SetModeControl", args) != b"()":
        return "Gamescope mode request failed"
    for _ in range(8):
        time.sleep(0.05)
        if at_target():
            return mode + " applied"
    return mode + " not confirmed"


if __name__ == "__main__" and sys.argv[1:] == ["--choose-size"]:
    print(select_mode())
