"""Linux desktop integration shared by pairing, the dashboard and the bridge."""
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path


def deskflow():
    override = os.environ.get("STACKLINK_DESKFLOW_CORE")
    if override:
        if Path(override).is_absolute() and Path(override).is_file() and os.access(override, os.X_OK):
            return override
        raise FileNotFoundError("Check STACKLINK_DESKFLOW_CORE")
    for path in ("deskflow-core", "/usr/local/bin/deskflow-core", "/usr/bin/deskflow-core",
                 "/usr/libexec/deskflow/deskflow-core", "/opt/deskflow/bin/deskflow-core"):
        found = shutil.which(path)
        if found and os.path.isabs(found):
            return found
    raise FileNotFoundError("Install Deskflow with deskflow-core")


def indicator():
    import gi
    from importlib import import_module
    for name in ("AyatanaAppIndicator3", "AppIndicator3"):
        try:
            gi.require_version(name, "0.1")
            return import_module("gi.repository." + name)
        except (ImportError, ValueError):
            continue
    return None


def dependencies():
    import importlib
    missing = []
    for name in ("gi", "psutil", "tkinter"):
        try:
            module = importlib.import_module(name)
            if name == "gi":
                module.require_version("Gtk", "3.0")
                importlib.import_module("gi.repository.Gtk")
        except (ImportError, ValueError):
            missing.append("PyGObject + GTK 3" if name == "gi" else name)
    try:
        print("Deskflow engine:", deskflow())
    except OSError as exc:
        missing.append(str(exc))
    if not shutil.which("openssl"):
        missing.append("openssl")
    if sys.version_info < (3, 10):
        missing.append("Python 3.10+")
    for tool in ("pactl", "parec", "pacat", "xdg-open"):
        if not shutil.which(tool):
            print("Optional tool missing:", tool)
    if missing:
        print("Required:", ", ".join(missing))
        return 1
    print("Tray:", "indicator available" if indicator() else "normal window")
    print("Required components found. Test input permissions in your graphical session.")
    return 0


def kscreen():
    outputs = json.loads(subprocess.check_output(
        ["kscreen-doctor", "-j"], timeout=3, stderr=subprocess.DEVNULL))["outputs"]
    d = min((x for x in outputs if x["enabled"]), key=lambda x: x.get("priority", 1))
    mode = next(m["size"] for m in d["modes"] if m["id"] == d["currentModeId"])
    mm = d.get("sizeMM") or {}
    return mode["width"], mode["height"], mm.get("width", 0), mm.get("height", 0)


def xrandr():
    report = subprocess.check_output(["xrandr", "--current"], text=True,
                                     timeout=3, stderr=subprocess.DEVNULL,
                                     env=dict(os.environ, LC_ALL="C"))
    outputs = re.findall(r"^\S+ connected (primary )?(\d+)x(\d+)[+-]\d+[+-]\d+(.*)$", report, re.M)
    primary, width, height, tail = max(outputs, key=lambda d: bool(d[0]))
    size = re.search(r"(\d+)mm x (\d+)mm", tail)
    return (int(width), int(height), *(map(int, size.groups()) if size else (0, 0)))


def gnome():
    from gi.repository import Gio, GLib
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    result = bus.call_sync("org.gnome.Mutter.DisplayConfig", "/org/gnome/Mutter/DisplayConfig",
                           "org.gnome.Mutter.DisplayConfig", "GetCurrentState", None,
                           None, Gio.DBusCallFlags.NO_AUTO_START, 2000, None)
    _, physical, logical, _ = result.unpack()
    display = max(logical, key=lambda m: m[4])
    monitor = next(m for m in physical if m[0] == display[5][0])
    mode = next(m for m in monitor[1] if m[-1].get("is-current"))
    w, h = mode[1:3]
    if display[3] % 2:
        w, h = h, w
    return w, h, 0, 0


def gtk_screen():
    import gi
    gi.require_version("Gdk", "3.0")
    from gi.repository import Gdk
    display = Gdk.Display.get_default() or Gdk.Display.open(None)
    monitor = display.get_primary_monitor() or display.get_monitor(0)
    geom = monitor.get_geometry()
    scale = monitor.get_scale_factor()
    return geom.width * scale, geom.height * scale, monitor.get_width_mm(), monitor.get_height_mm()


_latest = None
_stamp = 0


def screen():
    global _latest, _stamp
    if _latest and time.monotonic() - _stamp < 1:
        return _latest
    desktop = os.getenv("XDG_CURRENT_DESKTOP", "").lower()
    readers = []
    if "kde" in desktop or not desktop:
        readers.append(kscreen)
    if "gnome" in desktop:
        readers.append(gnome)
    if os.getenv("XDG_SESSION_TYPE") != "wayland" and not os.getenv("WAYLAND_DISPLAY"):
        readers.append(xrandr)
    for read in readers + [gtk_screen]:
        try:
            result = read()
            if all(100 <= n <= 65536 for n in result[:2]):
                _latest, _stamp = result, time.monotonic()
                return result
        except Exception:
            continue
    raise RuntimeError("No active display detected")
