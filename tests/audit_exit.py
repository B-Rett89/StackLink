import os
if os.name!="nt": raise SystemExit("This integration test requires an isolated Windows profile.")
import os,sys,shutil,tempfile,subprocess,json,time,threading,base64
from pathlib import Path
app=Path(".").resolve()
with tempfile.TemporaryDirectory(dir=".") as tmp:
 tmp=Path(tmp).resolve()
 envs=[]
 cards=[]
 for k in range(3):
    env=dict(os.environ,LOCALAPPDATA=str(tmp/str(k)),USERPROFILE=str(tmp/str(k)),PYTHONUTF8="1")
    d=json.loads(subprocess.check_output([sys.executable,"-I",str(app/"setup.py"),"--card"],env=env))
    d.update(name="D"+str(k),ip="127.0.0."+str(k+1),x=k,y=1)
    envs.append(env)
    cards.append(d)
 for i,e in enumerate(envs):
    home=Path(e["LOCALAPPDATA"])/"StackLink"
    (home/"role").write_text("client" if i else "server")
    (home/"audio-off").touch()
    cfg=[dict(cards[i],x=1),cards[0]] if i else cards
    test=(app/"setup.py").read_text().split('if __name__=="__main__"')[0]
    (tmp/"cfg.py").write_text(test+'\nwriteconfig(json.loads(sys.argv[1]))',encoding="utf8")
    subprocess.check_call([sys.executable,"-I",str(tmp/"cfg.py"),json.dumps(cfg)],env=e)
 print((tmp/"0/StackLink/layout.conf").read_text())
 test=(app/"bridge.py").read_text().replace("24843","28587").replace("peer,28587),4","peer,28587),4,source_address=(local,0)")
 (tmp/"bridge.py").write_text(test,encoding="utf8")


 (tmp/"silent.py").write_text(test.split('cached="Checking..."')[0]+"""
with connect("sound") as s:
 assert line(s)=="listen"
 send(s,"48000")
 for i in range(200):
    s.sendall(bytes(3840))
    if i==50:print("streaming",flush=True)
    time.sleep(.02)
""",encoding="utf8")
 def launch(name,i):
    return subprocess.Popen([sys.executable,"-I","-X","utf8","-u",str(tmp/name)],env=envs[i],stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
 for audio in [False,False,True]:
    if audio:(tmp/"0/StackLink/audio-off").unlink()
    m=launch("bridge.py",0)
    time.sleep(3)
    if audio:
        c=launch("silent.py",1)
        print("silent playback",c.stdout.readline())
    m.stdin.close()
    rc=m.wait(timeout=12)
    print("audio",audio,"helper shutdown",hex(rc&0xffffffff),"log",m.stdout.read()[-120:])
    if audio:
        c.wait(timeout=8)
        print("stream end",c.stdout.read()[-140:])
