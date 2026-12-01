"""Create release-only ZIP. Never package personal data or virtual environments."""
from pathlib import Path
import hashlib, sys, zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "_internal"))
from updater import ALLOWED, REQUIRED, ASSET, stage_zip
import tempfile

def main():
    from core import XDELTA_PAYLOAD, CTR_TOOL_PAYLOADS
    if not XDELTA_PAYLOAD or not CTR_TOOL_PAYLOADS:
        raise RuntimeError('Embed Xdelta and 3DS engines before packaging.')
    out = ROOT / "dist"
    out.mkdir(exist_ok=True)
    archive = out / ASSET
    required = REQUIRED | {"Game Archive.exe", "_internal/archive.ico"}
    missing = [name for name in required if not (ROOT / name).is_file()]
    if missing:
        raise FileNotFoundError(", ".join(missing))
    with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for name in sorted(ALLOWED):
            path = ROOT / name
            if path.is_file() and not path.is_symlink():
                z.write(path, name)
    data = archive.read_bytes()
    digest = hashlib.sha256(data).hexdigest()
    with tempfile.TemporaryDirectory() as stage:
        stage_zip(data, digest, stage)
    (out / (ASSET + ".sha256")).write_text(digest + "  " + ASSET + "\n", encoding="ascii")
    print(archive, len(data), digest)
if __name__ == "__main__":
    main()
