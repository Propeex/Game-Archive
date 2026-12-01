import hashlib,io,tempfile,unittest,zipfile
from pathlib import Path
import updater
class TestUpdater(unittest.TestCase):
    def archive(self,extra=None):
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:
            for name in sorted(updater.REQUIRED):z.writestr(name,b'test fixture')
            if extra:z.writestr(extra,b'unsafe')
        return out.getvalue()
    def test_version(self):
        self.assertGreater(updater.version('v0.4.1'),updater.version('0.4.0'));self.assertIsNone(updater.version('v0.4.1-beta'))
    def test_valid_archive(self):
        with tempfile.TemporaryDirectory() as d:
            data=self.archive();updater.stage_zip(data,hashlib.sha256(data).hexdigest(),Path(d));self.assertTrue((Path(d)/'_internal/app.py').is_file())
    def test_invalid_hash(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):updater.stage_zip(self.archive(),'0'*64,Path(d))
    def test_protected_paths(self):
        for filename in ('../outside','Library/game.gba','BIOS/gba_bios.bin','_internal/.venv/secret','Trash/a','C:/danger'):
            with self.subTest(filename=filename),tempfile.TemporaryDirectory() as d:
                data=self.archive(filename)
                with self.assertRaises(ValueError):updater.stage_zip(data,hashlib.sha256(data).hexdigest(),Path(d))
    def test_missing_files(self):
        with tempfile.TemporaryDirectory() as d:
            out=io.BytesIO()
            with zipfile.ZipFile(out,'w') as z:z.writestr('_internal/app.py','fake')
            data=out.getvalue()
            with self.assertRaises(ValueError):updater.stage_zip(data,hashlib.sha256(data).hexdigest(),Path(d))
if __name__=='__main__':unittest.main()
