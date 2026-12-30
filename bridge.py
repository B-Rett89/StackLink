"""StackLink authenticated desktop services. No remote command interface."""
import sys, os, ssl, socket, threading, time, json, hashlib, shutil, tempfile, subprocess, base64, queue, pathlib, struct, re
from pathlib import Path
import psutil, warnings, logging, logging.handlers, weakref, contextlib
warnings.filterwarnings("ignore",category=DeprecationWarning)

win = os.name == "nt"
home=(Path(os.environ["LOCALAPPDATA"]) if win else Path.home()/".local/share")/"StackLink"
inbox=Path.home()/"Downloads"/"StackLink"
inbox.mkdir(parents=True,exist_ok=True)
cards=json.loads((home/"devices.json").read_text())
me,peers=cards[0],cards[1:]
master=(home/"role").read_text().strip()=="server"
local,peer=me["ip"],peers[0]["ip"]
pins={p["ip"]:hashlib.sha256(ssl.PEM_cert_to_DER_cert(p["cert"])).hexdigest() for p in peers}
audio=threading.Event()
if not (home/"audio-off").exists(): audio.set()
outputlock=threading.Lock()
stop=threading.Event()
visible=threading.Event()
fast_until=0
clients_viewing={}
known_versions=set()
modern=threading.Event()
worker_lock=threading.Lock()
workers=set()
connections=weakref.WeakSet()
children=set()
log=logging.getLogger("StackLink")
log.setLevel(logging.INFO)
handler=logging.handlers.RotatingFileHandler(home/"diagnostics.log",maxBytes=262144,backupCount=2,encoding="utf8")
handler.setFormatter(logging.Formatter("%(asctime)s  %(message)s"))
log.addHandler(handler)
import faulthandler
crash_path=home/"helper-crash.log"
if crash_path.exists() and crash_path.stat().st_size>262144:crash_path.replace(home/"helper-crash.previous")
crash_stream=crash_path.open("ab")
faulthandler.enable(file=crash_stream)
seen_errors={}
def problem(where,err):
    key=where+" / "+type(err).__name__+" "+str(getattr(err,"errno","") or "")
    now=time.monotonic()
    if not stop.is_set() and now-seen_errors.get(key,-100)>30:
        seen_errors[key]=now
        log.warning(key)
def active_view():
    return visible.is_set() or time.monotonic()<fast_until or any(time.monotonic()-v<6 for v in clients_viewing.copy().values())
def interrupt(conn):
    try:socket.socket.shutdown(conn,socket.SHUT_RDWR)
    except OSError:pass
def shutdown():
    stop.set()
    audio.clear()
    pending.set()
    with worker_lock:
        sockets=list(connections)
        processes=list(children)
    for sock in sockets:interrupt(sock)
    for child in processes:
        with contextlib.suppress(OSError):child.terminate()
    end=time.monotonic()+3
    while True:
        with worker_lock:alive=list(workers)
        if not alive or time.monotonic()>=end:break
        for thread in alive:thread.join(.04)
    if alive:
        log.warning("Shutdown deadline reached for %s",",".join(t.name for t in alive))
        # Do not finalize Python under a still-active native audio driver.
        os._exit(2)
    log.info("Clean stop")
jobs=queue.Queue(50)
outboxes={ip:queue.Queue(50) for ip in pins}
class Relay:
    def __init__(self,src):
        self.src=src
        self.lock=threading.Lock()
        self.started=threading.Event()
        self.finished=threading.Event()
        self.cancelled=False
    def claim(self):
        with self.lock:
            if self.cancelled:return False
            self.started.set()
            return True
    def wait(self,dest,extended):
        # Only the owner of the pending socket can send wait frames.
        try:
            while not self.started.wait(2):
                with self.lock:
                    if self.started.is_set():break
                    if stop.is_set() or dest not in sessions:return
                    if extended:send(self.src,"queued")
            while not self.finished.wait(.5):
                if stop.is_set():return
        finally:
            with self.lock:self.cancelled=True
def relay(src,dst):
    send(src,"ready")
    while True:
        header=line(src)
        send(dst,header)
        if header=="done":break
        _,size=json.loads(header)
        while size>0:
            block=exact(src,min(262144,size))
            dst.sendall(block)
            size-=len(block)
    if line(dst)=="ok":send(src,"ok")
def show(k,v):
    if stop.is_set():return
    with outputlock:
        print(k+" "+str(v).replace("\n"," ")[:250],flush=True)
def call(fn,*a):
    def run():
        try:fn(*a)
        except Exception as e:problem(fn.__name__,e)
        finally:
            with worker_lock:workers.discard(threading.current_thread())
    t=threading.Thread(target=run,name=fn.__name__,daemon=True)
    with worker_lock:
        if stop.is_set():return
        workers.add(t)
        t.start()

def exact(s,n):
    b=bytearray()
    while len(b)<n:
        part=s.recv(min(65536,n-len(b)))
        if not part: raise EOFError()
        b.extend(part)
    return bytes(b)
def line(s):
    b=bytearray()
    while len(b)<8192:
        x=exact(s,1)
        if x==b"\n": return b.decode()
        b+=x
    raise ValueError("header too long")
def send(s,msg):
    s.sendall((msg+"\n").encode())
def wrap(raw,server):
    raw.settimeout(8)
    ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER if server else ssl.PROTOCOL_TLS_CLIENT)
    ctx.minimum_version=ssl.TLSVersion.TLSv1_2
    ctx.load_cert_chain(home/"tls/local.pem")
    if server:
        ctx.load_verify_locations(cadata="".join(p["cert"] for p in peers))
        ctx.verify_mode=ssl.CERT_REQUIRED
    else:
        ctx.check_hostname=False
        ctx.verify_mode=ssl.CERT_NONE
    s=ctx.wrap_socket(raw,server_side=server)
    if hashlib.sha256(s.getpeercert(True)).hexdigest()!=pins[s.getpeername()[0]]:
        s.close()
        raise ValueError("Pairing mismatch")
    with worker_lock:
        if stop.is_set():
            s.close()
            raise EOFError()
        connections.add(s)
    s.setsockopt(socket.IPPROTO_TCP,socket.TCP_NODELAY,1)
    return s
def connect(kind):
    s=wrap(socket.create_connection((peer,24843),4),False)
    send(s,kind)
    return s
prev=None
def gpu():
    if not win:
        p=next(Path("/sys/class/drm").glob("card*/device/gpu_busy_percent"),None)
        if p:return " GPU "+p.read_text().strip()+"%"
        p=next(Path("/sys/class/drm").glob("card*/gt/gt0/rps_act_freq_mhz"),None)
        return (" GPU "+p.read_text().strip()+"MHz") if p else ""
    import ctypes as c
    pdh=c.windll.pdh
    if not hasattr(gpu,"q"):
        gpu.q=c.c_void_p()
        gpu.h=c.c_void_p()
        if pdh.PdhOpenQueryW(None,0,c.byref(gpu.q)):return ""
        if pdh.PdhAddEnglishCounterW(gpu.q,r"\GPU Engine(*)\Utilization Percentage",0,c.byref(gpu.h)):return ""
        pdh.PdhCollectQueryData(gpu.q)
        return ""
    class Item(c.Structure):
        _fields_=[("name",c.c_wchar_p),("status",c.c_uint),("value",c.c_double)]
    if not gpu.h or pdh.PdhCollectQueryData(gpu.q):return ""
    size,count=c.c_uint(),c.c_uint()
    fn=pdh.PdhGetFormattedCounterArrayW
    fn(gpu.h,512,c.byref(size),c.byref(count),None)
    if not 0<size.value<16777216:return ""
    buf=c.create_string_buffer(size.value)
    if fn(gpu.h,512,c.byref(size),c.byref(count),buf):return ""
    engines={}
    for it in (Item*count.value).from_buffer(buf):
        if it.status in (0,1):
            key=it.name.partition("luid_")[2]
            engines[key]=engines.get(key,0)+it.value
    return (" GPU %d%%"%min(100,max(engines.values()))) if engines else ""

def stats():
    global prev
    n=psutil.net_io_counters()
    now=(time.monotonic(),n.bytes_recv,n.bytes_sent)
    old=prev or now
    prev=now
    dt=max(.1,now[0]-old[0])*1e6
    temp=""
    if not win:
        vals=psutil.sensors_temperatures().get("coretemp",[])
        if vals: temp="  %d°C"%max(x.current for x in vals)
    try:temp+=gpu()
    except Exception:pass
    return "CPU %d%%  RAM %d%%  Disk %d%%%s  |  ↓%.1f ↑%.1f MB/s"%(psutil.cpu_percent(),psutil.virtual_memory().percent,psutil.disk_usage(str(Path.home())).percent,temp,(now[1]-old[1])/dt,(now[2]-old[2])/dt)
hostname=socket.gethostname()
readings={}
screens={}
current_screen="unavailable"
current_diagonal=""
def nominal_inches(value):
    # Snap only sensor readings, before the editor applies manual sizes.
    return str(int(float(value)+0.5))
def physical_diagonal():
    import math
    try:
        if win:
            import ctypes
            if ctypes.windll.user32.GetSystemMetrics(0x1000):return ""
            script='Get-CimInstance -Namespace root/wmi -ClassName WmiMonitorBasicDisplayParams | Where-Object Active | ForEach-Object { "$($_.MaxHorizontalImageSize) $($_.MaxVerticalImageSize)" }'
            result=subprocess.check_output([os.path.join(os.environ["SystemRoot"],"System32","WindowsPowerShell","v1.0","powershell.exe"),"-NoProfile","-NonInteractive","-Command",script],timeout=8,creationflags=subprocess.CREATE_NO_WINDOW,stderr=subprocess.DEVNULL,text=True)
            sizes={tuple(map(int,row.split())) for row in result.splitlines() if row.strip()}
            if len(sizes)!=1:return ""
            w,h=sizes.pop()
            mm=math.hypot(w,h)*10
        else:
            ds=json.loads(subprocess.check_output(["kscreen-doctor","-j"],timeout=3,stderr=subprocess.DEVNULL))["outputs"]
            d=min((x for x in ds if x["enabled"]),key=lambda x:x.get("priority",1))
            w,h=d["sizeMM"]["width"],d["sizeMM"]["height"]
            mm=math.hypot(w,h)
        if w>0 and h>0 and 5<=mm/25.4<=250:return nominal_inches(mm/25.4)
    except Exception:pass
    return ""
def size_field():
    return current_screen+("\tdiag="+current_diagonal if current_diagonal else "")
def detect_screen():
    try:
        if win:
            import ctypes
            u=ctypes.windll.user32
            if u.GetSystemMetrics(0x1000):return "remote"
            u.SetProcessDPIAware()
            w,h=u.GetSystemMetrics(0),u.GetSystemMetrics(1)
        else:
            ds=json.loads(subprocess.check_output(["kscreen-doctor","-j"],timeout=3,stderr=subprocess.DEVNULL))["outputs"]
            d=min((x for x in ds if x["enabled"]),key=lambda x:x.get("priority",1))
            mode=next(m["size"] for m in d["modes"] if m["id"]==d["currentModeId"])
            w,h=mode["width"],mode["height"]
        if 100<=w<=65536 and 100<=h<=65536:return "%dx%d"%(w,h)
    except Exception:pass
    return "unavailable"
def screen_monitor():
    global current_screen,current_diagonal
    previous_mode=None
    next_check=0
    prev=None
    last=0
    while not stop.is_set():
        if previous_mode is None or time.monotonic()>=next_mode:
            current_screen=detect_screen()
            next_mode=time.monotonic()+(3 if win or active_view() else 20)
        now=time.monotonic()
        data={ip:v for ip,(stamp,v) in screens.copy().items() if now-stamp<8}
        if previous_mode!=current_screen or now>=next_check:
            previous_mode=current_screen
            current_diagonal=physical_diagonal()
            next_check=now+300

        data[local]=current_screen
        if current_diagonal:data[local+"-diag"]=current_diagonal
        if data!=prev or now-last>10:
            try:
                tmp=home/("screens-%d.tmp"%os.getpid())
                tmp.write_text(json.dumps(data),encoding="utf8")
                tmp.replace(home/"screens.json")
                last,prev=now,data
            except OSError:pass
        stop.wait(3)
def record(ip,message):
    values=message.split("\t")
    for item in values[2:]:
        if item.startswith("diag=") and re.fullmatch(r"[0-9]{1,3}(?:[.][0-9]{1,2})?",item[5:]) and 1<=float(item[5:])<=1000:
            screens[ip+"-diag"]=(time.monotonic(),nominal_inches(item[5:]))
        if item.startswith("screen=") and re.fullmatch(r"remote|unavailable|[0-9]{3,5}x[0-9]{3,5}",item[7:]):
            screens[ip]=(time.monotonic(),item[7:])
    name=values[1][:63] if len(values)>1 and values[1] else ip
    readings[ip]=(time.monotonic(),name,values[0][:150])
def dashboard(exclude=None):
    now=time.monotonic()
    for card in peers:
        ip=card["ip"]
        if ip==exclude:continue
        stamp,name,value=readings.get(ip,(0,card["name"],"Waiting for desktop"))
        yield [ip,name,value if stamp and now-stamp<7 else "Desktop offline"]
def publish():
    for row in dashboard():
        show("device","\t".join(row))
        if row[0]==peer:show("name",row[1])
    if not master:
        for ip,(stamp,name,value) in readings.copy().items():
            if ip not in pins and ip!=local:
                show("device","\t".join([ip,name,value if time.monotonic()-stamp<7 else "Desktop offline"]))
def monitor():
    global cached
    last=-100
    try:
        while not stop.is_set():
            now=time.monotonic()
            if now-last>=(1.9 if active_view() else 11.9):
                try:cached=stats()
                except Exception as e:
                    cached="Metrics unavailable"
                    problem("metrics",e)
                show("local",cached)
                last=now
            publish()
            stop.wait(1 if active_view() else 2)
    finally:
        if win and getattr(gpu,"q",None):
            import ctypes
            ctypes.windll.pdh.PdhCloseQuery(gpu.q)
            gpu.q=None
def validate(name):
    if any(t in ("",".","..") or t.endswith((" ",".")) or re.search(r'[\\:*?"<>|\x00-\x1f]',t) or (os.path.isreserved(t) if win and hasattr(os.path,"isreserved") else re.match(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9])(\.|$)",t,re.I)) for t in name.split("/")): raise ValueError("Unsupported file name")
    return name
def transmit(s,p):
    count=0
    for f in [p] if not p.is_dir() else __import__("itertools").chain([p],p.rglob("*")):
        if f.is_symlink() or getattr(f,"is_junction",lambda:False)(): raise ValueError("Links are not supported")
        name=validate(f.relative_to(p.parent).as_posix())
        if f.is_dir():
            send(s,json.dumps([name,-1]))
            continue
        if not f.is_file():raise ValueError("Only ordinary files")
        n=f.stat().st_size
        send(s,json.dumps([name,n]))
        with f.open("rb") as src:
            while n:
                chunk=src.read(min(262144,n))
                if not chunk: raise EOFError()
                s.sendall(chunk)
                n-=len(chunk)
        count+=1
    send(s,"done")
    if line(s)!="ok":raise IOError()
    show("file","Sent "+p.name)
def commit(source,root):
    # Atomic no-replace, including between concurrent processes.
    import errno
    if not win:
        import ctypes
        rename=ctypes.CDLL(None,use_errno=True).renameat2
        rename.argtypes=[ctypes.c_int,ctypes.c_char_p,ctypes.c_int,ctypes.c_char_p,ctypes.c_uint]
        rename.restype=ctypes.c_int
    for i in range(10000):
        dest=inbox/((str(i)+" - " if i else "")+root)
        try:
            if win:source.rename(dest)
            elif rename(-100,os.fsencode(source),-100,os.fsencode(dest),1):
                code=ctypes.get_errno()
                if code in (errno.EEXIST,errno.ENOTEMPTY):continue
                raise OSError(code,os.strerror(code))
            return dest
        except FileExistsError:continue
    raise FileExistsError("Too many duplicates")
def cleanup_partial(ticket):
    if not re.fullmatch(r"partial-[0-9a-f]{32}",ticket.name):return
    tmp=inbox/(".stacklink-"+ticket.name)
    try:
        if tmp.is_symlink() or getattr(tmp,"is_junction",lambda:False)():return
        if tmp.exists():shutil.rmtree(tmp)
        ticket.unlink(missing_ok=True)
    except OSError as e:problem("partial cleanup",e)
def cleanup_stale():
    for ticket in home.glob("partial-*"):
        try:
            if ticket.is_symlink() or not ticket.is_file():continue
            if not psutil.pid_exists(int(ticket.read_text())):cleanup_partial(ticket)
        except (ValueError,OSError):continue
def receive(s):
    ticket=home/("partial-"+os.urandom(16).hex())
    tmp=inbox/(".stacklink-"+ticket.name)
    ticket.write_text(str(os.getpid()))
    try:
        tmp.mkdir()
        root=None
        while True:
            header=line(s)
            if header=="done":break
            name,n=json.loads(header)
            dest=tmp/validate(name)
            if root is None:
                if "/" in name:raise ValueError()
                root=name
                show("file","Receiving "+name)
            if name.split("/")[0]!=root:raise ValueError()
            if n==-1:dest.mkdir()
            else:
                if not 0<=n<shutil.disk_usage(inbox).free-128*1024**2:raise ValueError("Not enough space")
                with dest.open("xb") as out:
                    while n:
                        b=exact(s,min(n,262144))
                        out.write(b)
                        n-=len(b)
        if not root:raise ValueError()
        dest=commit(tmp/root,root)
        send(s,"ok")
        show("file","Received "+dest.name)
    finally:
        cleanup_partial(ticket)
players=set()
def emit_pcm(s,b,compact,last):
    if not compact:
        s.sendall(b)
    elif b.count(0)==len(b):
        if time.monotonic()-last>=1:
            s.sendall(b"Z")
            return time.monotonic()
        return last
    else:s.sendall(b"P"+b)
    return time.monotonic()
def pcm(s,n,compact):
    if compact:
        while True:
            try:
                tag=exact(s,1)
                break
            except socket.timeout:
                # A Windows loopback device may stop producing frames entirely.
                if stop.is_set() or not audio.is_set() or s.getpeername()[0] not in sessions:raise
        if tag==b"Z":return None
        if tag!=b"P":raise ValueError("audio frame")
    return exact(s,n)
def play(s,compact=False):
    if not audio.is_set():
        send(s,"off")
        return
    send(s,"listen")
    rate=int(line(s))
    if rate not in (44100,48000,88200,96000,192000):raise ValueError("Sample rate")
    log.info("Audio connected %s / %s",s.getpeername()[0],"silence suppression" if compact else "legacy")
    players.add(s)
    try:
        if win:
            import sounddevice as sd
            a=next(h["default_output_device"] for h in sd.query_hostapis() if "WASAPI" in h["name"])
            with sd.RawOutputStream(device=a,samplerate=rate,channels=2,dtype="int16",latency=.045,extra_settings=sd.WasapiSettings(auto_convert=True)) as out:
                while audio.is_set():
                    data=pcm(s,rate//50*4,compact)
                    if data is None:continue
                    if audio.is_set():out.write(data)
        else:
            p=subprocess.Popen(["pacat","--playback","--raw","--rate="+str(rate),"--format=s16le","--channels=2","--latency-msec=45"],stdin=subprocess.PIPE)
            with worker_lock:children.add(p)
            try:
                while audio.is_set():
                    data=pcm(s,rate//50*4,compact)
                    if data is not None and audio.is_set():p.stdin.write(data)
            finally:
                p.terminate()
                p.wait()
                with worker_lock:children.discard(p)
    finally:
        players.discard(s)
def stream():
    for _ in range(20):
        if stop.is_set() or modern.wait(.1):break
    while not stop.is_set():
        if not audio.wait(.5):continue
        try:
            compact=modern.is_set()
            last=0
            with connect("pcm2" if compact else "sound") as s:
                if line(s)!="listen":
                    show("sound","Host audio off")
                    stop.wait(2)
                    continue
                if not audio.is_set():continue
                if not win:
                    sink=subprocess.check_output(["pactl","get-default-sink"],text=True).strip()
                    if not sink:raise ValueError()
                    rec=subprocess.Popen(["parec","--device="+sink+".monitor","--rate=48000","--channels=2","--format=s16le","--latency-msec=25","--raw"],stdout=subprocess.PIPE,stdin=subprocess.DEVNULL)
                    with worker_lock:children.add(rec)
                    try:
                        send(s,"48000")
                        show("sound","Sending desktop sound to the Host")
                        while audio.is_set():
                            b=rec.stdout.read(3840)
                            if not b:break
                            if audio.is_set():last=emit_pcm(s,b,compact,last)
                    finally:
                        rec.terminate()
                        rec.wait()
                        with worker_lock:children.discard(rec)
                else:
                    import pyaudiowpatch as pa
                    with pa.PyAudio() as ctx:
                        dev=ctx.get_default_wasapi_loopback()
                        rate=int(dev["defaultSampleRate"])
                        n=rate//50
                        with ctx.open(format=pa.paInt16,channels=2,rate=rate,input=True,input_device_index=dev["index"],frames_per_buffer=n) as src:
                            send(s,str(rate))
                            show("sound","Sending desktop sound to the Host")
                            while audio.is_set():
                                # WASAPI can stop delivering buffers when the last app goes idle.
                                # Keep shutdown and mute responsive instead of blocking in read().
                                available=src.get_read_available()
                                if 0<=available<n:
                                    if compact and time.monotonic()-last>=1:
                                        s.sendall(b"Z")
                                        last=time.monotonic()
                                    stop.wait(.012)
                                    continue
                                b=src.read(n,exception_on_overflow=False)
                                if audio.is_set():last=emit_pcm(s,b,compact,last)
        except Exception as e:
            problem("audio",e)
            if audio.is_set():show("sound","Waiting for Host audio" if isinstance(e,(OSError,EOFError)) else str(e))
            stop.wait(2)
        if not audio.is_set():show("sound","Audio off")
# Only the configured Host can request this one fixed desktop action.
# The parent UI retains the receipt through a helper restart.
receipt=os.getenv("STACKLINK_RECEIPT","")
if not re.fullmatch("[0-9a-f]{32}",receipt):receipt=""
sync_lock=threading.Lock()
request_id=""
deadline=0
waiting=set()
def request_sync():
    global request_id,deadline,waiting
    with sync_lock:
        request_id=os.urandom(16).hex()
        deadline=time.monotonic()+120
        waiting=set(pins)
        show("syncstatus","Reconnecting paired desktops…")
def sync_reply(ip,msg):
    with sync_lock:
        if ip not in waiting or time.monotonic()>=deadline:return ""
        if "receipt="+request_id in msg.split("\t")[2:]:
            waiting.remove(ip)
            show("synced",ip)
            show("syncstatus","Desktop confirmations %d/%d"%(len(pins)-len(waiting),len(pins)))
            return ""
        return "\tresync="+request_id
# A new Host helper means a new session, even at the same IP.
# Each Client handles its own recovery. Its first connection is already fresh.
master_session=os.urandom(16).hex()
class Recovery:
    def __init__(self):
        self.session=None
        self.last=None
        self.issued=False
    def observe(self,fields,now):
        session=next((v for v in fields if re.fullmatch("session=[a-f0-9]{32}",v)),None)
        changed=self.session is not None and session is not None and self.session!=session
        gap=self.last is not None and now-self.last>=10
        self.last=now
        if session:self.session=session
        if self.issued or any(re.fullmatch("resync=[a-f0-9]{32}",v) for v in fields):return False
        if changed or gap:
            self.issued=True
            return True
        return False
sessions={}
sessionlock=threading.Lock()
required={p["ip"] for p in peers if p["os"]=="Windows"}
def presence(ip,stream,online):
    with sessionlock:
        if online:sessions[ip]=stream
        elif sessions.get(ip) is stream:
            sessions.pop(ip,None)
            known_versions.discard(ip)
        log.info("Desktop %s %s",ip,"online" if online else "offline")
        show("desktops","ready" if required<=sessions.keys() else "waiting")
def serve(raw):
    try:
        with raw,wrap(raw,True) as s:
            kind=line(s)
            remote=s.getpeername()[0]
            if kind in ("sound","pcm2"):play(s,kind=="pcm2")
            elif kind=="push":receive(s)
            elif kind=="pull":
                while not stop.is_set():
                    try:p=outboxes[remote].get_nowait()
                    except queue.Empty:
                        send(s,"empty")
                        return
                    if isinstance(p,Relay):
                        if not p.claim():continue
                        try:
                            send(s,"file")
                            relay(p.src,s)
                        finally:p.finished.set()
                    else:
                        send(s,"file")
                        transmit(s,p)
                    return
            elif kind.startswith(("route ","route2 ")):
                op,dest=kind.split(" ",1)
                if dest==remote or dest not in sessions:return
                task=Relay(s)
                outboxes[dest].put_nowait(task)
                task.wait(dest,op=="route2")
            elif kind=="stats":
                while not stop.is_set():
                    msg=line(s)
                    if not msg.startswith("pc "):break
                    if sessions.get(remote) is not s:presence(remote,s,True)
                    record(remote,msg[3:])
                    if any(field.startswith("client=stable-") for field in msg.split("\t")[2:]) and remote not in known_versions:
                        log.info("Updated desktop verified %s / %s",remote,"stable-3" if "client=stable-3" in msg.split("\t") else "stable-1")
                        known_versions.add(remote)
                    if "view=1" in msg.split("\t")[2:]:clients_viewing[remote]=time.monotonic()
                    extra=""
                    if msg.endswith("\tgroup"):
                        extra="\t"+json.dumps(list(dashboard(remote)),ensure_ascii=False,separators=(",",":"))
                    send(s,cached+"\t"+hostname+extra+"\tstable=1\tview="+str(int(active_view()))+"\tsession="+master_session+sync_reply(remote,msg)+"\tscreen="+size_field()+("\tget" if not outboxes[remote].empty() else ""))
    except Exception as e:
        if not isinstance(e,EOFError):problem("inbound "+str(locals().get("kind","connect")).split(" ")[0][:8],e)
        if locals().get("kind") in ("push","pull"):show("file","Transfer interrupted. Drop again. "+str(e))
    finally:
        if locals().get("kind")=="stats" and "remote" in locals():presence(remote,s,False)
pending=threading.Event()
def poll():
    global fast_until
    requested=""
    recovery=Recovery()
    while not stop.is_set():
        try:
            with connect("stats") as s:
                while not stop.is_set():
                    send(s,"pc "+cached+"\t"+hostname+"\tscreen="+size_field()+"\tclient=stable-3\tview="+str(int(visible.is_set()))+"\treceipt="+receipt+"\tgroup")
                    msg=line(s)
                    show("pulse","connected")
                    fields=msg.split("\t")[2:]
                    if "stable=1" in fields:modern.set()
                    else:modern.clear()
                    if "view=1" in fields:fast_until=time.monotonic()+5
                    if recovery.observe(fields,time.monotonic()):show("recover","host")
                    for item in fields:
                        if re.fullmatch("resync=[0-9a-f]{32}",item):
                            token=item[7:]
                            if token not in (receipt,requested):
                                requested=token
                                show("resync",token)
                    if msg.endswith("\tget"):pending.set()
                    record(peer,msg)
                    parts=msg.split("\t")
                    if len(parts)>2 and parts[2].startswith("["):
                        for ip,name,value in json.loads(parts[2]):
                            if ip not in pins and ip!=local:readings[ip]=(time.monotonic(),name,value)
                    stop.wait(2)
        except Exception as e:
            problem("host link",e)
            publish()
            stop.wait(2)
def pulls():
    while pending.wait() and not stop.is_set():
        pending.clear()
        try:
            with connect("pull") as s:
                if line(s)=="file":
                    receive(s)
                    pending.set()
        except Exception as e:
            problem("incoming transfer",e)
            show("file","Incoming transfer interrupted")
def files():
    while not stop.is_set():
        try:
            try:dest,p=jobs.get(timeout=.4)
            except queue.Empty:continue
            route="route2 " if modern.is_set() else "route "
            with connect("push" if dest==peer else route+dest) as s:
                if dest!=peer:
                    while not stop.is_set():
                        result=line(s)
                        if result=="ready":break
                        if result!="queued":raise IOError()
                transmit(s,p)
        except Exception as e:
            problem("send",e)
            show("file","Transfer unavailable. Check link and drop again.")
            stop.wait(3)
def listen():
    while not stop.is_set():
        try:
            with socket.create_server((local,24843)) as srv:
                srv.settimeout(.5)
                while not stop.is_set():
                    try:raw,addr=srv.accept()
                    except socket.timeout:continue
                    if addr[0] in pins:call(serve,raw)
                    else:raw.close()
        except OSError as e:
            problem("listen",e)
            stop.wait(3)
cleanup_stale()
log.info("Started %s / stable-3 / %d peers","Host" if master else "Client",len(peers))
cached="Checking..."
show("name",peers[0]["name"])
call(screen_monitor)
call(monitor)
if not master:
    call(poll)
    call(stream)
    call(files)
    call(pulls)
else:
    if not required:show("desktops","ready")
    call(listen)
try:
    for cmd in sys.stdin:
        cmd=cmd.strip()
        if cmd=="view on":visible.set()
        elif cmd=="view off":visible.clear()
        elif cmd=="resync" and master:request_sync()
        elif cmd.startswith("drop "):
            try:
                dest,encoded=cmd[5:].split(" ",1)
                p=Path(base64.b64decode(encoded).decode("utf-8"))
                stamp,name,value=readings[dest]
                if time.monotonic()-stamp>=7 or value=="Desktop offline":raise ValueError()
                if not p.is_absolute() or not p.exists():raise ValueError()
                if master:outboxes[dest].put_nowait(p)
                else:jobs.put_nowait((dest,p))
                show("file","Queued for "+name+" • "+p.name)
            except (KeyError,ValueError,queue.Full):show("file","Destination unavailable or queue full. Try again.")
        elif cmd in ("on","off"):
            flag=home/"audio-off"
            if cmd=="on":
                flag.unlink(missing_ok=True)
                audio.set()
            else:
                flag.touch()
                audio.clear()
                for conn in players.copy():
                    interrupt(conn)
                if not master:show("sound","Audio off")

finally:shutdown()
