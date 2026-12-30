"""Run from the repository root with Python 3.10+."""
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import updater as u

class Updates(unittest.TestCase):
    def test_release(self):
        self.assertEqual(u.version("1.10.0")>u.version("1.9.9"),True)
        for bad in ("1.2.3-pre","1.2","1.0.2.3","../1.2.3","01.0.1"):
            self.assertRaises(ValueError,u.version,bad)
        raw=(ROOT/"downloads/update.json").read_bytes()
        info=u.verify(raw,ROOT/"release-public.pem")
        self.assertEqual(info["version"],(ROOT/"VERSION").read_text().strip())
        for name,checksum in info["sha256"].items():
            self.assertEqual(u.digest(ROOT/"downloads"/name),checksum)
        bad=bytearray(raw)
        i=raw.index(b'"signature": "')+len(b'"signature": "')
        bad[i]=65 if bad[i]!=65 else 66
        with self.assertRaises(Exception):u.verify(bytes(bad),ROOT/"release-public.pem")

    def test_stage(self):
        def download(name,out,limit):
            out.write((ROOT/"downloads"/name).read_bytes())
        with tempfile.TemporaryDirectory() as path:
            tmp=Path(path)
            with patch.object(u,"CACHE",tmp),patch.object(u,"PENDING",tmp/"pending.json"),patch.object(u,"fetch",download):
                self.assertEqual(u.check(),"current")
                with patch.object(u,"current",return_value=(0,0,0)):
                    self.assertTrue(u.check().startswith("ready "))
                    release=u.pending()
                    stage=tmp/"stage"
                    stage.mkdir()
                    u.unpack(u.package_path(release),stage,release["version"])
                    self.assertTrue((stage/"updater.py").is_file())
                    u.package_path(release).write_bytes(b"corrupt")
                    self.assertRaises(ValueError,u.pending)
                with patch.object(u,"current",return_value=(999,0,0)):
                    self.assertIsNone(u.pending())
                    self.assertEqual(u.check(),"current")

    def test_paths(self):
        for path in ["../bad","StackLink/devices.json","StackLink/tls/local.pem","StackLink/engine/../bad","/StackLink/setup.py","StackLink/runtime/C:/bad","StackLink/engine/..\\bad"]:
            self.assertRaises(ValueError,u.validate_member,path,True)

    def test_recovery(self):
        with tempfile.TemporaryDirectory() as path:
            folder=Path(path)
            stage=folder/"stage"
            stage.mkdir()
            for name in ("stacklink.py","VERSION","devices.json"):
                (folder/name).write_text("before")
                if name!="devices.json":(stage/name).write_text("after")
            def fail():raise OSError("simulated launch failure")
            self.assertRaises(OSError,u.replace_files,folder,stage,folder/"old",fail)
            for name in ("stacklink.py","VERSION","devices.json"):
                self.assertEqual((folder/name).read_text(),"before")
            u.replace_files(folder,stage,folder/"again",lambda:None)
            self.assertEqual((folder/"stacklink.py").read_text(),"after")
            self.assertEqual((folder/"devices.json").read_text(),"before")

if __name__=="__main__":unittest.main()
