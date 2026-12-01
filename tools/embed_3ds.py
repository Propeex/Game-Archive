"""Embed pinned upstream Windows tools, not game files or keys.

The old 3dstool GitHub release predates GitHub asset digests. Its SHA-256
is pinned to the asset observed during the first CI build.
Makerom has an upstream-provided SHA-256. Preserve the existing update
allowlist by embedding archives into core.py.
"""
from pathlib import Path, PurePosixPath
import base64, hashlib, io, urllib.request, zipfile

ROOT=Path(__file__).resolve().parents[1]
TOOLS={
    '3dstool':('https://github.com/dnasdw/3dstool/releases/download/v1.2.6/3dstool.zip','481e20f445eb2f0f506d0d88cd750385bc8377670d681d6f66f584a176027806'),
    'makerom':('https://github.com/3DSGuy/Project_CTR/releases/download/makerom-v0.19.0/makerom-v0.19.0-win_x86_64.zip','88df4455e60556374e202d507f54ee03fac7493ec9554ab853157524b6d69db0'),
}
def main():
    payloads={};hashes={}
    for name,(url,expected) in TOOLS.items():
        req=urllib.request.Request(url,headers={'User-Agent':'GameArchive-build'})
        with urllib.request.urlopen(req,timeout=90) as response:data=response.read(5_000_001)
        h=hashlib.sha256(data).hexdigest()
        if len(data)>5_000_000 or expected and h!=expected:raise ValueError(name+' archive hash mismatch')
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            files=[PurePosixPath(x.filename.replace('\\','/')).name for x in z.infolist() if not x.is_dir()]
            if sum(x.lower()==name+'.exe' for x in files)!=1:raise ValueError(name+' unexpected layout: '+str(files))
            print(name,'package:',files)
        print(name,'SHA256:',h)
        # Retain only the executable and neighboring DLLs; do not include upstream ext_key.txt.
        clean=io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(data)) as src, zipfile.ZipFile(clean,'w',zipfile.ZIP_DEFLATED) as dest:
            member=next(x for x in src.infolist() if PurePosixPath(x.filename.replace('\\','/')).name.lower()==name+'.exe')
            parent=PurePosixPath(member.filename.replace('\\','/')).parent
            dest.writestr(name+'.exe',src.read(member))
            for info in src.infolist():
                p=PurePosixPath(info.filename.replace('\\','/'))
                if p.parent==parent and p.suffix.lower()=='.dll':dest.writestr(p.name,src.read(info))
        payload=clean.getvalue();payloads[name]=base64.b64encode(payload).decode('ascii');hashes[name]=hashlib.sha256(payload).hexdigest()
    core=ROOT/'_internal/core.py';s=core.read_text(encoding='utf-8')
    if 'CTR_TOOL_PAYLOADS={}' not in s or 'CTR_TOOL_HASHES={}' not in s:raise ValueError('Expected clean source')
    s=s.replace('CTR_TOOL_PAYLOADS={}','CTR_TOOL_PAYLOADS='+repr(payloads),1).replace('CTR_TOOL_HASHES={}','CTR_TOOL_HASHES='+repr(hashes),1)
    core.write_text(s,encoding='utf-8')
if __name__=='__main__':main()
