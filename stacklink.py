#!/usr/bin/env python3
import linux_support
import sys
if "--check" in sys.argv:sys.exit(linux_support.dependencies())
import time, socket, json, psutil, logging, logging.handlers, re
import gi, os, subprocess, pathlib, fcntl
gi.require_version("Gtk","3.0")
from gi.repository import Gtk,GLib,Gdk
base=pathlib.Path.home()/".local/share/StackLink"
app=pathlib.Path(__file__).resolve().parent
updates_enabled=not (app/".git").exists() and os.getenv("STACKLINK_NO_UPDATE")!="1"
def run_update(*args):
    try:
        p=subprocess.run([sys.executable,"-I",str(app/"updater.py"),*args],
                         capture_output=True,text=True)
        return p.stdout.strip() if p.returncode==0 else "error"
    except OSError:return "error"
def apply_update(start,tray=False):
    args=["install",str(os.getpid()),"--start" if start else "--stopped"]
    if tray:args.append("--tray")
    return run_update(*args)=="restart"
base.mkdir(parents=True,exist_ok=True)
if not (base/"devices.json").exists():
    subprocess.run([sys.executable,str(pathlib.Path(__file__).resolve().parent/"setup.py")])
    if not (base/"devices.json").exists():sys.exit()
os.chdir(base)
lock=open("instance.lock","w")
try: fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
except BlockingIOError:
    (base/"show").touch()
    sys.exit()
role=base/"role"
if updates_enabled and (base/"updates").exists() and apply_update("--start" in sys.argv,"--tray" in sys.argv):
    sys.exit()
audit=logging.getLogger("desktop")
handler=logging.handlers.RotatingFileHandler(base/"desktop.log",maxBytes=131072,backupCount=1)
handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s"))
audit.addHandler(handler)
audit.setLevel(logging.INFO)
input_summary="Checking"
def diagnostics(*_):
    dialog=Gtk.Dialog(title="StackLink   /   Diagnostics",transient_for=win,modal=True)
    dialog.set_default_size(680,430)
    dialog.add_button("Close",Gtk.ResponseType.CLOSE)
    scroll=Gtk.ScrolledWindow()
    view=Gtk.TextView(editable=False,monospace=True,wrap_mode=Gtk.WrapMode.WORD_CHAR)
    text="Input   /   "+(input_summary if proc else "Stopped")+"\nDesktop helper   /   "+("Running" if bridge and bridge.poll() is None else "Stopped")
    text+="\n\nIf input is missing, check the other PC is awake and use Re-sync.\nFor missing audio, check both toggles and your output device.\nRetry interrupted transfers when both PCs are online.\n"
    for n in ("diagnostics.log","desktop.log","helper-crash.log"):
        try:
            lines=(base/n).read_text(errors="replace").splitlines()[-24:]
            if lines:text+="\n"+n+"\n"+"\n".join(lines)+"\n"
        except OSError:pass
    view.get_buffer().set_text(text)
    scroll.add(view)
    dialog.get_content_area().pack_start(scroll,True,True,6)
    dialog.show_all()
    dialog.run()
    dialog.destroy()
css=Gtk.CssProvider()
def apply_theme():
    colors=dict(bg="#111A28",button="#263447",text="#E9F1FA",accent="#63E1C0",onButton="#E9F1FA",
                onAccent="#111A28",heading="#63E1C0",surface="#263447",hover="#354960")
    try:
        saved=json.loads((base/"theme.json").read_text())["colors"]
        if all(re.fullmatch("#[0-9A-Fa-f]{6}",saved[k]) for k in colors):colors={k:saved[k] for k in colors}
    except (ValueError,OSError,TypeError,KeyError):pass
    style="""
window,notebook,notebook stack,notebook header,viewport {background:@bg;color:@text;border:none;}
notebook tab {background:@button;margin-right:4px;padding:10px 14px;}
notebook tab label {font:bold 14px sans-serif;color:@onButton;}
notebook tab:checked {background:@accent;}
notebook tab:checked label {color:@onAccent;}
label {color:@text;font:15px sans-serif;}
#title {font:bold 26px sans-serif;}
#state,#tag {color:@heading;font-weight:bold;}
#top,#bottom {background:@surface;color:@text;padding:15px;font:bold 14px sans-serif;}
button {background:@button;color:@onButton;border:none;padding:10px;}
button label {color:@onButton;}
button:hover,notebook tab:hover {background:@hover;}
#role:checked,#toggle,notebook tab:checked:hover {background:@accent;}
#role:checked label,#toggle label {color:@onAccent;font-weight:bold;}
textview text,treeview,entry {background:@surface;color:@text;}
treeview:selected,selection {background:@accent;color:@onAccent;}
"""
    for key,value in colors.items():style=style.replace("@"+key,value)
    css.load_from_data(style.encode())
apply_theme()
Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(),css,800)
win=Gtk.Window(title="StackLink   /   "+socket.gethostname())
icon_path=pathlib.Path(__file__).resolve().with_name("StackLink.png")
if icon_path.exists():win.set_icon_from_file(str(icon_path))
win.set_resizable(False)
box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=10,margin=24)
win.add(box)
def line(text,name=""):
    w=Gtk.Label(label=text,xalign=0.5 if name in ("top","bottom") else 0)
    w.set_name(name)
    box.add(w)
    return w
header=Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL)
box.add(header)
logo=Gtk.Label(label="StackLink",xalign=0)
logo.set_name("title")
header.pack_start(logo,True,True,0)
theme_button=Gtk.Button(label="Themes")
theme_button.connect("clicked",lambda _:setup(theme=True))
header.pack_end(theme_button,False,False,0)
status=line("Stopped","state")
shell=box
book=Gtk.Notebook()
shell.add(book)
pages=[]
for name in ("Main","File Transfers","Monitors","Hardware Info"):
    page=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=12,margin_top=15)
    book.append_page(page,Gtk.Label(label=name))
    pages.append(page)
box=pages[3]
line(socket.gethostname()+"   /   This PC","top")
local=line("Measuring…")
devices=Gtk.Box(orientation=Gtk.Orientation.VERTICAL,spacing=5)
device_scroll=Gtk.ScrolledWindow()
device_scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
device_scroll.set_min_content_height(235)
device_scroll.add(devices)
box.add(device_scroll)
diag=Gtk.Button(label="Diagnostics")
diag.connect("clicked",diagnostics)
box.add(diag)
rows={}
def device(msg):
    ip,name,value=msg.split("\t",2)
    if ip not in rows:
        title=Gtk.Label(xalign=.5)
        title.set_name("bottom")
        data=Gtk.Label(xalign=0)
        for w in (title,data):
            w.set_max_width_chars(62)
            w.set_ellipsize(3)
            devices.add(w)
        rows[ip]=(title,data)
        devices.show_all()
    title,data=rows[ip]
    title.set_text(name)
    data.set_text(value)
box=pages[0]
line(socket.gethostname()+"   /   This PC","tag")
roles=Gtk.Box(spacing=2,homogeneous=True)
master=Gtk.RadioButton.new_with_label_from_widget(None,"Host")
slave=Gtk.RadioButton.new_with_label_from_widget(master,"Client")
for button in (master,slave):
    button.set_mode(False)
    button.set_name("role")
    roles.add(button)
(master if role.exists() and role.read_text().strip()=="server" else slave).set_active(True)
box.add(roles)
line("Use one Host. The keyboard follows the pointer.")
row=Gtk.Box(spacing=10,homogeneous=True)
box.add(row)
toggle=Gtk.Button(label="Start")
toggle.set_name("toggle")
sync=Gtk.Button(label="Re-sync")
row.add(toggle)
row.add(sync)
lock_button=Gtk.Button(label="Lock screen access   /   Windows only")
lock_button.set_sensitive(False)
pair_row=Gtk.Box(spacing=10,homogeneous=True)
pair_button=Gtk.Button(label="Pair PCs")
pair_button.connect("clicked",lambda _:setup())
pair_row.add(pair_button)
pair_row.add(lock_button)
box.add(pair_row)
line("Linux input sharing requires a signed-in session.")
proc=None
delay=0
clipboard_ready=False
clipboard_at=None
has_windows=False
view_mode=None
def end_input():
    global proc
    if proc is not None:
        if proc.poll() is None:
            proc.terminate()
            try:proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
        proc=None
def launch_input():
    global proc,delay
    cfg=base/"pair.conf"
    if master.get_active() and has_windows and not clipboard_ready:
        text,n=re.subn(r"(?m)^enableClipboard=.*$","enableClipboard=false",cfg.read_text())
        if n!=1:raise OSError("Check clipboard config")
        cfg=base/"input-only.conf"
        cfg.write_text(text)
    with open("session.log","w") as log:
        proc=psutil.Popen([linux_support.deskflow(),"server" if master.get_active() else "client","--settings",str(cfg)],stdout=log,stderr=subprocess.STDOUT)
    delay=6
def retry_input():
    audit.info("Refreshing input only")
    end_input()
    try:launch_input()
    except OSError as e:
        endbridge()
        status.set_text(str(e)[:60])
        status.set_visible(True)
        toggle.set_label("Start")
def guard(ready):
    global clipboard_ready,clipboard_at
    if not master.get_active() or not has_windows:return
    if not ready:
        clipboard_at=None
        if clipboard_ready:
            clipboard_ready=False
            retry_input()
    elif not clipboard_ready and clipboard_at is None:clipboard_at=time.monotonic()+3
def stop(*args):
    global recover_at,missing_input,clipboard_ready,clipboard_at
    recover_at=clipboard_at=None
    clipboard_ready=False
    missing_input=0
    end_input()
    endbridge()
    for title,data in rows.values():data.set_text("Paused")
    sound.set_text("Sharing stopped" if master.get_active() else "Audio stopped")
    toggle.set_label("Start")
    status.set_visible(True)
    status.set_text("Stopped")
def start(*args):
    global proc,delay,paired_ips,has_windows
    stop()
    peers=json.loads((base/"devices.json").read_text())[1:]
    has_windows=any(p["os"]=="Windows" for p in peers)
    paired_ips={p["ip"] for p in peers}
    m="server" if master.get_active() else "client"
    try:
        role.write_text(m)
        if not (base/"tls/local.pem").exists(): raise OSError("Pairing missing")
        launch_input()
        startbridge()
        toggle.set_label("Stop")
        status.set_text("Connecting…")
    except OSError as e: status.set_text(str(e)[:42])
def boot_time():
    return time.clock_gettime(time.CLOCK_BOOTTIME)
def update_sleep_base():
    global sleep_base
    sleep_base=boot_time()-time.monotonic()
update_sleep_base()
last_tick=boot_time()
recover_at=None
missing_input=0
def schedule_recovery():
    global recover_at
    if proc is not None and recover_at is None:recover_at=boot_time()+3
def tick():
    global delay,last_recovery,last_tick,missing_input,clipboard_at,clipboard_ready,view_mode,input_summary
    now=boot_time()
    if now-last_tick>8 or now-time.monotonic()-sleep_base>0.75:
        schedule_recovery()
    last_tick=now
    update_sleep_base()
    if (base/"show").exists():
        (base/"show").unlink()
        reveal()
    if bridge and bridge.poll() is not None:
        audit.warning("Helper exited %s",bridge.returncode)
        guard(False)
        if proc is not None:startbridge()
    if bridge:
        mode="view on" if win.get_visible() and book.get_current_page() in (2,3) else "view off"
        if mode!=view_mode:
            sendcmd(mode)
            view_mode=mode
    if clipboard_at is not None and time.monotonic()>=clipboard_at and proc:
        clipboard_at=None
        clipboard_ready=True
        retry_input()
    if proc is None: return True
    if recover_at is not None and now>=recover_at:
        last_recovery=time.monotonic()
        reset()
        return True
    if not master.get_active() and time.monotonic()-pulse>30 and time.monotonic()-last_recovery>45:
        last_recovery=time.monotonic()
        endbridge()
        startbridge()
    if proc.poll() is not None:
        delay-=1
        status.set_text("Retrying in %ds  •  Check KDE permissions"%delay)
        if delay<=0: retry_input()
        return True
    try:
        active=proc.net_connections(kind="tcp") if hasattr(proc,"net_connections") else proc.connections(kind="tcp")
        online={c.raddr.ip.removeprefix("::ffff:") for c in active if c.raddr and c.status=="ESTABLISHED" and (c.laddr.port if master.get_active() else c.raddr.port)==24842}
    except (psutil.Error,OSError):
        status.set_text("Checking connections…")
        status.set_visible(True)
        return True
    count=len(online & paired_ips)
    up=count>0
    summary=", ".join(ip+(" online" if ip in online else " offline") for ip in sorted(paired_ips))
    if summary!=input_summary:
        audit.info("Input: %s",summary)
        input_summary=summary
    if master.get_active():sound.set_text("%d client%s connected"%(count,"" if count==1 else "s"))
    if not master.get_active() and not up and pulse and time.monotonic()-pulse<7:
        missing_input+=1
        if missing_input>=12 and time.monotonic()-last_recovery>45:
            last_recovery=time.monotonic()
            missing_input=0
            retry_input()
    else:missing_input=0
    if master.get_active() and time.monotonic()<sync_until:
        status.set_text(sync_message)
        status.set_visible(True)
        return True
    status.set_text("" if up else "Waiting for peer")
    status.set_visible(not up)
    return True

import base64,threading,urllib.parse
AI=linux_support.indicator()
audio=Gtk.CheckButton()
def audio_label(*args):
    audio.set_label("Receive audio from all Clients" if master.get_active() else "Send this PC's audio to the Host")
def role_changed(button):
    if not button.get_active():return
    audio_label()
    if proc is not None:reset()
    else:role.write_text("server" if master.get_active() else "client")
for button in (master,slave):button.connect("toggled",role_changed)
audio_label()
audio.set_active(not (base/"audio-off").exists())
box.add(audio)
sound=line("0 clients connected" if master.get_active() else "Audio idle")
update_row=Gtk.Box(spacing=10,homogeneous=True)
box.add(update_row)
update_button=Gtk.Button(label="Check for updates")
version_file=app/"VERSION"
installed=version_file.read_text().strip() if version_file.exists() else "development"
update_label=Gtk.Label(label="StackLink "+installed)
update_row.add(update_button)
update_row.add(update_label)
pending_version=None
def update_result(result):
    global pending_version
    update_button.set_sensitive(True)
    update_button.set_label("Check for updates")
    if result.startswith("ready "):
        pending_version=result.split()[1]
        update_button.set_label("Update now • "+pending_version)
        update_label.set_text("Installs at next launch")
    elif result=="current":update_label.set_text("Up to date • "+installed)
    elif result=="failed":update_label.set_text("Update failed. Retry manually.")
    else:update_label.set_text("Check failed. Try again later.")
    return False
def check_update(button=None):
    global pending_version
    if not updates_enabled or not update_button.get_sensitive():return False
    if pending_version:
        if button is None:return False
        if editor is not None:
            update_label.set_text("Close the editor first")
            return False
        dialog=Gtk.MessageDialog(transient_for=win,modal=True,message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO,text="Restart StackLink to install "+pending_version+"?")
        dialog.format_secondary_text("Finish file transfers first. Sharing will pause briefly.")
        answer=dialog.run()
        dialog.destroy()
        if answer==Gtk.ResponseType.YES:
            if apply_update(proc is not None):win.destroy()
            else:
                pending_version=None
                update_result("failed")
        return False
    update_button.set_sensitive(False)
    update_button.set_label("Checking GitHub…")
    def background():
        result=run_update("check","--manual" if button else "--auto")
        GLib.idle_add(update_result,result)
    threading.Thread(target=background,daemon=True).start()
    return False
update_button.connect("clicked",check_update)
update_button.set_sensitive(updates_enabled)
if updates_enabled:
    GLib.timeout_add_seconds(6,check_update)
    GLib.timeout_add_seconds(21600,lambda:check_update() or True)
else:update_label.set_text("Source checkout • manual updates")
box=pages[1]
line("Send files","tag")
drop=Gtk.Button(label="Drop files or folders here to choose a PC")
drop.set_size_request(-1,112)
drop.drag_dest_set(Gtk.DestDefaults.ALL,[],Gdk.DragAction.COPY)
drop.drag_dest_add_uri_targets()
box.add(drop)
filelabel=line("Ready for transfers")
line("Inbox","tag")
line("~/Downloads/StackLink")
actions=Gtk.Box(spacing=10,homogeneous=True)
box.add(actions)
def addbtn(text,fn):
    b=Gtk.Button(label=text)
    b.connect("clicked",lambda _:fn())
    actions.add(b)
addbtn("Open inbox",lambda:subprocess.Popen(["xdg-open",str(pathlib.Path.home()/"Downloads/StackLink")]))
box=pages[2]
line("Monitor arrangement","tag")
layout=line("")
layout.set_max_width_chars(62)
layout.set_ellipsize(3)
def refresh_layout(*args):
    try:
        cards=json.loads((base/"devices.json").read_text())
        cache=base/"screens.json"
        try:
            import time
            data=json.loads(cache.read_text()) if time.time()-cache.stat().st_mtime<16 else {}
            for c in cards:
                if not c.get("inches") or c.get("autoInches"):
                    val=data.get(c["ip"]+"-diag")
                    if val:c["inches"]=float(val)
                parts=data.get(c["ip"],"").split("x")
                if not c.get("fixedSize") and len(parts)==2 and all(n.isdigit() and 100<=int(n)<=65536 for n in parts):c["size"]=list(map(int,parts))
        except Exception:pass
        layout.set_text("\n\n".join("%s   /   %d × %d%s    •    Column %d, row %g"%(c["name"],*c["size"],(" • %g in"%c["inches"]) if "inches" in c else "",c["x"]+1,c["y"]+1+c.get("rowOffset",0)) for c in sorted(cards,key=lambda c:(c["y"],c["x"]))))
    except Exception:layout.set_text("Layout unavailable")
book.connect("switch-page",refresh_layout)
def update_monitors():
    if win.get_visible() and book.get_current_page()==2:refresh_layout()
    return True
GLib.timeout_add_seconds(4,update_monitors)
refresh_layout()
line("Arrange displays on the Host. Add PCs from Main.")
line("After saving changes, select Re-sync on Main.")
editor=None
def setup(layout_only=False,theme=False):
    global editor
    if editor is not None:return
    editor=subprocess.Popen([sys.executable,str(app/"setup.py")]+(["--themes"] if theme else ["--layout"] if layout_only else []))
    theme_button.set_sensitive(False)
    pair_button.set_sensitive(False)
    actions.set_sensitive(False)
    def wait_editor():
        global editor
        if editor.poll() is None:return True
        editor=None
        theme_button.set_sensitive(True)
        if theme:apply_theme()
        pair_button.set_sensitive(True)
        actions.set_sensitive(True)
        refresh_layout()
        return False
    GLib.timeout_add(600,wait_editor)
actions=Gtk.Box(spacing=10,homogeneous=True)
box.add(actions)
addbtn("Edit monitor layout",lambda:setup(True))
box=shell
for l in (sound,filelabel,local):
    l.set_max_width_chars(62)
    l.set_ellipsize(3)
bridge=None
pulse=last_recovery=sync_until=0
receipt=sync_message=""
def handle_control(p,key,msg):
    global receipt,sync_message,sync_until,pulse
    if p!=bridge or proc is None:return
    if key=="desktops":guard(msg=="ready")
    elif key=="pulse":pulse=time.monotonic()
    elif key=="recover" and not master.get_active():schedule_recovery()
    elif key=="resync" and not master.get_active() and receipt!=msg and len(msg)==32 and all(x in "0123456789abcdef" for x in msg):
        receipt=msg
        reset()
    elif key=="syncstatus" and master.get_active():
        sync_message=msg
        sync_until=time.monotonic()+10
def readpipe(p):
    for raw in p.stdout:
        key,_,msg=raw.strip().partition(" ")
        if p!=bridge:continue
        if key in ("resync","pulse","syncstatus","recover","desktops"):GLib.idle_add(handle_control,p,key,msg)
        elif key=="device":GLib.idle_add(device,msg)
        elif key in fields:GLib.idle_add(fields[key].set_text,msg)
fields={"local":local,"sound":sound,"file":filelabel}
def startbridge():
    global bridge,pulse,view_mode
    view_mode=None
    pulse=time.monotonic()
    if bridge and bridge.poll() is None:return
    bridge=subprocess.Popen([sys.executable,"-u",str(app/"bridge.py")],env=dict(os.environ,STACKLINK_RECEIPT=receipt),stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True)
    threading.Thread(target=readpipe,args=(bridge,),daemon=True).start()
def endbridge():
    global bridge
    if bridge:
        try:bridge.stdin.close()
        except OSError:pass
        try:bridge.wait(4.5)
        except subprocess.TimeoutExpired:
            audit.warning("Helper stop timed out")
            bridge.kill()
            bridge.wait()
        if bridge.returncode:audit.warning("Helper exit %s",bridge.returncode)
        bridge=None
def reset(*args):
    stop()
    start()
    if args and master.get_active() and bridge:sendcmd("resync")
def sendcmd(cmd):
    if not bridge:
        if cmd=="off":(base/"audio-off").touch()
        elif cmd=="on":(base/"audio-off").unlink(missing_ok=True)
        else:filelabel.set_text("Start StackLink before sending.")
    if bridge and bridge.poll() is None:
        try:
            bridge.stdin.write(cmd+"\n")
            bridge.stdin.flush()
        except OSError:audit.warning("Helper unavailable")
audio.connect("toggled",lambda b:sendcmd("on" if b.get_active() else "off"))
def receive(widget,ctx,x,y,data,info,t):
    uris=data.get_uris()
    dialog=Gtk.Dialog(title="Send to which PC?",transient_for=win,modal=True)
    dialog.add_button("Cancel",Gtk.ResponseType.CANCEL)
    for i,(ip,(title,_)) in enumerate(rows.items()):
        b=Gtk.Button(label=title.get_text()+"   ("+ip+")")
        b.connect("clicked",lambda _,addr=ip:dialog.response(choices.index(addr)+1))
        dialog.get_content_area().add(b)
    choices=list(rows)
    dialog.show_all()
    result=dialog.run()
    dialog.destroy()
    if result<=0:return
    dest=choices[result-1]
    for u in uris:
        url=urllib.parse.urlparse(u)
        if url.scheme=="file" and not url.netloc:
            sendcmd("drop "+dest+" "+base64.b64encode(urllib.parse.unquote(url.path).encode()).decode())
drop.connect("drag-data-received",receive)
def reveal(*args):
    win.show_all()
    win.deiconify()
    win.present()
icon=AI.Indicator.new("stacklink",str(icon_path) if icon_path.exists() else "input-mouse",AI.IndicatorCategory.APPLICATION_STATUS) if AI else None
menu=Gtk.Menu()
for text,fn in [("Open StackLink",reveal),("Re-sync",reset),("Pair PCs",lambda _:setup()),("Exit",lambda _:win.destroy())]:
    item=Gtk.MenuItem(label=text)
    item.connect("activate",fn)
    menu.append(item)
menu.show_all()
if icon:
    icon.set_menu(menu)
    icon.set_status(AI.IndicatorStatus.ACTIVE)
def tray_connected():
    return icon is not None and icon.get_property("connected")
def hide(*args):
    if tray_connected():
        win.hide()
        return True
    return False
def state(w,e):
    if e.new_window_state&Gdk.WindowState.ICONIFIED and tray_connected():
        w.hide()
    return False
win.connect("delete-event",hide)
win.connect("window-state-event",state)
def traystart():
    if tray_connected():win.hide()
    return False
if "--tray" in sys.argv:GLib.timeout_add(2000,traystart)

def close(*args):
    stop()
    Gtk.main_quit()
toggle.connect("clicked",lambda _:start() if proc is None else stop())
sync.connect("clicked",reset)
win.connect("destroy",close)
GLib.timeout_add_seconds(1,tick)
win.show_all()
if "--start" in sys.argv: start()
Gtk.main()
