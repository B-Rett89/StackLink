from pathlib import Path
import os, sys, subprocess, secrets, base64, json, hashlib, re
from cryptography.hazmat.primitives import hashes, serialization as ser
from cryptography.hazmat.primitives.asymmetric import rsa, padding

folder=Path(os.environ["LOCALAPPDATA"])/"StackLinkSigning"
private=folder/"publisher.dpapi"
public=Path("release-public.pem")

def dpapi(data,operation):
    assert operation in ("Protect","Unprotect")
    cmd=("Add-Type -AssemblyName System.Security; $ErrorActionPreference='Stop';"
         "$data=[Convert]::FromBase64String([Console]::In.ReadToEnd());"
         "[Console]::Write([Convert]::ToBase64String([Security.Cryptography.ProtectedData]::"
         +operation+"($data,$null,[Security.Cryptography.DataProtectionScope]::CurrentUser)))")
    return base64.b64decode(subprocess.check_output([os.path.join(os.environ["SystemRoot"],"System32","WindowsPowerShell","v1.0","powershell.exe"),"-NoProfile","-NonInteractive","-Command",cmd],input=base64.b64encode(data)),validate=True)

def encoded(key):
    return key.public_key().public_bytes(ser.Encoding.PEM,ser.PublicFormat.SubjectPublicKeyInfo)

def protect(key):
    if private.exists():raise FileExistsError("Working key already exists")
    if public.exists() and public.read_bytes()!=encoded(key):raise ValueError("Public key mismatch")
    raw=key.private_bytes(ser.Encoding.DER,ser.PrivateFormat.PKCS8,ser.NoEncryption())
    folder.mkdir(exist_ok=True)
    with private.open("xb") as f:f.write(dpapi(raw,"Protect"))
    if not public.exists():public.write_bytes(encoded(key))

def load():
    key=ser.load_der_private_key(dpapi(private.read_bytes(),"Unprotect"),password=None)
    if encoded(key).strip()!=public.read_bytes().replace(b"\r\n",b"\n").strip():raise ValueError("Wrong signing key")
    return key

def main():
    if sys.argv[1:2]==["init"]:
        backup=Path(sys.argv[2])
        recovery=private.parent/"recovery-code.txt"
        if public.exists() or recovery.exists() or private.exists():raise FileExistsError("Use an existing key")
        key=rsa.generate_private_key(public_exponent=65537,key_size=3072)
        password=secrets.token_urlsafe(32).encode()
        with recovery.open("xb") as f:f.write(password+b"\n")
        with backup.open("xb") as f:
            f.write(key.private_bytes(ser.Encoding.PEM,ser.PrivateFormat.PKCS8,ser.BestAvailableEncryption(password)))
        restored=ser.load_pem_private_key(backup.read_bytes(),password=recovery.read_bytes().strip())
        assert encoded(restored)==encoded(key)
        protect(restored)
        assert encoded(load())==encoded(key)
        print("Working key and encrypted backup verified.")
    elif sys.argv[1:2]==["restore"]:
        import getpass
        if not public.is_file():raise ValueError("Restore from a checkout containing the original public key")
        protect(ser.load_pem_private_key(Path(sys.argv[2]).read_bytes(),getpass.getpass("Backup recovery code: ").strip().encode()))
        load()
    elif sys.argv[1:]==["sign"]:
        key=load()
        version=Path("VERSION").read_text().strip()
        if not re.fullmatch(r"[0-9]+\.[0-9]+\.[0-9]+",version):raise ValueError("Use major.minor.patch")
        folder=Path("downloads")
        files={name:hashlib.sha256((folder/name).read_bytes()).hexdigest() for name in ["StackLink-Linux.tar.gz","StackLink-Windows-x64.zip"]}
        payload=json.dumps(dict(product="StackLink",version=version,sha256=files),sort_keys=True,separators=(",",":")).encode()
        sign=key.sign(payload,padding.PKCS1v15(),hashes.SHA256())
        key.public_key().verify(sign,payload,padding.PKCS1v15(),hashes.SHA256())
        (folder/"update.json").write_bytes(json.dumps(dict(payload=base64.b64encode(payload).decode(),signature=base64.b64encode(sign).decode()),indent=2).encode()+b"\n")
        (folder/"SHA256SUMS").write_bytes("".join(f"{h}  {name}\n" for name,h in files.items()).encode())
        print("Signed StackLink",version)
    else:raise SystemExit("Use init <backup>, restore <backup> or sign")
if __name__=="__main__":main()
