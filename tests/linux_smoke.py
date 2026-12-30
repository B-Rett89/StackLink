"""Run under a graphical Linux session or xvfb-run. No input engine is started."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
from unittest.mock import patch

if not sys.platform.startswith("linux"):
    raise SystemExit("This smoke test requires Linux.")
app = Path(sys.argv[1] if len(sys.argv)>1 else ".").resolve()
sys.path.insert(0,str(app))
import linux_support as support

with patch.object(support.subprocess,"check_output",return_value=(
        "HDMI-1 connected 1920x1080+0+0 480mm x 270mm\n"
        "DP-1 connected primary 2560x1440-2560+0 (normal) 597mm x 336mm\n")):
    assert support.xrandr()==(2560,1440,597,336)

with tempfile.TemporaryDirectory() as tmp:
    with patch.dict(os.environ, HOME=tmp, STACKLINK_DESKFLOW_CORE=sys.executable):
        assert support.deskflow()==sys.executable
    try:
        with patch.dict(os.environ,STACKLINK_DESKFLOW_CORE="relative"):
            support.deskflow()
    except FileNotFoundError:
        pass
    else:
        raise AssertionError("relative override accepted")
    os.environ["HOME"]=tmp
    home=Path(tmp)/".local/share/StackLink"
    def identity(profile):
        raw=subprocess.check_output([sys.executable,str(app/"setup.py"),"--card"],
             env=dict(os.environ,HOME=str(profile)),stderr=subprocess.DEVNULL,timeout=25)
        return json.loads(raw)
    a=identity(tmp)
    b=identity(Path(tmp)/"other")
    assert a["os"]==b["os"]=="Linux" and a["cert"]!=b["cert"]
    b.update(name="OtherDesktop",ip="192.0.2.33",x=3,y=1,os="Arch")
    (home/"peer.card").write_text(json.dumps(b))
    subprocess.run([sys.executable,str(app/"setup.py"),"--init"],check=True,stdout=subprocess.DEVNULL,timeout=25)
    assert (home/"pair.conf").exists()
    import tkinter
    old=os.getcwd()
    sys.argv=[str(app/"setup.py")]
    with patch.object(tkinter.Tk,"mainloop",lambda root:root.update_idletasks()):
        editor=runpy.run_path(sys.argv[0],run_name="__main__")
        assert editor["me"]["os"]=="Linux"
        assert editor["peers"].size()==1
        editor["root"].destroy()
    import gi
    gi.require_version("Gtk","3.0")
    from gi.repository import Gtk,GLib
    seen=[]
    def check_window():
        for w in Gtk.Window.list_toplevels():
            if w.get_visible() and "StackLink" in (w.get_title() or ""):
                seen.append(True)
                w.destroy()
                return False
        Gtk.main_quit()
        return False
    sys.argv=[str(app/"stacklink.py")]
    with patch.object(support,"indicator",return_value=None):
        GLib.timeout_add(300,check_window)
        state=runpy.run_path(sys.argv[0],run_name="__main__")
        assert seen and not state["tray_connected"]()
    os.chdir(old)
    print("Display, engine path, Linux identity, legacy pairing, editor and tray-free GTK startup passed.")
