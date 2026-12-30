"""Test the shipped editor with a disposable local profile. Use xvfb-run on headless Linux."""
from pathlib import Path
import json, os, runpy, sys, tempfile, tkinter as tk
from tkinter import colorchooser
from unittest.mock import patch
root=Path(sys.argv[1] if len(sys.argv)>1 else ".").resolve()
sys.path.insert(0,str(root))

def children(w):
    for c in w.winfo_children():
        yield c
        yield from children(c)

def button(w,label):
    return next(c for c in children(w) if isinstance(c,tk.Button) and c.cget("text")==label)

with tempfile.TemporaryDirectory() as tmp,patch.dict(os.environ,HOME=tmp,LOCALAPPDATA=tmp):
    base=Path(tmp)/("StackLink" if os.name=="nt" else ".local/share/StackLink")
    path=base/"theme.json"
    sys.argv=[str(root/"setup.py"),"--themes"]
    def show(fn):
        seen=[]
        def interact(window):
            window.update()
            assert window.winfo_reqheight()<730
            seen.append(True)
            fn(window)
        with patch.object(tk.Tk,"mainloop",interact):
            try:runpy.run_path(sys.argv[0],run_name="__main__")
            except SystemExit as e:assert not e.code
        assert seen
    for index,name in enumerate(["Classic","Daylight","Midnight","Orchid","Ember","Sage"]):
        def select(window):
            tiles=[w for w in children(window) if isinstance(w,tk.Canvas)]
            assert len(tiles)==6
            tiles[index].event_generate("<Button-1>",x=5,y=5)
            button(window,"Apply theme").invoke()
        show(select)
        data=json.loads(path.read_text())
        assert data["name"]==name,(name,data)
        print(name,data["colors"]["accent"])
    def customize(window):
        fields=[w for w in children(window) if isinstance(w,tk.Entry)]
        assert len(fields)==4
        with patch.object(colorchooser,"askcolor",return_value=((0,0,0),"#102030")):
            next(w for w in children(window) if isinstance(w,tk.Button) and w.cget("text")=="").invoke()
        assert fields[0].get()=="#102030"
        assert button(window,"Apply theme").cget("state")=="disabled"
        for field,color in zip(fields[1:],["#FFEEDD","#405060","#FFBA42"]):
            field.delete(0,"end")
            field.insert(0,color)
        assert button(window,"Apply theme").cget("state")=="normal"
        button(window,"Apply theme").invoke()
    show(customize)
    data=json.loads(path.read_text())
    assert data["name"]=="Custom" and data["custom"]==["#102030","#FFEEDD","#405060","#FFBA42"]
    def discard(window):
        button(window,"Reset to Classic").invoke()
        button(window,"Cancel").invoke()
    show(discard)
    assert json.loads(path.read_text())==data
    show(lambda w:(button(w,"Reset to Classic").invoke(),button(w,"Apply theme").invoke()))
    assert json.loads(path.read_text())["name"]=="Classic"
    show(lambda w:(button(w,"Load custom").invoke(),button(w,"Apply theme").invoke()))
    assert json.loads(path.read_text())==data
    print("Custom color picker, contrast, reset, cancel and saved custom passed")
