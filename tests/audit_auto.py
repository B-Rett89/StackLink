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

 ps=[]
 logs=[[],[],[]]
 def launch(i,receipt=""):
    e=dict(envs[i],STACKLINK_RECEIPT=receipt)
    p=subprocess.Popen([sys.executable,"-I","-X","utf8","-u",str(tmp/"bridge.py")],env=e,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    ps.append(p)
    def consume():
        for row in p.stdout:logs[i].append(row.decode("utf8").strip())
    threading.Thread(target=consume,daemon=True).start()
    return p
 def wait(i,prefix):
    for n in range(120):
        for row in logs[i]:
            if row.startswith(prefix):return row.split(" ",1)[1]
        time.sleep(.1)
    raise Exception((i,prefix,logs[i][-10:]))
 try:
    m=launch(0)
    a=launch(1)
    wait(1,"pulse ")
    b=launch(2)
    wait(2,"pulse ")
    assert not any("recover host" in row for log in logs for row in log)
    m.terminate();m.wait()
    time.sleep(1)
    m=launch(0)
    for i in (1,2):wait(i,"recover ")
    time.sleep(4)
    for i in (1,2):assert logs[i].count("recover host")==1
    a.terminate();a.wait()
    logs[1].clear()
    a=launch(1)
    wait(1,"pulse ")
    time.sleep(3)
    assert logs[2].count("recover host")==1 and "recover host" not in logs[1]
    print("Master restarted: one recovery per client. Single client restart: healthy peer unaffected.")
 finally:
    for p in ps:
        if p.poll() is None:p.terminate()
        p.wait()
