from pathlib import Path
import json,time,tempfile,re
s=Path("./setup.py").read_text(encoding="utf8")
exec(s[s.index("def sync_displays"):s.index("\nsync_displays()")])
def remote_session():return False
def resolution():return [5120,1440]
class mb:
    def showinfo(*args):pass
def draw():pass
with tempfile.TemporaryDirectory(dir=".") as temp:
 base=Path(temp)
 me=dict(ip="local",name="local",size=[1600,900])
 tv=dict(ip="tv",name="TV",size=[3840,2160],inches=60)
 cards=[me,tv]
 for mode,want in [("remote",[3840,2160]),("2560x1440",[2560,1440]),("3840x2160",[3840,2160]),("unavailable",[3840,2160])]:
    (base/"screens.json").write_text(json.dumps({"tv":mode}))
    sync_displays(True)
    assert tv["size"]==want and tv["inches"]==60 and me["size"]==[5120,1440]
 print("Remote, live changes and fallback passed")
