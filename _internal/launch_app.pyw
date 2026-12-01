"""GUI entry point, recording unexpected startup failures without a console."""
from pathlib import Path
import sys, traceback
base=Path(__file__).resolve().parent
try:
    from app import main
    sys.exit(main())
except Exception:
    with (base/'startup.log').open('a',encoding='utf-8') as log:log.write('\n'+traceback.format_exc())
    import ctypes
    ctypes.windll.user32.MessageBoxW(None,'Game Archive could not start. See _internal\\startup.log.','Game Archive',16)
