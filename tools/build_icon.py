"""Recreate the Windows icon using the original v0.4.0 64 px icon artwork."""
from pathlib import Path
from PIL import Image

root = Path(__file__).resolve().parents[1]
image = Image.open(root / "tools/archive-icon.png").convert("RGBA")
image.resize((256, 256), Image.Resampling.LANCZOS).save(
    root / "_internal/archive.ico", sizes=[(16,16),(24,24),(32,32),(48,48),(64,64),(128,128),(256,256)]
)
