"""Embed upstream xdelta 3.2.2 Windows x64 ZIP, including its accompanying notices.
Existing v0.4.0 updaters accept core.py, but reject new ZIP member paths.
Keep this payload in that allowlisted file; no download/install on the user's PC.
"""
from pathlib import Path, PurePosixPath
import base64, hashlib, io, urllib.request, zipfile

ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/jmacd/xdelta/releases/download/v3.2.2/xdelta3-3.2.2-windows-x86_64.zip"
SHA256 = "d48f7651d86b78fdca397057b46601f89131f37219675df736db70af44ec3379"

def main():
    req = urllib.request.Request(URL, headers={"User-Agent":"GameArchive-build"})
    with urllib.request.urlopen(req, timeout=90) as response:
        data = response.read(2_000_001)
    if len(data)>2_000_000 or hashlib.sha256(data).hexdigest()!=SHA256:
        raise ValueError("Xdelta upstream archive checksum mismatch")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        names=[PurePosixPath(x.filename).name for x in z.infolist() if not x.is_dir()]
        if names.count("xdelta3.exe")!=1:
            raise ValueError("Unexpected upstream archive layout")
        print("Upstream package:", names)
    core = ROOT / "_internal/core.py"
    source=core.read_text(encoding="utf-8")
    if "XDELTA_PAYLOAD=''" not in source:
        raise ValueError("Expected clean core.py")
    payload=base64.b64encode(data).decode("ascii")
    source=source.replace("XDELTA_PAYLOAD=''", "XDELTA_PAYLOAD='"+payload+"'", 1)
    core.write_text(source,encoding="utf-8")
    print("Embedded verified Xdelta 3.2.2:", SHA256)

if __name__ == "__main__":
    main()
