"""The independent product never falls back to the previous app's data path."""
import os,sys,tempfile
from pathlib import Path

PROJECT=Path(__file__).resolve().parent.parent

def default_root(install_dir,appdata=None):
    install=Path(install_dir).resolve()
    # Preserve the existing project/app + project/library installation layout.
    legacy=install.parent/'library'
    if install.name.lower()=='app' and (legacy/'data/library.sqlite3').is_file():return legacy
    return install/'library'

def select_root():
    if os.environ.get('AGMATH_HOME'):return Path(os.environ['AGMATH_HOME']).expanduser().resolve()
    if not getattr(sys,'frozen',False):return PROJECT/'library'
    candidate=default_root(Path(sys.executable).parent)
    try:
        candidate.mkdir(parents=True,exist_ok=True)
        # Probe actual write access, including protected Program Files locations.
        with tempfile.TemporaryFile(dir=candidate):pass
        return candidate
    except PermissionError:
        if (candidate/'data/library.sqlite3').exists():raise
        return Path(os.environ.get('LOCALAPPDATA',Path.home()/'AppData/Local'))/'AGMath'

ROOT=select_root()
TEMP=ROOT/'temp'
TEMP.mkdir(parents=True,exist_ok=True)
for name in ('TEMP','TMP','TMPDIR'):
    os.environ[name]=str(TEMP)
tempfile.tempdir=str(TEMP)
