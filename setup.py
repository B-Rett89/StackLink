import math,time,sys,os,json,ssl,hashlib,ipaddress,re,subprocess,socket,datetime,tempfile
from pathlib import Path
import tkinter as tk
from tkinter import filedialog as fd,messagebox as mb
win=os.name=="nt"
base=(Path(os.environ["LOCALAPPDATA"]) if win else Path.home()/".local/share")/"StackLink"
base.mkdir(exist_ok=True,parents=True)
tls=base/"tls"
tls.mkdir(exist_ok=True,mode=0o700)
pem=tls/"local.pem"
db=base/"devices.json"
def identity():
    if not pem.exists():
        cn="StackLink-"+os.urandom(12).hex()
        if win:
            from cryptography import x509
            from cryptography.hazmat.primitives import hashes,serialization as enc
            from cryptography.hazmat.primitives.asymmetric import rsa
            key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
            subject=x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME,cn)])
            now=datetime.datetime.now(datetime.timezone.utc)
            cert=x509.CertificateBuilder().subject_name(subject).issuer_name(subject).public_key(key.public_key()).serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=10)).not_valid_after(now+datetime.timedelta(days=730)).sign(key,hashes.SHA256())
            pem.write_bytes(cert.public_bytes(enc.Encoding.PEM)+key.private_bytes(enc.Encoding.PEM,enc.PrivateFormat.TraditionalOpenSSL,enc.NoEncryption()))
        else:
            with tempfile.TemporaryDirectory() as d:
                subprocess.run(["openssl","req","-newkey","rsa:3072","-nodes","-x509","-days","730","-subj","/CN="+cn,"-keyout",d+"/key","-out",d+"/crt"],check=True)
                pem.touch(mode=0o600)
                pem.write_bytes(Path(d+"/crt").read_bytes()+Path(d+"/key").read_bytes())
    return pem.read_text().split("-----END CERTIFICATE-----")[0]+"-----END CERTIFICATE-----\n"
def remote_session():
    if not win:return False
    import ctypes
    return bool(ctypes.windll.user32.GetSystemMetrics(0x1000)) or os.getenv("SESSIONNAME","").upper().startswith("RDP-")
def resolution():
    if win:
        import ctypes
        u=ctypes.windll.user32
        u.SetProcessDPIAware()
        return [u.GetSystemMetrics(0),u.GetSystemMetrics(1)]
    try:
        from linux_support import screen
        return list(screen()[:2])
    except Exception:
        if "root" in globals():return [root.winfo_screenwidth(),root.winfo_screenheight()]
        raise RuntimeError("Run pairing in your Linux desktop session.")
def fingerprint(d):return hashlib.sha256(ssl.PEM_cert_to_DER_cert(d["cert"])).hexdigest()
def check(d):
    if not re.fullmatch("[A-Za-z][A-Za-z0-9_-]{0,30}",d["name"]):raise ValueError("Use a short unique PC name starting with a letter, with no spaces.")
    ipaddress.IPv4Address(d["ip"])
    if "inches" in d and (type(d["inches"]) not in (float,int) or not 1<=d["inches"]<=1000):raise ValueError("Invalid screen diagonal")
    if type(d.get("autoInches",False))!=bool:raise ValueError("Invalid diagonal setting")
    if type(d.get("fixedSize",False))!=bool:raise ValueError("Invalid display setting")
    if d["os"] not in ["Windows","Linux","Arch"] or len(d["size"])!=2 or not all(type(n)==int and 100<=n<=65536 for n in d["size"]):raise ValueError("Invalid display")
    if not re.fullmatch(r"-----BEGIN CERTIFICATE-----\s+[a-zA-Z0-9+/=\s]+-----END CERTIFICATE-----\s*",d["cert"]):raise ValueError("Invalid pairing file")
    return fingerprint(d)
def localip():
    try:
        with socket.socket(socket.AF_INET,socket.SOCK_DGRAM) as sock:
            sock.connect(("192.0.2.1",80))
            return sock.getsockname()[0]
    except Exception:return "127.0.0.1"
platform="Windows" if win else "Linux"
def detected():
    name=re.sub("[^A-Za-z0-9_-]","-",socket.gethostname().split(".")[0])
    return (name if re.match("[A-Za-z]",name) else "PC-"+name)[:31]
def seed(name,addr,x,y):
    return dict(name=name,ip=addr,os=platform,cert=identity(),size=resolution(),x=x,y=y)
def writeconfig(cards):
    me,*others=cards
    if not others:raise ValueError("Find another PC or open its pairing file first.")
    for k in ("name","ip"):
        if len(set(c[k].lower() for c in cards))!=len(cards):raise ValueError("PC names and addresses must be unique.")
    if len({check(d) for d in cards})!=len(cards):raise ValueError("Duplicate certificate")
    def row(c):return c["y"]+c.get("rowOffset",0)
    for c in cards:
        if c.get("rowOffset",0) not in (0,-.5,.5) or not 0<=row(c)<=4:raise ValueError("Move the display inside the grid.")
        if any(d is not c and d["x"]==c["x"] and abs(row(c)-row(d))<1 for d in cards):
            raise ValueError("Leave at least one row between displays in the same column.")
    edges={c["name"]:[] for c in cards}
    lines=["section: links"]
    # Split a side only where two neighboring displays share it.
    def neighbors(c,dx):
        return sorted((d for d in cards if d["x"]==c["x"]+dx and abs(row(c)-row(d))<1),key=row)
    def interval(adj,target):
        if len(adj)<2:return ""
        return "(0,50)" if target is adj[0] else "(50,100)"
    for c in cards:
        n=c["name"]
        lines.append("    "+n+":")
        for side,dx in (("left",-1),("right",1)):
            adj=neighbors(c,dx)
            for d in adj:
                edges[n].append(d["name"])
                lines.append("        "+side+interval(adj,d)+" = "+d["name"]+interval(neighbors(d,-dx),c))
        for side,dy in (("up",-1),("down",1)):
            for d in cards:
                if d["x"]==c["x"] and row(d)==row(c)+dy:
                    edges[n].append(d["name"])
                    lines.append("        "+side+" = "+d["name"])
    seen={me["name"]}
    for _ in cards:seen.update(v for n in list(seen) for v in edges[n])
    if len(seen)!=len(cards):raise ValueError("Move each display next to another. Touching corners do not connect.")
    layout="\n".join(lines+["end","section: options","end",""])
    peer=others[0]
    cfg=f"""[core]
computerName={me['name']}
port=24842
interface={me['ip']}
[client]
remoteHost={peer['ip']}
[security]
tlsEnabled=true
checkPeerFingerprints=true
certificate={pem.as_posix()}
[server]
externalConfig=true
externalConfigFile={(base/'layout.conf').as_posix()}
enableClipboard=true
clipboardSize=4096
enableHeartbeat=true
heartbeat=2000
"""
    for d in cards:cfg+=f"[computer_{d['name']}]\nname={d['name']}\n"
    def write(p,s):
        t=p.with_suffix(".tmp-"+p.name)
        t.write_text(s,encoding="utf8")
        t.replace(p)
    write(base/"layout.conf",layout)
    write(tls/"trusted-clients","".join("v2:sha256:"+fingerprint(p)+"\n" for p in others))
    write(tls/"trusted-servers","v2:sha256:"+fingerprint(peer)+"\n")
    if not win and peer["os"]=="Windows":write(tls/"windows.crt",peer["cert"])
    write(base/"pair.conf",cfg)
    write(db,json.dumps(cards,indent=2))
def public(d):return {k:d[k] for k in ["name","ip","size","os","cert","inches","autoInches","fixedSize"] if k in d}

PORT=24844
MAGIC=b"StackLink-LAN-1\0"
def beacon(card):
    check(card)
    header=json.dumps([card[k] for k in ("name","os","size")],separators=(",",":")).encode()
    data=MAGIC+header+b"\0"+ssl.PEM_cert_to_DER_cert(card["cert"])
    if len(data)>1400:raise ValueError("Certificate too large for discovery. Pair using a file.")
    return data

def read_beacon(data,source,network):
    addr,port=source
    if port!=PORT or len(data)>1400 or not data.startswith(MAGIC):return
    ip=ipaddress.IPv4Address(addr)
    if ip not in network or ip in (network.network_address,network.broadcast_address):return
    header,der=data[len(MAGIC):].split(b"\0",1)
    if len(header)>128 or not der:return
    fields=json.loads(header.decode("ascii"))
    if type(fields)!=list or len(fields)!=3 or type(fields[2])!=list:return
    d=dict(name=fields[0],os=fields[1],size=fields[2],ip=addr,cert=ssl.DER_cert_to_PEM_cert(der))
    check(d)
    return d

def match_code(a,b):
    # Bind both identities and addresses, independent of which PC opened the dialog.
    ids=sorted([c["name"],c["ip"],fingerprint(c)] for c in (a,b))
    digest=hashlib.sha256(json.dumps(ids).encode()).hexdigest().upper()
    return "  ".join(digest[i:i+4] for i in range(0,24,4))

class Nearby:
    def __init__(self,card):
        import psutil
        self.card=card.copy()
        self.packet=beacon(card)
        self.fp=fingerprint(card)
        ip=card["ip"]
        mask=next((a.netmask for group in psutil.net_if_addrs().values() for a in group
                   if a.family==socket.AF_INET and a.address==ip and a.netmask),None)
        if not mask or ipaddress.IPv4Address(ip).is_loopback:
            raise ValueError("Enter this PC’s current LAN IPv4 address first.")
        self.net=ipaddress.IPv4Network((ip,mask),strict=False)
        if not 1<=self.net.prefixlen<=30:raise ValueError("Pair using files on this network.")
        self.sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
        try:
            self.sock.setsockopt(socket.SOL_SOCKET,socket.SO_BROADCAST,1)
            self.sock.setsockopt(socket.IPPROTO_IP,socket.IP_TTL,1)
            self.sock.bind(("",PORT))
            self.sock.setblocking(False)
        except OSError:
            self.sock.close()
            raise
        self.seen={}
        self.next_send=0
        self.deadline=time.monotonic()+120
    def poll(self):
        now=time.monotonic()
        if now>=self.deadline:
            self.sock.close()
            self.seen.clear()
            return []
        if now>=self.next_send:
            self.sock.sendto(self.packet,(str(self.net.broadcast_address),PORT))
            self.next_send=now+2
        self.seen={k:v for k,v in self.seen.items() if now-v[0]<8}
        for _ in range(16):
            try:data,src=self.sock.recvfrom(1500)
            except BlockingIOError:break
            except (ConnectionResetError,OverflowError):continue
            except OSError as e:
                if getattr(e,"winerror",0)==10040:continue
                raise
            if src[0]==self.card["ip"]:continue
            try:
                d=read_beacon(data,src,self.net)
                if not d:continue
                fp=fingerprint(d)
                if fp==self.fp or (fp not in self.seen and len(self.seen)>=32):continue
                self.seen[fp]=(now,d)
            except (ValueError,TypeError,RecursionError):continue
        return [d for _,d in self.seen.values()]
# The editor and pairing window share one palette. Both dashboards read the
# derived colors so the same choices render consistently across toolkits.
PRESETS={
    "Classic": ("#111A28","#E9F1FA","#263447","#63E1C0"),
    "Daylight":("#F6F8FC","#172845","#DFE7F6","#2455C3"),
    "Midnight":("#080C14","#E5F1FF","#192C45","#59B6FF"),
    "Orchid":  ("#21172D","#F5EBFF","#432E54","#D1A1FF"),
    "Ember":   ("#241B1A","#FFF1E6","#49302B","#FF996B"),
    "Sage":    ("#EFF3EB","#20392F","#D3E3D4","#22644F"),
}
theme_path=base/"theme.json"

def rgb(color):
    return [int(color[i:i+2],16) for i in (1,3,5)]

def mix(a,b,amount):
    return "#%02X%02X%02X"%tuple(round(x+(y-x)*amount) for x,y in zip(rgb(a),rgb(b)))

def contrast(a,b):
    def light(c):
        channels=[x/255 for x in rgb(c)]
        return sum(w*(s/12.92 if s<=.04045 else ((s+.055)/1.055)**2.4)
                   for s,w in zip(channels,(.2126,.7152,.0722)))
    x,y=sorted([light(a),light(b)])
    return (y+.05)/(x+.05)

def valid_colors(values):
    return isinstance(values,(list,tuple)) and len(values)==4 and all(
        isinstance(v,str) and re.fullmatch("#[0-9a-fA-F]{6}",v) for v in values)

def palette(values):
    bg,text,button,accent=values
    def readable(fill,preferred):
        if contrast(fill,preferred)>=4.5:return preferred
        return max(("#000000","#FFFFFF"),key=lambda c:contrast(c,fill))
    def tint(fill,other,weight):
        while weight>.005 and contrast(mix(fill,other,weight),text)<4.5:weight/=2
        return mix(fill,other,weight) if weight>.005 else fill
    surface=tint(bg,button,.55)
    return dict(bg=bg,text=text,button=button,accent=accent,onButton=readable(button,text),
        onAccent=readable(accent,bg),heading=accent if contrast(bg,accent)>=4.5 else text,
        surface=surface,grid=mix(bg,text,.24),local=tint(bg,accent,.25),
        remote=tint(surface,text,.08),outline=mix(text,bg,.32),
        hover=mix(button,readable(button,text),.08))

def load_theme():
    try:
        obj=json.loads(theme_path.read_text(encoding="utf8"))
        custom=obj.get("custom")
        if not valid_colors(custom) or contrast(*custom[:2])<4.5:custom=None
        name=obj["name"]
        if name in PRESETS or (name=="Custom" and custom):return name,custom
    except (OSError,ValueError,TypeError,AttributeError,KeyError):pass
    return "Classic",None

def save_theme(name,values,custom):
    if not valid_colors(values) or contrast(*values[:2])<4.5:
        raise ValueError("Choose more contrast between text and background.")
    data=dict(name=name,custom=list(values) if name=="Custom" else custom,colors=palette(values))
    with tempfile.NamedTemporaryFile("w",dir=base,delete=False,encoding="utf8") as f:
        json.dump(data,f)
    Path(f.name).replace(theme_path)

def theme_editor(root):
    from tkinter import colorchooser
    name,custom=load_theme()
    family="Segoe UI" if win else "DejaVu Sans"
    bg="#111A28";ink="#E9F1FA";muted="#B6C4D8";mint="#63E1C0";panel="#263447"
    root.title("StackLink   /   Themes")
    root.configure(bg=bg,padx=22,pady=16)
    root.resizable(False,False)
    def row():
        frame=tk.Frame(root,bg=bg)
        frame.pack(fill="x")
        return frame
    def caption(parent,text,fg=ink,size=10,bold=False):
        return tk.Label(parent,text=text,fg=fg,bg=bg,font=(family,size,"bold" if bold else "normal"),anchor="w")
    def action(parent,title,fn,primary=False):
        return tk.Button(parent,text=title,command=fn,bg=mint if primary else panel,fg=bg if primary else ink,
            relief="flat",bd=0,padx=14,pady=7,font=(family,10,"bold"),cursor="hand2",
            activebackground="#A8F4E1",activeforeground=bg)
    top=row()
    caption(top,"Themes",ink,17,True).pack(side="left")
    caption(top,"This PC only",muted).pack(side="right")
    grid=row()
    tiles={}
    variables=[tk.StringVar() for _ in range(4)]
    def choose(values):
        for var,value in zip(variables,values):var.set(value)
        refresh()
    for i,(title,values) in enumerate(PRESETS.items()):
        p=palette(values)
        tile=tk.Canvas(grid,bg=p["bg"],width=170,height=58,bd=0,highlightthickness=2,
                       highlightbackground=panel,highlightcolor=ink,takefocus=True,cursor="hand2")
        tile.grid(column=i%3,row=i//3,padx=3,pady=4,sticky="ew")
        grid.columnconfigure(i%3,weight=1)
        tile.create_text(11,16,text=title,anchor="w",font=(family,10,"bold"),fill=p["text"])
        tile.create_rectangle(11,33,55,47,fill=p["accent"],outline="")
        tile.create_rectangle(60,33,102,47,fill=p["button"],outline="")
        tile.create_rectangle(107,33,150,47,fill=p["button"],outline="")
        for event in ("<Button-1>","<Return>","<space>"):
            tile.bind(event,lambda e,v=values:choose(v))
        tiles[title]=tile
    custom_row=row()
    caption(custom_row,"Custom colors",ink,11,True).pack(side="left",pady=10)
    if custom:action(custom_row,"Load custom",lambda:choose(custom)).pack(side="right")
    fields=row()
    chips=[]
    def pick(i):
        current=variables[i].get()
        if not re.fullmatch("#[0-9a-fA-F]{6}",current):current=PRESETS["Classic"][i]
        value=colorchooser.askcolor(current,parent=root,title="Choose "+names[i].lower()+" color")[1]
        if value:variables[i].set(value.upper())
    names=("Background","Text","Buttons","Accent")
    for i,(title,var) in enumerate(zip(names,variables)):
        fields.columnconfigure(i,weight=1)
        caption(fields,title,muted).grid(row=0,column=i,sticky="w",padx=3)
        part=tk.Frame(fields,bg=panel,padx=4,pady=4)
        part.grid(row=1,column=i,sticky="ew",padx=3,pady=3)
        border=tk.Frame(part,bg="#8499B1",padx=1,pady=1)
        border.pack(side="left",fill="y")
        chip=tk.Button(border,command=lambda i=i:pick(i),width=3,relief="flat",bd=0,cursor="hand2",takefocus=True)
        chip.pack(fill="both",expand=True)
        chips.append(chip)
        tk.Entry(part,textvariable=var,width=8,font=("Consolas" if win else "DejaVu Sans Mono",10),
                 bg=panel,fg=ink,relief="flat",insertbackground=ink).pack(side="left",padx=5,pady=4)
    caption(root,"Click a color square or enter a six-digit hex code.",muted,9).pack(anchor="w",pady=3)
    preview=tk.Frame(root,padx=14,pady=12,highlightthickness=1,highlightbackground=panel)
    preview.pack(fill="x",pady=(10,4))
    heading=caption(preview,"StackLink",ink,13,True)
    heading.grid(row=0,column=0,sticky="w")
    badge=caption(preview,"",mint,10,True)
    badge.grid(row=0,column=1,sticky="e")
    example=caption(preview,"Keyboard and mouse sharing",ink)
    example.grid(row=1,column=0,columnspan=2,sticky="w",pady=(1,9))
    samples=[]
    for i,title in enumerate(("Host","Client")):
        preview.columnconfigure(i,weight=1,uniform="role")
        sample=tk.Label(preview,text=title,font=(family,10,"bold"),pady=6)
        sample.grid(row=2,column=i,sticky="ew",padx=(0,3) if i==0 else (3,0))
        samples.append(sample)
    note=caption(root,"",muted,9)
    note.pack(fill="x",pady=4)
    foot=row()
    def refresh(*_):
        values=tuple(v.get().upper() for v in variables)
        for chip,value in zip(chips,values):
            if re.fullmatch("#[0-9A-F]{6}",value):chip.configure(bg=value,activebackground=value)
        valid=valid_colors(values)
        selected=next((k for k,v in PRESETS.items() if v==values),"Custom")
        for k,tile in tiles.items():tile.configure(highlightbackground=mint if k==selected else panel)
        error=""
        if not valid:error="Enter a color like #63E1C0 in each field."
        else:
            p=palette(values)
            preview.configure(bg=p["bg"])
            for label in (heading,example):label.configure(bg=p["bg"],fg=p["text"])
            badge.configure(bg=p["bg"],fg=p["heading"],text=selected)
            samples[0].configure(bg=p["accent"],fg=p["onAccent"])
            samples[1].configure(bg=p["button"],fg=p["onButton"])
            if contrast(*values[:2])<4.5:error="Choose lighter text or a darker background, or the reverse."
            elif contrast(values[2],values[3])<1.35:error="Choose different button and accent colors to distinguish the active tab."
        note.configure(text=error or "Button labels adjust automatically for readability.",fg="#FFB69C" if error else muted)
        save.configure(state="disabled" if error else "normal")
        return selected,values
    def apply():
        selected,values=refresh()
        if save.cget("state")=="disabled":return
        try:save_theme(selected,values,custom)
        except OSError as exc:
            mb.showerror("Cannot save theme",str(exc),parent=root)
            return
        root.destroy()
    action(foot,"Reset to Classic",lambda:choose(PRESETS["Classic"])).pack(side="left")
    save=action(foot,"Apply theme",apply,True)
    save.pack(side="right")
    action(foot,"Cancel",root.destroy).pack(side="right",padx=8)
    for var in variables:var.trace_add("write",refresh)
    choose(PRESETS.get(name,custom))
    root.bind("<Escape>",lambda e:root.destroy())
    root.mainloop()


if __name__=="__main__" and "--card" in sys.argv:
    print(json.dumps(seed(detected(),localip(),2,2 if win else 1)))
    sys.exit()
if __name__=="__main__" and "--init" in sys.argv:
    me=seed(detected(),localip(),2,2 if win else 1)
    other=json.loads((base/"peer.card").read_text(encoding="utf-8-sig"))
    writeconfig([me,other])
    print(me["name"],me["ip"],me["size"])
    sys.exit()
if __name__!="__main__":sys.exit()
root=tk.Tk()
iconfile=Path(__file__).resolve().with_name("StackLink.png")
if iconfile.exists():
    window_icon=tk.PhotoImage(file=str(iconfile))
    root.iconphoto(True,window_icon)
if "--themes" in sys.argv:
    theme_editor(root)
    sys.exit()
active_name,saved_custom=load_theme()
T=palette(PRESETS.get(active_name,saved_custom))
for option,value in {"*Button.background":"button","*Button.foreground":"onButton",
                     "*Button.activeBackground":"hover","*Button.activeForeground":"onButton",
                     "*Entry.background":"surface","*Entry.foreground":"text",
                     "*Entry.insertBackground":"text"}.items():root.option_add(option,T[value])
layout_only="--layout" in sys.argv and db.exists()
root.title("StackLink   /   "+("Edit monitor layout" if layout_only else "Pair PCs"))
root.configure(bg=T["bg"],padx=22,pady=16)
root.resizable(False,False)
cards=json.loads(db.read_text()) if db.exists() else [seed(detected(),localip(),2,2)]
me=cards[0]
me["os"]=platform
me["name"]=detected()
def sync_displays(force=False):
    cache=base/"screens.json"
    try:
        data=json.loads(cache.read_text()) if time.time()-cache.stat().st_mtime<16 else {}
    except Exception:data={}
    report=[]
    for card in cards:
        raw=data.get(card["ip"],"offline")
        if not card.get("inches") or card.get("autoInches"):
            value=float(data.get(card["ip"]+"-diag",0))
            if 1<=value<=1000:card.update(inches=value,autoInches=True)
        if card is me:
            if remote_session():raw="remote"
            else:
                try:raw="%dx%d"%tuple(resolution())
                except Exception:raw="unavailable"
        if card.get("fixedSize") and not force:continue
        if re.fullmatch("[0-9]{3,5}x[0-9]{3,5}",raw) and all(100<=int(v)<=65536 for v in raw.split("x")):
            card["size"]=list(map(int,raw.split("x")))
            card.pop("fixedSize",None)
            detail="detected"
        else:detail="saved • "+("Remote Desktop" if raw=="remote" else raw)
        report.append("%s    %d × %d    (%s)"%(card["name"],*card["size"],detail))
    if force:
        draw()
        mb.showinfo("Re-sync displays","\n".join(report)+"\n\nSave layout to keep changes.")
sync_displays()
me["cert"]=identity()
def label(txt):tk.Label(root,text=txt,bg=T["bg"],fg=T["text"],font=("Segoe UI",11),anchor="w").pack(fill="x",pady=4)
def bar():
    f=tk.Frame(root,bg=T["bg"])
    f.pack(fill="x",pady=6)
    return f
if not layout_only:label("This PC     /     Computer name and local IPv4 address")
f=bar()
if layout_only:f.pack_forget()
name=tk.StringVar(value=me["name"])
ip=tk.StringVar(value=me["ip"])
for v in (name,ip):tk.Entry(f,textvariable=v,width=24,font=("Segoe UI",12)).pack(side="left",padx=4)
def update():
    me.update(name=name.get().strip(),ip=ip.get().strip())
    check(me)
def btn(f,text,fn):
    def run():
        try:fn()
        except Exception as e:mb.showerror("StackLink",str(e))
    tk.Button(f,text=text,command=run,relief="flat",bg=T["accent"],fg=T["onAccent"],padx=6,pady=6).pack(side="left",padx=3)
def export():
    update()
    p=fd.asksaveasfilename(initialfile=me["name"]+".stacklink",defaultextension=".stacklink")
    if p:Path(p).write_text(json.dumps(public(me)),encoding="utf8")
def add():
    global selected
    p=fd.askopenfilename(title="Open the other PC’s pairing file",filetypes=[("StackLink pairing file","*.stacklink")])
    if not p:return
    if Path(p).stat().st_size>20000:raise ValueError("Pairing file is too large.")
    d=public(json.loads(Path(p).read_text(encoding="utf8")))
    fp=check(d)
    if fp==fingerprint(me):raise ValueError("Choose the pairing file saved on the other PC.")
    if not mb.askyesno("Trust this PC?",d["name"]+"   /   "+d["ip"]+"\n\nDoes this match the file pairing code on the other PC? Only accept if both lines match. Saving enables input and file access.\n\n"+fp[:32]+"\n"+fp[32:],default="no"):return
    place(d)
def place(d):
    global selected
    fp=check(d)
    old=next((c for c in cards if fingerprint(c)==fp),None)
    if any(c is not old and (c["ip"]==d["ip"] or c["name"].lower()==d["name"].lower()) for c in cards):
        raise ValueError("That name or address already belongs to another PC. Check its identity before removing the old entry.")
    if old:
        if old.get("fixedSize"):
            d["size"]=old["size"]
        if old.get("inches") and not old.get("autoInches"):
            d["inches"]=old["inches"]
            d["autoInches"]=False
        old.update(d)
        selected=old
    else:
        cells=sorted(((x,y) for y in range(5) for x in range(5)),
                     key=lambda p:(abs(p[0]-me["x"])+abs(p[1]-me["y"]),-p[0]))
        free=next(((x,y) for x,y in cells if all(c["x"]!=x or abs(c["y"]+c.get("rowOffset",0)-y)>=1 for c in cards)),None)
        if not free:raise ValueError("Grid is full.")
        d.update(x=free[0],y=free[1])
        cards.append(d)
        selected=d
    draw()
def discover():
    update()
    scan=Nearby(me)
    w=tk.Toplevel(root,bg=T["bg"],padx=18,pady=16)
    w.bind("<Destroy>",lambda event:scan.sock.close() if event.widget is w else None)
    w.title("StackLink   /   Find PCs")
    w.transient(root)
    w.grab_set()
    def line(s,color=T["text"]):
        t=tk.Label(w,text=s,bg=T["bg"],fg=color,font=("Segoe UI",11))
        t.pack(anchor="w",pady=4)
        return t
    line("Open Find PCs on both computers on the same trusted LAN.",T["heading"])
    line("Visible here • PC name, OS, resolution and public certificate")
    status=line("")
    box=tk.Listbox(w,width=64,height=6,font=("Segoe UI",11),exportselection=False,
                   bg=T["surface"],fg=T["text"],selectbackground=T["accent"],selectforeground=T["onAccent"])
    box.pack(fill="x")
    line("Select each other. Compare every group on both screens.")
    code=line("",T["heading"])
    line("Adding a PC allows input, clipboard and file sharing after saving.")
    line("No PCs listed? Close this window to pair using a file.")
    if not win and Path("/usr/bin/firewall-cmd").exists() and Path("/usr/bin/pkexec").exists():
        def allow():
            if not mb.askyesno("Allow discovery for two minutes?",
                    f"Allow discovery messages from {scan.net} on UDP 24844 for up to two minutes? Only continue on a trusted LAN. Linux may ask for administrator approval. The rule expires automatically even if you close this window.",parent=w):return
            if not w.winfo_exists():return
            rule=f"rule family=ipv4 source address={scan.net} port port=24844 protocol=udp accept"
            try:
                proc=subprocess.Popen(["/usr/bin/pkexec","/usr/bin/firewall-cmd","--add-rich-rule="+rule,"--timeout=120"],
                                      stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
            except OSError:
                permit.config(text="Firewall unavailable. Pair using a file.")
                return
            permit.config(state="disabled",text="Waiting for Linux approval…")
            def outcome():
                if proc.poll() is None:
                    w.after(300,outcome)
                    return
                if proc.returncode:
                    permit.config(text="Permission unavailable. Retry or pair using a file.",state="normal")
                else:
                    permit.config(text="Temporary discovery allowed • expires automatically")
            outcome()
        permit=tk.Button(w,text="Allow discovery for 2 minutes",command=allow,relief="flat",pady=6)
        permit.pack(anchor="w",pady=4)
    rows=[]
    def chosen():
        sel=box.curselection()
        return rows[sel[0]] if sel else None
    def refresh(event=None):
        d=chosen()
        code.config(text=match_code(me,d) if d else "Select a PC to see the verification code")
        accept.config(state="normal" if d else "disabled")
    def close():
        if timer[0] is not None:w.after_cancel(timer[0])
        scan.sock.close()
        w.destroy()
    def confirm():
        d=chosen()
        if not d or time.monotonic()>=scan.deadline:return
        try:
            ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT).load_verify_locations(cadata=d["cert"])
            place(d.copy())
            close()
        except Exception as e:mb.showerror("StackLink",str(e),parent=w)
    accept=tk.Button(w,text="Codes match — add PC",command=confirm,bg=T["accent"],relief="flat",pady=7,state="disabled")
    accept.pack(side="left",pady=8)
    tk.Button(w,text="Close",command=close,relief="flat",pady=7).pack(side="right")
    w.protocol("WM_DELETE_WINDOW",close)
    box.bind("<<ListboxSelect>>",refresh)
    refresh()
    timer=[None]
    def tick():
        try:found=scan.poll()
        except OSError as e:
            scan.sock.close()
            status.config(text=str(e))
            accept.config(state="disabled")
            return
        if found!=rows:
            prev=chosen()
            rows[:]=found
            box.delete(0,"end")
            for i,d in enumerate(rows):
                state="   •   Known" if any(fingerprint(c)==fingerprint(d) for c in cards) else ""
                box.insert("end",f'  {d["name"]}     {d["os"]}     {d["size"][0]} × {d["size"][1]}     {d["ip"]}{state}')
                if d==prev:box.selection_set(i)
            refresh()
        left=math.ceil(scan.deadline-time.monotonic())
        if left<=0:
            close()
            return
        status.config(text=f'Visible as {me["name"]}   •   Searching {scan.net}   •   {left}s')
        timer[0]=w.after(250,tick)
    tick()
if layout_only:
    label("Drag to move or swap. Drop on a horizontal line to center between rows, or use the half-row buttons.")
else:
    btn(f,"Find PCs",discover)
    label("Choose Find PCs on both computers, then compare the codes.")
    label("Paired computers     /     Select a PC to manage it")
    peers=tk.Listbox(root,width=70,height=5,exportselection=False,font=("Segoe UI",11),
                     bg=T["surface"],fg=T["text"],selectbackground=T["accent"],selectforeground=T["onAccent"])
    peers.pack(fill="x")
    def select_peer(event):
        global selected
        sel=peers.curselection()
        selected=cards[sel[0]+1] if sel and len(cards)>1 else me
    peers.bind("<<ListboxSelect>>",select_peer)
    label("Pair using a file     /     If discovery is unavailable")
    label("Save a file on each PC. Swap files using a USB drive, then open the other PC’s file.")
    manual=bar()
    btn(manual,"Save this PC’s pairing file",export)
    btn(manual,"Open the other PC’s pairing file",add)
    label("This PC’s verification code for file pairing")
    label(fingerprint(me)[:32]+"    "+fingerprint(me)[32:])
from tkinter import font as tkfont
frame=tk.Frame(root,bg=T["bg"])
if layout_only:frame.pack()
canvas=tk.Canvas(frame,width=800,height=350,bg=T["surface"],highlightthickness=0)
canvas.grid(row=0,column=0)
sx=tk.Scrollbar(frame,orient="horizontal",command=canvas.xview)
sy=tk.Scrollbar(frame,command=canvas.yview)
canvas.configure(xscrollcommand=sx.set,yscrollcommand=sy.set)
selected=me
note=tk.StringVar()
def geometry():
    # When no physical measurement exists, use the average known pixel density.
    densities=[math.hypot(*c["size"])/c["inches"] for c in cards if c.get("inches")]
    ppi=sum(densities)/len(densities) if densities else 96
    dims={}
    for c in cards:
        w,h=c["size"]
        scale=c["inches"]/math.hypot(w,h) if c.get("inches") else 1/ppi
        dims[c["x"],c["y"]]=(w*scale,h*scale)
    cols=[max((v[0] for k,v in dims.items() if k[0]==i),default=0) for i in range(5)]
    rows=[0]*5
    for c in cards:
        i,j=c["x"],c["y"]
        off=c.get("rowOffset",0)
        touched=[j] if not off else [j,j+int(2*off)]
        for k in touched:rows[k]=max(rows[k],dims[i,j][1]/len(touched))
    gap=12
    scale=min((800-5*gap-cols.count(0)*18)/sum(cols),(350-5*gap-rows.count(0)*12)/sum(rows))
    scale=max(scale,max(max(106/w,44/h) for w,h in dims.values()))
    def edges(values,span,blank):
        out=[0]
        for v in values:out.append(out[-1]+gap+(v*scale if v else blank))
        pad=max(0,(span-out[-1])/2)
        out=[x+pad for x in out]
        out[0]=0
        out[-1]+=pad
        return out
    return edges(cols,800,18),edges(rows,350,12),dims,scale
def draw():
    global xs,ys,boxes
    if not layout_only:
        peers.delete(0,"end")
        if len(cards)==1:peers.insert("end","  No PCs added yet")
        for i,c in enumerate(cards[1:]):
            peers.insert("end",f'  {c["name"]}     {c["os"]}     {c["ip"]}'+("     •     Primary" if not i else ""))
            if c is selected:peers.selection_set(i)
        return
    boxes=[]
    canvas.delete("all")
    xs,ys,dims,scale=geometry()
    canvas.configure(scrollregion=(0,0,xs[-1],ys[-1]))
    if xs[-1]>801:sx.grid(row=1,column=0,sticky="ew")
    else:sx.grid_remove()
    if ys[-1]>351:sy.grid(row=0,column=1,sticky="ns")
    else:sy.grid_remove()
    for x in xs:canvas.create_line(x,0,x,ys[-1],fill=T["grid"])
    for y in ys:canvas.create_line(0,y,xs[-1],y,fill=T["grid"])
    for c in cards:
        i,j=c["x"],c["y"]
        w,h=[n*scale for n in dims[i,j]]
        def center(edges,k,n,before,after):
            if before and not after:return edges[k]+6+n/2
            if after and not before:return edges[k+1]-6-n/2
            return (edges[k]+edges[k+1])/2
        x=center(xs,i,w,(i-1,j) in dims,(i+1,j) in dims)
        y=center(ys,j,h,(i,j-1) in dims,(i,j+1) in dims)
        off=c.get("rowOffset",0)
        if off:y=ys[j+(1 if off>0 else 0)]
        boxes.append((c,x,y,w,h))
        canvas.create_rectangle(x-w/2,y-h/2,x+w/2,y+h/2,fill=T["local"] if c==me else T["remote"],outline=T["heading"] if c==selected else T["outline"],width=2,tags="screen")
        px=min(16,int(h/3.7),int(w/7.8))
        title=c["name"]
        font=tkfont.Font(root=root,family="Segoe UI",size=-px,weight="bold")
        while len(title)>2 and font.measure(title)>w-12:title=title[:-2]+"…"
        canvas.create_text(x,y-px*.66,text=title,fill=T["text"],font=("Segoe UI",-px,"bold"),tags="screen")
        detail="%d × %d"%tuple(c["size"])
        if c.get("inches") and w>=px*11:detail+="   •   %g in"%c["inches"]
        canvas.create_text(x,y+px*.71,text=detail,fill=T["text"],font=("Segoe UI",-(px-1)),tags="screen")
    w,h=selected["size"]
    factor=math.gcd(w,h)
    diag=("%g in (%s)"%(selected["inches"],"auto" if selected.get("autoInches") else "manual")) if selected.get("inches") else "Size estimated"
    note.set("%s   /   %d × %d   •   %d:%d   •   %s    |    Primary peer   %s"%(selected["name"],w,h,w//factor,h//factor,diag,cards[1]["name"] if len(cards)>1 else "None"))
def cell(e):
    def index(edges,pos):
        return next((i for i in range(5) if edges[i]<=pos<edges[i+1]),-1)
    return index(xs,canvas.canvasx(e.x)),index(ys,canvas.canvasy(e.y))
dragging=False
def press(e):
    global selected,dragging,origin
    origin=canvas.canvasx(e.x),canvas.canvasy(e.y)
    item=next((c for c,x,y,w,h in reversed(boxes) if abs(x-origin[0])<=w/2 and abs(y-origin[1])<=h/2),None)
    dragging=item is not None
    if dragging:
        selected=item
        draw()
def snap(e):
    i,j=cell(e)
    y=canvas.canvasy(e.y)
    if i<0 or j<0:return None
    line=min(range(1,5),key=lambda k:abs(y-ys[k]))
    if abs(y-ys[line])<=min(18,(ys[j+1]-ys[j])*.25):return i,line-.5
    return i,j
def preview(e):
    canvas.delete("preview")
    pos=snap(e)
    if not dragging or pos is None:return
    i,r=pos
    if r%1:
        y=ys[int(r+.5)]
        canvas.create_line(xs[i],y,xs[i+1],y,width=4,fill=T["accent"],tags="preview")
    else:
        j=int(r)
        canvas.create_rectangle(xs[i]+2,ys[j]+2,xs[i+1]-2,ys[j+1]-2,outline=T["accent"],width=2,dash=(5,4),tags="preview")
def move_to(i,r):
    if not 0<=r<=4:return
    def row(c):return c["y"]+c.get("rowOffset",0)
    def place(c,x,y):
        j=int(y+.5)
        c.update(x=x,y=j,rowOffset=y-j)
    other=next((c for c in cards if c is not selected and c["x"]==i and row(c)==r),None)
    if any(c not in (selected,other) and c["x"]==i and abs(row(c)-r)<1 for c in cards):
        mb.showinfo("Display position","That position overlaps another screen in this column.")
        return
    if other:place(other,selected["x"],row(selected))
    place(selected,i,r)
    draw()
def nudge(delta):
    move_to(selected["x"],selected["y"]+selected.get("rowOffset",0)+delta)
def release(e):
    global dragging
    if not dragging:return
    dragging=False
    canvas.delete("preview")
    if math.hypot(canvas.canvasx(e.x)-origin[0],canvas.canvasy(e.y)-origin[1])<5:return
    pos=snap(e)
    if pos:move_to(*pos)
canvas.bind("<Button-1>",press)
canvas.bind("<B1-Motion>",preview)
canvas.bind("<ButtonRelease-1>",release)
tk.Label(root,textvariable=note,bg=T["bg"],fg=T["text"]).pack(pady=5)
def edit_display():
    card=selected
    dialog=tk.Toplevel(root)
    dialog.title("Display   /   "+card["name"])
    dialog.configure(bg=T["bg"],padx=20,pady=16)
    dialog.transient(root)
    dialog.grab_set()
    fields=[]
    tk.Label(dialog,text="Leave the diagonal blank for automatic detection.",bg=T["bg"],fg=T["heading"]).pack(pady=5)
    for title,value in zip(("Width in pixels","Height in pixels","Diagonal in inches (optional)"),[*card["size"],card.get("inches","")]):
        tk.Label(dialog,text=title,bg=T["bg"],fg=T["text"]).pack(anchor="w")
        field=tk.Entry(dialog,width=32)
        field.insert(0,str(value))
        field.pack(pady=5)
        fields.append(field)
    def apply():
        try:
            candidate=card.copy()
            candidate["size"]=[int(f.get()) for f in fields[:2]]
            if candidate["size"]!=card["size"]:candidate["fixedSize"]=True
            raw=fields[2].get().strip()
            if not raw:
                candidate.pop("inches",None)
                candidate["autoInches"]=True
                try:
                    val=float(json.loads((base/"screens.json").read_text()).get(card["ip"]+"-diag",0))
                    if 1<=val<=1000:candidate["inches"]=val
                except Exception:pass
            elif float(raw)!=card.get("inches"):
                candidate.update(inches=float(raw),autoInches=False)
            check(candidate)
            card.clear()
            card.update(candidate)
            dialog.destroy()
            draw()
        except ValueError as e:mb.showerror("Display",str(e),parent=dialog)
    tk.Button(dialog,text="Use these dimensions",command=apply).pack(fill="x",pady=5)
    def automatic():
        card.pop("fixedSize",None)
        if card is me and not remote_session():card["size"]=resolution()
        dialog.destroy()
        draw()
    tk.Button(dialog,text="Resume detection on this PC" if card is me else "Use next detected resolution",command=automatic).pack(fill="x")
def primary():
    if selected!=me:cards.remove(selected);cards.insert(1,selected);draw()
def remove():
    global selected
    if selected!=me:cards.remove(selected);selected=me;draw()
def save():
    update()
    try:writeconfig(cards)
    except ValueError as e:
        if layout_only or not str(e).startswith("Move each display"):raise
        if not mb.askyesno("Reconnect monitor layout","These changes leave a gap between displays. Reset the grid for these PCs? You can arrange them again in Monitors.",default="no"):return
        cells=sorted(((x,y) for y in range(5) for x in range(5)),key=lambda p:abs(p[0]-2)+abs(p[1]-2))
        for c,(x,y) in zip(cards,cells):
            c.update(x=x,y=y)
            c.pop("rowOffset",None)
        writeconfig(cards)
    mb.showinfo("StackLink","Saved. Choose Re-sync on Main to apply." if layout_only else "Saved on this PC. Save on the other PC too. Choose one Host and arrange its displays under Monitors, then select Re-sync on Main.")
    root.destroy()
f=bar()
if layout_only:
    btn(f,"Re-sync displays",lambda:sync_displays(True))
    btn(f,"Edit display",edit_display)
    btn(f,"↑ ½ row",lambda:nudge(-.5))
    btn(f,"↓ ½ row",lambda:nudge(.5))
    btn(f,"Save layout",save)
    label("Arrange all displays on the Host. To add or remove a PC, use Main → Pair PCs.")
else:
    btn(f,"Set as primary PC",primary)
    btn(f,"Remove PC",remove)
    btn(f,"Save pairing",save)
    label("On a Client, choose the Host as the primary PC.")
draw()
root.mainloop()
