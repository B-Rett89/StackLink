"""Release validation and installation. All paths are local to this installation."""
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import ssl
import stat
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
import zipfile

WIN = sys.platform == "win32"
APP = Path(__file__).resolve().parent
COMMON = {"VERSION", "StackLink.png", "README.md", "setup.py", "bridge.py", "updater.py", "release-public.pem"}
WIN_FILES = COMMON | {"StackLink.exe", "SignIn.cs", "StackLink.cs", "StackLink.ico", "Deskflow.msi", "engine", "runtime"}
LINUX_FILES = COMMON | {"stacklink.py", "linux_support.py"}
ARCHIVE = "StackLink-Windows-x64.zip" if WIN else "StackLink-Linux.tar.gz"
BASE = "https://raw.githubusercontent.com/B-Rett89/StackLink/main/downloads/"
LIMIT = 180 * 1024 * 1024


def version(text):
    if not isinstance(text, str) or not re.fullmatch(r"(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}", text):
        raise ValueError("Invalid version")
    return tuple(map(int, text.split(".")))


def digest(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for part in iter(lambda: f.read(1024 * 512), b""):
            h.update(part)
    return h.hexdigest()


def validate_member(name, windows):
    parts = name.split("/")
    allowed = WIN_FILES if windows else LINUX_FILES
    if (len(parts) < 2 or parts[0] != "StackLink" or parts[1] not in allowed
            or any(not p or p.endswith((" ", ".")) or "\\" in p or ":" in p or "\0" in p for p in parts)
            or (len(parts) > 2 and parts[1] not in ("engine", "runtime"))):
        raise ValueError("Unexpected package entry")
    return parts[1:]


def unpack(package, dest, expected, windows=WIN):
    budget = 550 * 1024 * 1024
    with (zipfile.ZipFile(package) if windows else tarfile.open(package, "r:gz")) as archive:
        for index, item in enumerate(archive.infolist() if windows else archive):
            if windows:
                if item.is_dir() or stat.S_ISLNK(item.external_attr >> 16):
                    raise ValueError("Unexpected ZIP entry")
                name, size = item.filename, item.file_size
            else:
                if not item.isfile():
                    raise ValueError("Expected an ordinary file")
                name, size = item.name, item.size
            budget -= size
            if size < 0 or budget < 0 or index >= 12000:
                raise ValueError("Package too large")
            path = dest.joinpath(*validate_member(name, windows))
            path.parent.mkdir(parents=True, exist_ok=True)
            with (archive.open(item) if windows else archive.extractfile(item)) as src, path.open("xb") as out:
                shutil.copyfileobj(src, out, 256 * 1024)
    if {p.name for p in dest.iterdir()} != (WIN_FILES if windows else LINUX_FILES):
        raise ValueError("Incomplete update")
    if (dest / "VERSION").read_text().strip() != expected:
        raise ValueError("Package version mismatch")
    if windows:
        for name in ("runtime/python.exe", "engine/deskflow-core.exe", "StackLink.exe"):
            if not (dest / name).is_file():
                raise ValueError("Missing application component")
    else:
        (dest / "stacklink.py").chmod(0o755)
    for path in dest.glob("*.py"):
        compile(path.read_bytes(), str(path), "exec")


def replace_files(target, staged, backup, launch):
    """Keep unrelated files and the Linux profile intact. Undo a failed swap."""
    backup.mkdir()
    previous, installed = [], []
    if (staged / "engine").is_dir():
        settings = target / "engine/settings/Deskflow.conf"
        if settings.is_file():
            shutil.copyfile(settings, staged / "engine/settings/Deskflow.conf")
    try:
        for src in sorted(staged.iterdir(), key=lambda p: p.name == "VERSION"):
            dst = target / src.name
            if dst.is_symlink():
                raise ValueError("Application contains a symbolic link")
            if dst.exists():
                dst.replace(backup / dst.name)
                previous.append(dst)
            src.replace(dst)
            installed.append(dst)
        launch()
    except BaseException:
        for dst in reversed(installed):
            dst.replace(staged / dst.name)
        for dst in reversed(previous):
            (backup / dst.name).replace(dst)
        raise

PROFILE = (Path(os.environ["LOCALAPPDATA"]) if WIN else Path.home()/".local/share")/"StackLink"
CACHE = PROFILE/"updates"/hashlib.sha256(os.fsencode(APP)).hexdigest()[:16]
PENDING = CACHE/"pending.json"


def verify(data, public, windows=WIN):
    if len(data)>16384:
        raise ValueError("Oversized update metadata")
    envelope=json.loads(data)
    payload=base64.b64decode(envelope["payload"],validate=True)
    signature=base64.b64decode(envelope["signature"],validate=True)
    if windows:
        from cryptography.hazmat.primitives import hashes,serialization
        from cryptography.hazmat.primitives.asymmetric import padding
        key=serialization.load_pem_public_key(public.read_bytes())
        key.verify(signature,payload,padding.PKCS1v15(),hashes.SHA256())
    else:
        with tempfile.TemporaryDirectory() as tmp:
            sig=Path(tmp)/"sig"
            sig.write_bytes(signature)
            subprocess.run(["openssl","dgst","-sha256","-verify",str(public),"-signature",str(sig)],
                           input=payload,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=10)
    release=json.loads(payload)
    version(release["version"])
    if release["product"]!="StackLink" or not re.fullmatch("[0-9a-f]{64}",release["sha256"][ARCHIVE]):
        raise ValueError("Invalid release")
    return release


def fetch(name, output, limit):
    url=BASE+name
    start=time.monotonic()
    with urllib.request.urlopen(url,timeout=15,context=ssl.create_default_context()) as response:
        if response.geturl()!=url:
            raise ValueError("Unexpected update origin")
        while True:
            chunk=response.read(256*1024)
            if not chunk:break
            limit-=len(chunk)
            if limit<0 or time.monotonic()-start>300:
                raise ValueError("Update exceeds limits")
            output.write(chunk)


def current():
    return version((APP/"VERSION").read_text().strip())


def package_path(info):
    return CACHE/(info["sha256"][ARCHIVE]+".pkg")


def pending():
    if not PENDING.is_file():return None
    info=verify(PENDING.read_bytes(),APP/"release-public.pem")
    if version(info["version"])<=current():return None
    if digest(package_path(info))!=info["sha256"][ARCHIVE]:
        raise ValueError("Staged update checksum mismatch")
    return info


def check(manual=False):
    import io
    CACHE.mkdir(parents=True,exist_ok=True,mode=0o700)
    for old in CACHE.glob("runner-*"):
        if old.is_dir() and not old.is_symlink() and time.time()-old.stat().st_mtime>600:
            shutil.rmtree(old,ignore_errors=True)
    buf=io.BytesIO()
    fetch("update.json",buf,16384)
    data=buf.getvalue()
    info=verify(data,APP/"release-public.pem")
    if version(info["version"])<=current():
        return "current"
    target=package_path(info)
    if not manual and (CACHE/("failed-"+info["version"])).exists():
        return "failed"
    if PENDING.is_file():
        try:previous=pending()
        except Exception:previous=None
        if previous and version(previous["version"])>=version(info["version"]):
            return "ready "+previous["version"]
    with tempfile.TemporaryDirectory(dir=CACHE) as temp:
        pkg=Path(temp)/"new"
        with pkg.open("xb") as f:fetch(ARCHIVE,f,LIMIT)
        if digest(pkg)!=info["sha256"][ARCHIVE]:
            raise ValueError("Download checksum mismatch")
        pkg.replace(target)
        manifest=Path(temp)/"verified"
        manifest.write_bytes(data)
        manifest.replace(PENDING)
    return "ready "+info["version"]


def restart(flags):
    cmd=[str(APP/"StackLink.exe")] if WIN else [sys.executable,str(APP/"stacklink.py")]
    proc=subprocess.Popen(cmd+flags,cwd=APP,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    try:
        code=proc.wait(timeout=2)
        if code!=0:raise RuntimeError("Restart failed")
    except subprocess.TimeoutExpired:pass


def finish(parent,stage,flags):
    import psutil
    process=psutil.Process(parent)
    (stage/"waiting").touch()
    try:
        process.wait(timeout=75)
    except psutil.TimeoutExpired:
        shutil.rmtree(stage,ignore_errors=True)
        return
    info=None
    try:
        info=pending()
        if not info:raise ValueError("No pending update")
        # Re-extract only from the signed and verified archive after the UI exits.
        target=stage/"new"
        target.mkdir()
        unpack(package_path(info),target,info["version"])
        if (target/"release-public.pem").read_bytes()!=(APP/"release-public.pem").read_bytes():
            raise ValueError("Release trust key mismatch")
        replace_files(APP,target,stage/"previous",lambda:restart(flags))
    except Exception as exc:
        if info:(CACHE/("failed-"+info["version"])).touch()
        (CACHE/"last-error.txt").write_text(type(exc).__name__)
        PENDING.unlink(missing_ok=True)
        if not (stage/"previous").exists() or not any((stage/"previous").iterdir()):
            shutil.rmtree(stage,ignore_errors=True)
        restart(flags)
        return
    PENDING.unlink(missing_ok=True)
    package_path(info).unlink(missing_ok=True)
    (CACHE/"last-error.txt").unlink(missing_ok=True)
    shutil.rmtree(stage,ignore_errors=True)


def prepare(parent,flags):
    info=pending()
    if not info:return "current"
    stage=Path(tempfile.mkdtemp(prefix=".stacklink-update-",dir=APP))
    try:
        python=sys.executable
        if WIN:
            # Run outside the installed interpreter so Windows can replace its DLLs.
            runner=Path(tempfile.mkdtemp(prefix="runner-",dir=CACHE))
            shutil.copytree(APP/"runtime",runner/"runtime",ignore=shutil.ignore_patterns("__pycache__"))
            python=str(runner/"runtime/python.exe")
        args=[python,"-I","-X","utf8",str(APP/"updater.py"),"finish",str(parent),str(stage)]+flags
        proc=subprocess.Popen(args,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                              creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0,start_new_session=not WIN)
        for _ in range(200):
            if (stage/"waiting").exists():return "restart"
            if proc.poll() is not None:break
            time.sleep(.05)
        proc.terminate()
        raise RuntimeError("Update worker did not start")
    except Exception:
        shutil.rmtree(stage,ignore_errors=True)
        raise


def main(args):
    if args[0]=="finish":
        stage=Path(args[2]).resolve()
        if stage.parent!=APP or not stage.name.startswith(".stacklink-update-"):raise ValueError("Bad staging path")
        finish(int(args[1]),stage,[s for s in args[3:] if s in ("--start","--stopped","--tray")])
        return
    if args[0]=="install":
        print(prepare(int(args[1]),args[2:]))
    elif args[0]=="check":
        print(check("--manual" in args))
    elif args[0]=="status":
        print("failed" if (CACHE/"last-error.txt").exists() else "current")
    else:raise ValueError("Unknown update command")


if __name__=="__main__":
    try:main(sys.argv[1:])
    except Exception as e:
        print("error "+type(e).__name__)
        sys.exit(1)
