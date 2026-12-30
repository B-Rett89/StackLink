from pathlib import Path
import os,sys,shutil,tempfile,time,threading,contextlib,psutil,re,queue,socket,json,base64,concurrent.futures
src=(Path(sys.argv[1])/"bridge.py").read_text(encoding="utf8")
def part(a,b):exec(src[src.index(a):src.index(b)],globals())
win=os.name=="nt"
stop=threading.Event()
def show(*args):pass
def problem(where,e):raise e
part('def exact(', 'def wrap(')
part('def validate(', 'def transmit(')
part('def commit(', 'players=set()')
part('def emit_pcm(', 'def play(')
with tempfile.TemporaryDirectory() as tmp:
 home=Path(tmp)
 inbox=home/"downloads";inbox.mkdir()
 ticket=home/("partial-"+"3"*32)
 ticket.write_text("99999999")
 orphan=inbox/(".stacklink-"+ticket.name)
 orphan.mkdir()
 (orphan/"part").write_bytes(b"data")
 normal=inbox/".receiving-private";normal.mkdir()
 cleanup_stale()
 assert normal.is_dir() and not ticket.exists() and not orphan.exists()
 def upload(i):
    a,b=socket.socketpair()
    with a,b:
        send(a,json.dumps(["same.txt",1]))
        a.sendall(bytes([i]))
        send(a,"done")
        receive(b)
        assert line(a)=="ok"
 with concurrent.futures.ThreadPoolExecutor(8) as pool:list(pool.map(upload,range(32)))
 assert {p.read_bytes()[0] for p in inbox.glob("*.txt")}==set(range(32))
 a,b=socket.socketpair()
 with a,b:
    send(a,json.dumps(["cut.txt",1000]))
    a.sendall(b"test");a.shutdown(socket.SHUT_WR)
    try:receive(b)
    except EOFError:pass
    else:raise AssertionError()
 assert not list(inbox.glob(".stacklink-*")) and not list(home.glob("partial-*")) and not (inbox/"cut.txt").exists()
 print("32 concurrent identical names, interrupted receive and orphan cleanup passed")
 a,b=socket.socketpair()
 with a,b:
    zero=bytes(3840)
    last=0
    for _ in range(50):last=emit_pcm(a,zero,True,last)
    assert pcm(b,len(zero),True)==None
    active=os.urandom(3840)
    emit_pcm(a,active,True,last)
    assert pcm(b,len(active),True)==active
 print("Suppressed silent frames and resumed bit-identical samples")
