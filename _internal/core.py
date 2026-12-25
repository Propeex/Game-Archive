from legacy import *
from platforms import PLATFORMS, BIOS, OPTIONAL, ALL_REQUIRED, BIOS_ZIP, bios_supported, canonical_platform, sort_platforms
import hashlib, datetime, tempfile, subprocess, json, time, shlex
from contextlib import closing, contextmanager
import zlib, base64, io, zipfile, urllib.request
from pathlib import Path

HASH_LENGTHS={'md5':32,'crc32':8,'sha256':64}
BINARY_PATCH_SUFFIXES=('.ips','.bps','.xdelta','.xdelta3','.vcdiff')
# Some GameCube releases (e.g. Zelda OoT GC) contain extracted N64 ROMs.
GC_N64_SUFFIXES=('.z64','.n64','.v64','.64')
N64_ROM_HEADERS=(b'\x80\x37\x12\x40',b'\x37\x80\x40\x12',b'\x40\x12\x37\x80')
def gc_n64_extract(path):
    path=Path(path)
    if path.suffix.lower() not in GC_N64_SUFFIXES:return False
    with path.open('rb') as f:header=f.read(4)
    if path.stat().st_size<64 or header not in N64_ROM_HEADERS:
        raise ValueError('GC 추출 N64 ROM 헤더 오류: '+path.name+' (Z64/N64/V64 형식 확인 필요)')
    return True
def file_hashes(p):
    md=hashlib.md5(); sha=hashlib.sha256(); crc=0
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            md.update(b); sha.update(b); crc=zlib.crc32(b,crc)
    return {'md5':md.hexdigest(),'crc32':f'{crc & 0xffffffff:08x}','sha256':sha.hexdigest()}

def report_progress(progress,stage,done=0,total=0):
    if progress:progress(stage,int(done),int(total))

def digest(p,method='sha256',progress=None,stage='SHA-256 검사'):
    method=method.lower()
    if method=='crc32':return file_hashes(p)[method]
    h=hashlib.new(method);p=Path(p);total=p.stat().st_size;done=0;last=0
    report_progress(progress,stage,0,total)
    with p.open('rb') as f:
        for b in iter(lambda:f.read(4*1024*1024),b''):
            h.update(b);done+=len(b)
            now=time.monotonic()
            if progress and now-last>=0.25:
                report_progress(progress,stage,done,total);last=now
    report_progress(progress,stage,done,total)
    return h.hexdigest()

def copy_with_sha256(source,destination,progress=None,stage='파일 복사 및 SHA-256 검사'):
    source,destination=Path(source),Path(destination);h=hashlib.sha256()
    total=source.stat().st_size;done=0;last=0
    report_progress(progress,stage,0,total)
    with source.open('rb') as src,destination.open('xb') as dst:
        before=os.fstat(src.fileno())
        for chunk in iter(lambda:src.read(4*1024*1024),b''):
            dst.write(chunk);h.update(chunk);done+=len(chunk)
            if time.monotonic()-last>=0.25:report_progress(progress,stage,done,total);last=time.monotonic()
        after=os.fstat(src.fileno())
        if done!=total or (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns):raise ValueError('복사 중 원본 파일이 변경되었습니다.')
    shutil.copystat(source,destination)
    report_progress(progress,stage,done,total)
    return h.hexdigest()

def expected_hashes(values):
    if isinstance(values,str):values={'md5':values}
    result={}
    for key,value in values.items():
        value=value.strip().lower()
        if not value:continue
        if key not in HASH_LENGTHS or not re.fullmatch('[a-f0-9]{'+str(HASH_LENGTHS[key])+'}',value):
            raise ValueError(f'{key.upper()}: {HASH_LENGTHS.get(key,0)}자리 16진수 필요')
        result[key]=value
    return result

def check_hashes(actual,expected):
    mismatches=[f'{key.upper()}: {actual[key]}' for key,value in expected.items() if actual[key]!=value]
    if mismatches:raise ValueError('해시 불일치: '+', '.join(mismatches))

def canonical_name(name,role,region='',updated=False,dlc=False):
    if role=='original':
        base=slug(name+' '+region+'판' if region and region!='한국' else name)
        suffix=' 업데이트, DLC 적용' if updated and dlc else ' 업데이트 적용' if updated else ' DLC 적용' if dlc else ''
        return base[:80-len(suffix)].rstrip()+suffix if suffix else base
    return slug(name if role=='korean' else name+' '+ROLES[role])

def wua_patch_archive(path):
    # Only an external, flat archive can be renamed without changing the
    # names of loose Wii U replacement files or their internal layout.
    path=Path(path)
    return len(path.parts)==1 and path.suffix.lower() in ('.zip','.7z','.rar')

def stamp(p,year,month=1,day=1):
    t=datetime.datetime(year,month or 1,day or 1).timestamp(); os.utime(p,(p.stat().st_atime,t))

def display_date(row):
    precision=row['date_precision'];return f"{row['year']:04d}."+(f"{row['month']:02d}" if precision>=2 else 'XX')+'.'+(f"{row['day']:02d}" if precision>=3 else 'XX')

def guess(names):
    text=' '.join(names); regions={'일본':r'\b(?:Japan|JPN)\b|일본','북미':r'\b(?:USA|US|North America)\b|북미','유럽':r'\b(?:Europe|EUR)\b|유럽','세계':r'\bWorld\b|세계','한국':r'\b(?:Korea|KOR)\b|한국'}
    matched=[r for r,pat in regions.items() if re.search(pat,text,re.I)]
    rev=list(dict.fromkeys(re.findall(r'\b(?:Rev(?:ision)?\s*[\w.]+|v\d+(?:\.\d+)+)\b',text,re.I)))
    return (matched[0] if len(matched)==1 else ''),', '.join(rev)

class Store(Archive):
    def __init__(self,root,data=None):
        self.root=Path(root).resolve(); self.root.mkdir(parents=True,exist_ok=True)
        self.library=self.root/'Library'; self.library.mkdir(exist_ok=True)
        self.data=Path(data or Path(os.environ.get('LOCALAPPDATA',Path.home()/'.local/share'))/'GameArchive').resolve(); self.data.mkdir(parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.data/'Library.sqlite3'); self.db.row_factory=sqlite3.Row; self.db.execute('PRAGMA foreign_keys=ON'); self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS nodes(id TEXT PRIMARY KEY,parent TEXT REFERENCES nodes(id) ON DELETE CASCADE,kind TEXT NOT NULL,name TEXT NOT NULL,folder TEXT NOT NULL,year INTEGER,platform TEXT DEFAULT '',relation TEXT DEFAULT '',remake_no INTEGER,recommended INTEGER DEFAULT 0,official TEXT DEFAULT 'no',fan TEXT DEFAULT 'no',expected INTEGER DEFAULT 1,notes TEXT DEFAULT '');
        CREATE TABLE IF NOT EXISTS tabs(node TEXT REFERENCES nodes(id) ON DELETE CASCADE,role TEXT,PRIMARY KEY(node,role));
        CREATE TABLE IF NOT EXISTS bundles(id TEXT PRIMARY KEY,node TEXT REFERENCES nodes(id) ON DELETE CASCADE,role TEXT,region TEXT,memo TEXT,manifest TEXT,deleted INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS firmware(platform TEXT,name TEXT,sha256 TEXT,PRIMARY KEY(platform,name));
        CREATE TABLE IF NOT EXISTS source_hashes(bundle TEXT PRIMARY KEY REFERENCES bundles(id) ON DELETE CASCADE, hashes TEXT NOT NULL);''')
        self.upgrade()
    def upgrade(self):
        cols={x[1] for x in self.db.execute('PRAGMA table_info(nodes)')}
        rec_cols=self.db.execute('PRAGMA table_info(recommendations)').fetchall()
        old_rec=bool(rec_cols) and sum(bool(x[5]) for x in rec_cols)==1
        legacy_switch=bool(self.db.execute("SELECT 1 FROM nodes WHERE kind IN ('game','version','edition') AND UPPER(TRIM(platform)) IN ('NSW','NSW2') LIMIT 1").fetchone())
        needs_upgrade=not {'month','day','date_precision','rom_required','platform_active'}<=cols or old_rec or legacy_switch or not self.db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='wua_contents'").fetchone()
        if needs_upgrade and self.db.execute('SELECT 1 FROM nodes LIMIT 1').fetchone():self.backup()
        with self.db:
            if 'platform_active' not in cols:self.db.execute('ALTER TABLE nodes ADD COLUMN platform_active INTEGER NOT NULL DEFAULT 1')
            if legacy_switch:
                self.db.execute("UPDATE nodes SET platform=CASE UPPER(TRIM(platform)) WHEN 'NSW' THEN 'NS' WHEN 'NSW2' THEN 'NS2' END WHERE kind IN ('game','version','edition') AND UPPER(TRIM(platform)) IN ('NSW','NSW2')")
            if 'rom_required' not in cols:
                self.db.execute('ALTER TABLE nodes ADD COLUMN rom_required INTEGER NOT NULL DEFAULT 1')
                self.db.execute("UPDATE nodes SET rom_required=0 WHERE platform='PC'")
            for c in ('month','day'):
                if c not in cols:self.db.execute(f'ALTER TABLE nodes ADD COLUMN {c} INTEGER NOT NULL DEFAULT 1')
            if 'date_precision' not in cols:
                self.db.execute('ALTER TABLE nodes ADD COLUMN date_precision INTEGER NOT NULL DEFAULT 1')
                if {'month','day'}<=cols:
                    self.db.execute('UPDATE nodes SET date_precision=CASE WHEN day<>1 THEN 3 WHEN month<>1 THEN 2 ELSE 1 END')
            self.db.execute('CREATE TABLE IF NOT EXISTS related(base TEXT REFERENCES nodes(id) ON DELETE CASCADE, version TEXT REFERENCES nodes(id) ON DELETE CASCADE, PRIMARY KEY(base,version), CHECK(base<>version))')
            if old_rec:self.db.execute('ALTER TABLE recommendations RENAME TO recommendations_v04')
            self.db.execute('CREATE TABLE IF NOT EXISTS recommendations(base TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE, version TEXT NOT NULL REFERENCES nodes(id) ON DELETE CASCADE, PRIMARY KEY(base,version))')
            if old_rec:
                self.db.execute('INSERT OR IGNORE INTO recommendations SELECT base,version FROM recommendations_v04 WHERE base IS NOT NULL AND version IS NOT NULL')
                self.db.execute('DROP TABLE recommendations_v04')
            self.db.execute("INSERT OR IGNORE INTO related SELECT parent,id FROM nodes WHERE kind='version' AND parent IS NOT NULL")
            self.db.execute("INSERT OR IGNORE INTO recommendations SELECT CASE WHEN kind='version' THEN parent ELSE id END,id FROM nodes WHERE recommended=1 AND kind IN ('game','version')")
            self.db.execute('UPDATE nodes SET recommended=0 WHERE recommended<>0')
            self.db.execute('CREATE TABLE IF NOT EXISTS archive_only(bundle TEXT PRIMARY KEY REFERENCES bundles(id) ON DELETE CASCADE)')
            self.db.execute('CREATE TABLE IF NOT EXISTS applied_updates(bundle TEXT PRIMARY KEY REFERENCES bundles(id) ON DELETE CASCADE, title TEXT NOT NULL, version INTEGER NOT NULL)')
            self.db.execute('CREATE TABLE IF NOT EXISTS wua_contents(bundle TEXT PRIMARY KEY REFERENCES bundles(id) ON DELETE CASCADE, titles TEXT NOT NULL)')
    def children(self,parent=None):
        return self.db.execute("SELECT * FROM nodes WHERE parent IS ? AND kind<>'edition' ORDER BY CASE WHEN kind IN ('series','subseries') THEN 0 ELSE 1 END,COALESCE(year,0),month,day,name COLLATE NOCASE",(parent,)).fetchall()
    def owner(self,id):
        row=self.get(id)
        return row['parent'] if row['kind']=='edition' else id
    def platform_rows(self,id,active=True):
        row=self.get(self.owner(id))
        if row['kind'] not in GAME_KINDS:return []
        rows=[row,*self.db.execute("SELECT * FROM nodes WHERE parent=? AND kind='edition'",(row['id'],)).fetchall()]
        if active:rows=[r for r in rows if r['platform_active']]
        order=sort_platforms(r['platform'] for r in rows)
        return sorted(rows,key=lambda r:order.index(r['platform']))
    def platform_codes(self,id):
        return [r['platform'] for r in self.platform_rows(id)]
    def platform_text(self,id):
        return ' '.join(self.platform_codes(id))
    def any_rom_required(self,id):
        return any(r['rom_required'] for r in self.platform_rows(id))
    def validate_platforms(self,id,codes):
        codes=sort_platforms(codes)
        if not codes or any(c not in PLATFORMS for c in codes):raise ValueError('기종을 하나 이상 선택하세요.')
        for r in self.platform_rows(id):
            if r['platform'] in codes:continue
            if self.bundles(r['id']) or self.bundles(r['id'],deleted=1) or any(
                any(p.iterdir()) if p.is_dir() and not p.is_symlink() else os.path.lexists(p)
                for p in (self.role_path(r['id'],role) for role in ROLES)):
                raise ValueError(r['platform']+'에 등록 또는 휴지통 파일이 있습니다. 파일을 먼저 정리하세요.')
        return codes
    def set_platforms(self,id,codes):
        if self.get(id)['kind'] not in GAME_KINDS:raise ValueError('게임 작품만 기종을 지정할 수 있습니다.')
        codes=self.validate_platforms(id,codes)
        existing={r['platform']:r for r in self.platform_rows(id,False)}
        if set(codes)==set(self.platform_codes(id)):return
        self.backup()
        owner=self.get(id)
        for code in codes:
            if code in existing:continue
            slot=super().create('edition',owner['name'],id,owner['year'],code)
            with self.db:self.db.execute('UPDATE nodes SET platform_active=0,month=?,day=?,date_precision=?,rom_required=? WHERE id=?',(owner['month'],owner['day'],owner['date_precision'],int(code!='PC'),slot))
        with self.db:
            for r in self.platform_rows(id,False):
                self.db.execute('UPDATE nodes SET platform_active=? WHERE id=?',(int(r['platform'] in codes),r['id']))
    def update_work(self,id,**values):
        codes=values.pop('platforms',None)
        if codes is None:return self.update(id,**values)
        selected=canonical_platform(values.pop('platform'))
        required=dict(values.pop('extra_rom_required',{}))
        required[selected]=values.pop('rom_required',True)
        codes=self.validate_platforms(id,codes)
        if selected not in codes:raise ValueError('선택 기종이 올바르지 않습니다.')
        self.set_platforms(id,codes)
        self.update(id,**values)
        # Bind flags to codes, not to display order or the original owner row.
        with self.db:
            for slot in self.platform_rows(id):
                code=slot['platform']
                if code in required:
                    flag=int(code!='PC' and bool(required[code]))
                    if flag!=slot['rom_required']:
                        self.db.execute('UPDATE nodes SET rom_required=? WHERE id=?',(flag,slot['id']))
    def bases(self,id):
        return self.db.execute('SELECT n.* FROM related r JOIN nodes n ON n.id=r.base WHERE r.version=? ORDER BY n.name',(id,)).fetchall()
    def family(self,base):
        if self.get(base)['kind']!='game':raise ValueError('추천 및 관련 작품은 원작 기준입니다.')
        return [self.get(base),*self.db.execute('SELECT n.* FROM related r JOIN nodes n ON n.id=r.version WHERE r.base=? ORDER BY year,month,day,name',(base,)).fetchall()]
    def top_series(self,id):
        row=self.get(id)
        while row['parent']:row=self.get(row['parent'])
        return row['id']
    def reaches(self,start,target):
        # Directed relation graph, independent of physical folder ownership.
        return bool(self.db.execute("""WITH RECURSIVE reach(id) AS (
            SELECT ? UNION SELECT r.version FROM related r JOIN reach ON r.base=reach.id
            ) SELECT 1 FROM reach WHERE id=?""",(start,target)).fetchone())
    def link_candidates(self,id,as_base=None):
        row=self.get(id); base=row['kind']=='game' if as_base is None else as_base
        if row['kind'] not in GAME_KINDS or (base and row['kind']!='game'):return []
        linked={r['id'] for r in (self.family(id) if base else self.bases(id))}
        return [r for r in self.all() if r['kind'] in (GAME_KINDS if base else ('game',)) and r['id']!=id and r['id'] not in linked and self.top_series(r['id'])==self.top_series(id) and not self.reaches(r['id'] if base else id,id if base else r['id'])]
    def link(self,base,version):
        if self.get(base)['kind']!='game' or self.get(version)['kind'] not in GAME_KINDS:raise ValueError('원작과 게임 작품만 연결할 수 있습니다.')
        if self.top_series(base)!=self.top_series(version):raise ValueError('같은 최상위 시리즈의 작품만 연결할 수 있습니다.')
        if self.reaches(version,base):raise ValueError('자기 자신 또는 순환 관계는 연결할 수 없습니다.')
        with self.db:self.db.execute('INSERT OR IGNORE INTO related VALUES(?,?)',(base,version))
    def promote_version(self,id):
        # Keep the same node and every bundle/relationship; move only its owned folder.
        row=self.get(id)
        if row['kind']!='version':raise ValueError('관련 작품만 독립 원작으로 등록할 수 있습니다.')
        base=self.get(row['parent']);parent=base['parent']
        if not parent or self.get(parent)['kind'] not in ('series','subseries'):raise ValueError('독립 원작을 등록할 시리즈가 없습니다.')
        old=self.path(id);new=self.path(parent)/row['folder']
        if not old.is_dir() or new.exists():raise ValueError('작품 폴더를 안전하게 이동할 수 없습니다.')
        self.backup()
        old.rename(new)
        try:
            with self.db:self.db.execute("UPDATE nodes SET kind='game',parent=? WHERE id=?",(parent,id))
        except Exception:
            new.rename(old)
            raise
    def unlink(self,base,version):
        r=self.get(version)
        if r['parent']==base:
            others=[x['id'] for x in self.bases(version) if x['id']!=base]
            if not others:raise ValueError('마지막 원작 연결은 제거할 수 없습니다.')
            self.move(version,others[0])
        with self.db:
            self.db.execute('DELETE FROM related WHERE base=? AND version=?',(base,version))
            self.db.execute('DELETE FROM recommendations WHERE base=? AND version=?',(base,version))
    def automatic_recommendation(self,base):
        return bool(self.db.execute("SELECT 1 FROM nodes n WHERE n.id=? AND n.kind='game' AND NOT EXISTS (SELECT 1 FROM related r WHERE r.base=n.id)",(base,)).fetchone()) and self.collect(base)==2
    def recommendations(self,base):
        # Derive automatic recommendations; never persist them as manual choices.
        if self.automatic_recommendation(base):return {base}
        return {r[0] for r in self.db.execute('SELECT version FROM recommendations WHERE base=?',(base,))}
    def recommended(self,base):
        # Compatibility with older callers; use recommendations() for UI.
        return next(iter(sorted(self.recommendations(base))),None)
    def set_recommendations(self,base,versions):
        versions=set(versions)
        if not versions<={x['id'] for x in self.family(base)}:raise ValueError('같은 원작의 관련 버전만 선택할 수 있습니다.')
        with self.db:
            self.db.execute('DELETE FROM recommendations WHERE base=?',(base,))
            self.db.executemany('INSERT INTO recommendations VALUES(?,?)',[(base,v) for v in sorted(versions)])
    def recommend(self,base,version):
        manual={r[0] for r in self.db.execute('SELECT version FROM recommendations WHERE base=?',(base,))}
        self.set_recommendations(base,manual|{version})
    def is_recommended(self,id):
        return self.automatic_recommendation(id) or bool(self.db.execute('SELECT 1 FROM recommendations WHERE version=?',(id,)).fetchone())
    def delete(self,id):
        doomed={id,*[x['id'] for x in self.descendants(id)]}
        for n in self.all():
            if n['id'] != id and n['id'] in doomed and n['kind']=='version':
                others=[x['id'] for x in self.bases(n['id']) if x['id'] not in doomed]
                if others:self.move(n['id'],others[0])
        super().delete(id)
    def backup(self,target=None):
        folder=self.data/'Backups'; folder.mkdir(exist_ok=True)
        target=Path(target) if target else folder/(datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.sqlite3')
        if target.resolve()==(self.data/'Library.sqlite3').resolve(): raise ValueError('현재 데이터베이스와 동일한 경로입니다.')
        with closing(sqlite3.connect(target)) as out: self.db.backup(out)
        for p in sorted(folder.glob('*.sqlite3'))[:-10]: p.unlink()
    def restore_db(self,source):
        source=Path(source).resolve()
        if source==(self.data/'Library.sqlite3').resolve(): return
        with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as src:
            if src.execute('PRAGMA integrity_check').fetchone()[0]!='ok': raise ValueError('손상된 데이터베이스')
            tables={r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            if not {'nodes','tabs','bundles','firmware'}<=tables: raise ValueError('v0.2 또는 v0.3 데이터베이스만 가져올 수 있습니다.')
            # Reject invalid folder paths, cycles and invalid manifest paths.
            rows={r[0]:(r[1],r[2]) for r in src.execute('SELECT id,parent,folder FROM nodes')}
            for id,(parent,folder) in rows.items():
                if not re.fullmatch(r'[0-9a-f]{32}',id) or slug(folder)!=folder and not re.fullmatch(r'[^<>:"/\\|?\x00-\x1f]+',folder) or folder in ('.','..'): raise ValueError('잘못된 폴더')
                seen={id}
                while parent:
                    if parent in seen or parent not in rows: raise ValueError('잘못된 계층')
                    seen.add(parent);parent=rows[parent][0]
            for bid,role,manifest in src.execute('SELECT id,role,manifest FROM bundles'):
                if not re.fullmatch(r'[0-9a-f]{32}',bid) or role not in ROLES: raise ValueError('잘못된 파일 묶음')
                for k in json.loads(manifest):
                    if '\\' in k or ':' in k or Path(k).is_absolute() or '..' in PurePosixPath(k).parts: raise ValueError('잘못된 파일 경로')
            self.backup(); src.backup(self.db)
            self.db.execute('CREATE TABLE IF NOT EXISTS source_hashes(bundle TEXT PRIMARY KEY REFERENCES bundles(id) ON DELETE CASCADE, hashes TEXT NOT NULL)'); self.db.commit(); self.upgrade()
    def create(self,kind,name,parent=None,year=None,platform=''):
        id=super().create(kind,name,parent,year,canonical_platform(platform))
        if self.get(id)['kind'] in GAME_KINDS: self.update(id,rom_required=self.get(id)['platform']!='PC')
        if self.get(id)['kind']=='version':self.link(self.get(id)['parent'],id)
        return id
    def update(self,id,**values):
        if 'platform' in values:values['platform']=canonical_platform(values['platform'])
        old=self.get(id); precision=values.pop('date_precision',3 if 'day' in values else 2 if 'month' in values else old['date_precision']); month=values.pop('month',old['month']); day=values.pop('day',old['day']); rec=values.pop('recommended',None); required=bool(values.pop('rom_required',old['rom_required'])) and values.get('platform',old['platform'])!='PC'
        if old['kind'] in FILE_KINDS:datetime.date(values.get('year',old['year']),month,day)
        super().update(id,**values)
        with self.db:self.db.execute('UPDATE nodes SET month=?,day=?,date_precision=?,rom_required=? WHERE id=?',(month,day,precision,int(required),id))
        row=self.get(id)
        if rec and row['kind'] in GAME_KINDS:self.recommend(row['parent'] if row['kind']=='version' else id,id)
        if row['kind'] in FILE_KINDS and any(old[k]!=row[k] for k in ('year','month','day')):
            for b in self.bundles(id):
                for p in self.bundle_files(b): stamp(p,row['year'],row['month'],row['day'])
        # Rename only managed, canonical flat files; retain special layouts and arbitrary names.
        if row['kind'] in FILE_KINDS and old['name']!=row['name']:
            for b in self.bundles(id):
                self.rename_bundle(b,old['name'],row['name'])
        if row['kind'] in GAME_KINDS:
            shared={k:row[k] for k in ('name','year','month','day','date_precision')}
            for edition in self.platform_rows(id,False):
                if edition['id']!=id and any(edition[k]!=v for k,v in shared.items()):
                    self.update(edition['id'],**shared)
    def rename_bundle(self,b,old,new):
        platform=self.get(b['node'])['platform']
        names=list(json.loads(b['manifest']))
        standalone_patch=platform=='WIIU' and b['role']=='patch' and len(names)==1 and wua_patch_archive(names[0])
        if platform=='WIIU' and b['role']=='patch' and not standalone_patch:return
        if self.get(b['node'])['platform']=='3DS' and b['role']=='patch' and any(p.name.casefold() in ('code.ips','code.bps') or p.suffix.lower() not in (*BINARY_PATCH_SUFFIXES,'.zip','.rar','.7z') for p in self.bundle_files(b)):return
        root=self.bundle_root(b); files=self.bundle_files(b); manifest=json.loads(b['manifest'])
        if len(regular_files(root))!=len(files) or not files or b['role']=='aux' or any(p.parent!=root for p in files) or self.status(b)!=2:return
        standalone_wua=platform=='WIIU' and b['role'] in ('original','korean','update','dlc') and len(files)==1 and files[0].suffix.lower()=='.wua'
        if (PLATFORMS.get(self.get(b['node'])['platform'],{}).get('keep') and not (standalone_wua or standalone_patch)) or any(p.suffix.lower() in ('.gdi','.mds','.mdf','.toc','.sbi') for p in files):return
        if len(files)>1 and any(p.suffix.lower() in ('.zip','.7z','.rar') for p in files):return
        updated,dlc=self.applied_flags(b)
        oldbase=canonical_name(old,b['role'],b['region'],updated,dlc)
        candidates=[oldbase]
        if updated and not dlc and b['role']=='original':candidates.append(slug(old+' '+b['region']+'판' if b['region'] and b['region']!='한국' else old)[:62].rstrip()+' 업데이트 적용')
        if b['role']=='original':candidates.extend([slug(old+' '+b['region']+'판'),slug(old)])
        if b['role']=='korean':candidates.insert(0,slug(old+' 한글판'))
        newbase=canonical_name(new,b['role'],b['region'],updated,dlc)
        if standalone_wua or standalone_patch:
            target=newbase+files[0].suffix.lower()
            if files[0].name==target:return
            if digest(files[0])!=manifest[files[0].name]:raise ValueError('등록 후 파일 내용이 변경되었습니다.')
            mapping={files[0].name:target}
        else:
            for candidate in dict.fromkeys(candidates):
                if all(p.name.startswith(candidate) and re.fullmatch(r'(?: \(\d+\))?\.[^/\\]+',p.name[len(candidate):]) for p in files):
                    oldbase=candidate;break
            else:return False
            mapping={p.name:newbase+p.name[len(oldbase):] for p in files if p.name.startswith(oldbase)}
            if not mapping or len(mapping)!=len(files) or oldbase==newbase:return
        if len({n.casefold() for n in mapping.values()})!=len(mapping) or any((root/n).exists() and n not in mapping for n in mapping.values()):raise ValueError('이름 변경 대상 파일 충돌')
        # Stage a replacement directory and preserve the previous directory until DB commit.
        stage=root.with_name(root.name+'.renaming'); prev=root.with_name(root.name+'.previous')
        if stage.exists() or prev.exists():raise ValueError('이전 이름 변경 작업 폴더가 남아 있습니다.')
        stage.mkdir(); swapped=False
        try:
            updated={}
            for p in files:
                q=stage/mapping[p.name]
                if p.suffix.lower() in ('.cue','.m3u','.m3u8'):shutil.copy2(p,q)
                else:
                    try:os.link(p,q)
                    except OSError:shutil.copy2(p,q)
                updated[q.name]=manifest[p.name]
                if p.suffix.lower() in ('.cue','.m3u','.m3u8'):
                    names={k.casefold():v for k,v in mapping.items()};pat='|'.join(re.escape(n) for n in sorted(names,key=len,reverse=True));q.write_text(re.sub(pat,lambda m:names[m.group(0).casefold()],read_descriptor(p),flags=re.I),encoding='utf-8')
                    if digest(p)!=manifest[p.name]:raise ValueError('등록 후 참조 파일이 변경되었습니다.')
                    shutil.copystat(p,q);updated[q.name]=digest(q)
            for p in regular_files(stage):
                for ref in references(p):
                    target=relative_ref(p,ref,stage)
                    if not target or not target.is_file():raise ValueError('이름 변경 후 참조 파일 누락: '+ref)
            root.rename(prev)
            try:stage.rename(root);swapped=True
            except Exception:prev.rename(root);raise
            with self.db:self.db.execute('UPDATE bundles SET manifest=? WHERE id=?',(json.dumps(updated,ensure_ascii=False),b['id']))
        except Exception:
            if swapped:shutil.rmtree(root);prev.rename(root)
            if stage.exists():shutil.rmtree(stage)
            raise
        shutil.rmtree(prev,ignore_errors=True)
        return True
    def wua_titles(self,b):
        row=self.db.execute('SELECT titles FROM wua_contents WHERE bundle=?',(b['id'],)).fetchone()
        return tuple(json.loads(row[0])) if row else ()
    def applied_flags(self,b):
        titles=self.wua_titles(b)
        return (bool(self.db.execute('SELECT 1 FROM applied_updates WHERE bundle=?',(b['id'],)).fetchone()) or any(x.lower().startswith('0005000e') for x in titles),
                any(x.lower().startswith('0005000c') for x in titles))
    def is_updated(self,b):
        return self.applied_flags(b)[0]
    def wua_sources(self,id):
        if self.get(id)['platform']!='WIIU':return []
        rows=[b for b in self.bundles(id,'original') if self.status(b)==2 and len(json.loads(b['manifest']))==1 and self.bundle_files(b)[0].suffix.lower()=='.wua']
        return sorted(rows,key=lambda b:sum(self.applied_flags(b)),reverse=True)
    def wua_addons(self,id,role):
        if role not in ('update','dlc') or self.get(id)['platform']!='WIIU':return []
        return [b for b in self.bundles(id,role) if self.status(b)==2 and self.wua_titles(b)]
    def legacy_wua_addon(self,b):
        if b['role'] not in ('update','dlc') or b['deleted'] or self.get(b['node'])['platform']!='WIIU':return False
        names=list(json.loads(b['manifest']))
        return bool(names and not (len(names)==1 and Path(names[0]).suffix.lower()=='.wua'))
    def convert_wua_addon(self,id,bid):
        b=next((x for x in self.bundles(id) if x['id']==bid and self.legacy_wua_addon(x)),None)
        if not b:raise ValueError('변환할 기존 Wii U 업데이트/DLC 폴더가 없습니다.')
        self.verify_wua_bundle(b)
        self.backup()
        new=self.import_bundle(id,b['role'],[self.bundle_root(b)],memo=b['memo'])
        # Only after a verified WUA is registered, move the old copy to the
        # recoverable trash, never delete it. User confirms this in the UI.
        self.trash(b)
        return new
    def _register_generated_wua(self,id,role,out,result,region='',memo=''):
        # Called only with private, freshly produced and fully read-back verified
        # WUA outputs. Never move a user-selected source file.
        import errno
        out=Path(out);row=self.get(id);progress=getattr(self,'progress',None)
        if row['platform']!='WIIU' or not row['platform_active'] or role not in ('original','korean','update','dlc'):raise ValueError('WUA 결과 등록 대상 오류')
        if role=='original' and region not in ('일본','북미','유럽','세계','한국'):raise ValueError('지역을 선택하세요.')
        titles=result['titles'];sha=result['archive_sha256']
        if role in ('update','dlc'):wua_validate_addon_titles(titles,role)
        if not out.is_file() or wua_reparse(out) or not re.fullmatch('[0-9a-f]{64}',sha):raise ValueError('검증된 WUA 결과가 없습니다.')
        for b in self.bundles(id,role):
            if sha in json.loads(b['manifest']).values() and self.status(b)==2:raise ValueError('이미 등록된 동일 파일 묶음입니다.')
        base=canonical_name(row['name'],role,region,any(x.lower().startswith('0005000e') for x in titles),any(x.lower().startswith('0005000c') for x in titles))
        bid=uuid.uuid4().hex;root=self.role_path(id,role)/bid;root.mkdir(parents=True,exist_ok=False)
        dst=root/(base+'.wua');moved=False
        try:
            report_progress(progress,'검증된 WUA 라이브러리 등록')
            try:out.rename(dst);moved=True
            except OSError as exc:
                if exc.errno!=errno.EXDEV and getattr(exc,'winerror',None)!=17:raise
                root.rmdir()
                return self.import_bundle(id,role,[out],region,memo,wua_titles=titles)
            stamp(dst,row['year'],row['month'],row['day'])
            with self.db:
                self.db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?,0)',(bid,id,role,region,memo,json.dumps({dst.name:sha},ensure_ascii=False)))
                self.db.execute('INSERT INTO source_hashes VALUES(?,?)',(bid,json.dumps([sha])))
                self.db.execute('INSERT OR IGNORE INTO tabs VALUES(?,?)',(id,role))
                self.db.execute('INSERT INTO wua_contents VALUES(?,?)',(bid,json.dumps(titles)))
            return bid
        except Exception:
            if moved:dst.rename(out)
            if root.exists():root.rmdir()
            raise
    def verify_wua_bundle(self,b):
        root=self.bundle_root(b);manifest=json.loads(b['manifest']);files=self.bundle_files(b)
        if len(files)!=len(manifest) or {p.relative_to(root).as_posix() for p in regular_files(root)}!=set(manifest):raise ValueError('등록된 Wii U 파일 묶음이 변경되었거나 누락되었습니다.')
        for p in files:
            if digest(p,progress=getattr(self,'progress',None),stage='등록된 Wii U 파일 SHA-256 확인')!=manifest[p.relative_to(root).as_posix()]:raise ValueError('등록된 Wii U 파일 SHA-256 불일치: '+p.name)
        return files
    def apply_wua_addons(self,id,base_id,update_id=None,dlc_id=None):
        if not update_id and not dlc_id:raise ValueError('적용할 업데이트 또는 DLC를 선택하세요.')
        base=next((b for b in self.wua_sources(id) if b['id']==base_id),None)
        if not base:raise ValueError('원본 WUA가 누락되었습니다.')
        src=self.bundle_files(base)[0];sources=[('original',src)]
        archive_hashes={src:next(iter(json.loads(base['manifest']).values()))}
        for role,bid in (('update',update_id),('dlc',dlc_id)):
            if not bid:continue
            b=next((b for b in self.wua_addons(id,role) if b['id']==bid),None)
            if not b:raise ValueError(ROLES[role]+' 파일이 누락되었습니다.')
            files=self.bundle_files(b)
            if len(files)==1 and len(json.loads(b['manifest']))==1 and files[0].suffix.lower()=='.wua':
                archive_hashes[files[0]]=next(iter(json.loads(b['manifest']).values()))
                sources.append((role,files[0]))
            else:
                self.verify_wua_bundle(b);sources.append((role,self.bundle_root(b)))
        with tempfile.TemporaryDirectory(prefix='GameArchiveWUAAddons-',dir=self.root) as t:
            out=Path(t)/'combined.wua'
            result=wua_merge(sources,Path(t),out,getattr(self,'progress',None),archive_hashes)
            memo=' · '.join(('업데이트 v' if x.lower().startswith('0005000e') else 'DLC v')+x.split('_v')[1] for x in result['titles'] if x.lower().startswith(('0005000e','0005000c')))
            return self._register_generated_wua(id,'original',out,result,base['region'],memo)

    def prepare_wua(self,id,bid,work):
        b=next((b for b in self.wua_sources(id) if b['id']==bid),None)
        if not b:raise ValueError('WUA 원본이 누락되었거나 올바르지 않습니다.')
        src=self.bundle_files(b)[0];progress=getattr(self,'progress',None)
        expected=next(iter(json.loads(b['manifest']).values()))
        edit=Path(work)/'WUA_Unpacked'
        result=wua_read_content(src,edit,progress,expected_sha256=expected)
        return {'edit':edit,'original':result,'source':bid,'hash':expected}
    def finish_wua(self,id,session,work):
        b=next((b for b in self.wua_sources(id) if b['id']==session['source']),None)
        if not b:raise ValueError('작업 대상 원본이 누락되었습니다.')
        src=self.bundle_files(b)[0];progress=getattr(self,'progress',None)
        if digest(src,progress=progress,stage='등록 원본 SHA-256 확인')!=session['hash']:raise ValueError('작업 중 원본 WUA가 변경되었습니다.')
        out=Path(work)/(canonical_name(self.get(id)['name'],'korean')+'.wua')
        out.unlink(missing_ok=True)
        result=wua_pack(session['edit'],out,progress,session['original'])
        try:return self._register_generated_wua(id,'korean',out,result)
        finally:out.unlink(missing_ok=True)
    def patch_sources(self,id,prefer_updated=True):
        rows=[b for b in self.bundles(id,'original') if self.status(b)==2 and len(json.loads(b['manifest']))==1]
        if self.get(id)['platform']=='WIIU':return self.wua_sources(id)
        if self.get(id)['platform']=='3DS':
            rows=[b for b in rows if self.bundle_files(b)[0].suffix.lower() in CTR_SOURCE_SUFFIXES]
            updated=[b for b in rows if self.is_updated(b)]
            if prefer_updated and updated:return updated
            if not prefer_updated:return [b for b in rows if not self.is_updated(b)]
        return rows
    def apply_ctr_update(self,id,base_id,update_id,keys=None,base_keys=None):
        base=next((b for b in self.patch_sources(id,False) if b['id']==base_id),None)
        update=next((b for b in self.bundles(id,'update') if b['id']==update_id and self.status(b)==2),None)
        if not base or not update or len(self.bundle_files(update))!=1:raise ValueError('원본 또는 업데이트 파일이 누락되었습니다.')
        src=self.bundle_files(base)[0];upd=self.bundle_files(update)[0]
        if keys is None: title,version=ctr_update_info(upd)
        else: title,version,_=ctr_update_metadata(upd)
        with tempfile.TemporaryDirectory(prefix='GameArchiveUpdateROM-',dir=self.root) as t:
            if keys is not None:
                report_progress(getattr(self,'progress',None),'업데이트 CIA 복호화 및 검증 중')
                decoded=Path(t)/'decrypted.cia'
                ctr_prepare_update(upd,decoded,keys,getattr(self,'progress',None));upd=decoded
            kind='3ds' if src.suffix.lower() in ('.3ds','.cci') else src.suffix.lower()[1:]
            out=Path(t)/('result.'+kind)
            report_progress(getattr(self,'progress',None),'3DS 업데이트 병합 및 검증 중')
            if base_keys is None:ctr_rebuild(src,[],Path(t),out,output_kind=kind,update=upd)
            else:
                with ctr_prepared_base(src,base_keys,Path(t),getattr(self,'progress',None),kind=='cia') as prepared:
                    ctr_rebuild(prepared,[],Path(t),out,output_kind=kind,update=upd)
            return self.import_bundle(id,'original',[out],base['region'],f'업데이트 v{version}',applied_update=(f'{title:016x}',version))
    def decrypt_dlc(self,id,bid,keys):
        b=next((x for x in self.bundles(id,'dlc') if x['id']==bid and self.status(x)==2),None)
        if not b:raise ValueError('DLC 파일이 누락되었습니다.')
        src=self.bundle_files(b)[0]
        with tempfile.TemporaryDirectory(prefix='GameArchiveDLC-',dir=self.root) as t:
            out=Path(t)/'dlc.cia'
            title,version=ctr_prepare_cia(src,out,keys,getattr(self,'progress',None),dlc=True)
            return self.import_bundle(id,'dlc',[out],memo=f'복호화 작업용 · {title:016x} · v{version} (서명 미검증)')
    def migrate_rom_names(self):
        # Retry only old canonical names, including trash; never rename arbitrary fixed layouts.
        changed=0;issues=[];backed=False
        for role in ('original','korean','patch','update','dlc'):
            for b in [*self.bundles(role=role),*self.bundles(role=role,deleted=1)]:
                row=self.get(b['node']);old=slug(row['name']+' 한글판') if role=='korean' else slug(row['name'])
                updated,dlc=self.applied_flags(b)
                if updated and row['platform']!='WIIU':continue
                new=canonical_name(row['name'],role,b['region'],updated,dlc)
                files=self.bundle_files(b)
                flat=row['platform']=='WIIU' and len(json.loads(b['manifest']))==1 and len(files)==1 and files[0].parent==self.bundle_root(b)
                wua=flat and role in ('original','korean','update','dlc') and files[0].suffix.lower()=='.wua' and files[0].name!=new+'.wua'
                patch=flat and role=='patch' and wua_patch_archive(files[0].name) and files[0].name!=new+files[0].suffix.lower()
                if role in ('patch','update','dlc') and not (wua or patch):continue
                if not (wua or patch) and (old==new or not any(p.name.startswith(old) and re.fullmatch(r'(?: \(\d+\))?\.[^/\\]+',p.name[len(old):]) for p in files)):continue
                try:
                    if not backed:self.backup();backed=True
                    if self.rename_bundle(b,row['name'],row['name']):changed+=1
                    else:issues.append(row['name']+' / '+ROLES[role]+': 안전하게 변경할 수 없는 파일 묶음')
                except Exception as e:issues.append(row['name']+' / '+ROLES[role]+': '+str(e))
        return changed,issues
    def move(self,id,parent):
        r=self.get(id); pk=self.get(parent)['kind'] if parent else None
        allowed={None:['series','subseries'],'series':['series','subseries','game'],'subseries':['series','subseries','game'],'game':['version'],'version':[]}
        if r['kind'] not in allowed[pk] or parent==id or parent in {x['id'] for x in self.descendants(id)}: raise ValueError('이 위치로 이동할 수 없습니다.')
        old=self.path(id); new=(self.path(parent) if parent else self.library)/r['folder']; new.parent.mkdir(parents=True,exist_ok=True)
        if old==new:return
        if new.exists(): raise FileExistsError('대상 폴더가 이미 존재합니다.')
        if old.exists(): old.rename(new)
        try:
            kind=('subseries' if parent else 'series') if r['kind'] in ('series','subseries') else r['kind']
            with self.db:
                self.db.execute('UPDATE nodes SET parent=?,kind=?,recommended=0 WHERE id=?',(parent,kind,id))
                if kind=='version':self.db.execute('INSERT OR IGNORE INTO related VALUES(?,?)',(parent,id))
        except Exception:
            if new.exists():new.rename(old)
            raise
    def add_tab(self,id,role):
        code=self.get(id)['platform']
        if (role in ('update','dlc') and code not in ('3DS','WIIU')) or (role=='korean_update' and code!='3DS'):raise ValueError('해당 기종에서 지원하지 않는 탭입니다.')
        if role not in ROLES: raise ValueError('잘못된 탭')
        with self.db:self.db.execute('INSERT OR IGNORE INTO tabs VALUES(?,?)',(id,role))
    def roles(self,id):
        row=self.get(id); roles={x[0] for x in self.db.execute('SELECT role FROM tabs WHERE node=?',(id,))}; roles.add('original')
        # Tabs and registered files, not manually checked localization flags, define the view.
        roles.update(b['role'] for b in self.bundles(id))
        return [r for r in ROLES if r in roles and (r!='original' or row['rom_required'] or self.bundles(id,r))]
    def remove_tab(self,id,role):
        if role not in ('korean','patch','aux','update','korean_update','dlc'):raise ValueError('기본 탭은 제거할 수 없습니다.')
        if self.bundles(id,role):raise ValueError('탭 안의 파일을 먼저 휴지통으로 이동하세요.')
        with self.db:self.db.execute('DELETE FROM tabs WHERE node=? AND role=?',(id,role))
    def localization(self,id):
        originals=[b for b in self.bundles(id,'original') if self.status(b)==2]
        return bool(any(b['region']=='한국' for b in originals)),bool(any(self.status(b)==2 for b in self.bundles(id,'korean')))
    def auxiliary_memos(self,id):
        return list(dict.fromkeys(b['memo'].strip() for b in self.bundles(id,'aux') if b['memo'].strip() and self.bundle_files(b)))
    def bundles(self,id=None,role=None,deleted=0):
        return self.db.execute('SELECT * FROM bundles WHERE deleted=? AND (? IS NULL OR node=?) AND (? IS NULL OR role=?) ORDER BY rowid',(deleted,id,id,role,role)).fetchall()
    def bundle_root(self,b):
        return self.root/'Trash'/b['id'] if b['deleted'] else self.role_path(b['node'],b['role'])/b['id']
    @contextmanager
    def read_snapshot(self):
        previous=getattr(self,'_read_snapshot',None)
        if previous is not None:
            yield;return
        self._read_snapshot={}
        try:yield
        finally:self._read_snapshot=None
    def bundle_files(self,b):
        cache=getattr(self,'_read_snapshot',None);key=('files',b['id'],b['deleted'])
        if cache is not None and key in cache:return list(cache[key])
        root=self.bundle_root(b)
        files=[root/k for k in json.loads(b['manifest']) if inside(root/k,root) and (root/k).is_file()]
        if cache is not None:cache[key]=tuple(files)
        return files
    def prune_missing(self):
        # Only remove completely absent bundles; preserve partial sets for repair.
        missing=[b['id'] for b in self.bundles() if not self.bundle_files(b)]
        stale=[(r['platform'],r['name']) for r in self.db.execute('SELECT * FROM firmware') if not (self.bios_root(r['platform'])/r['name']).is_file()]
        if missing or stale:
            self.backup()
            with self.db:
                self.db.executemany('DELETE FROM bundles WHERE id=?',[(i,) for i in missing])
                self.db.executemany('DELETE FROM firmware WHERE platform=? AND name=?',stale)
        return len(missing)+len(stale)
    def status(self,b,hashcheck=False):
        cache=getattr(self,'_read_snapshot',None) if not hashcheck else None;key=('status',b['id'],b['deleted'])
        if cache is not None and key in cache:return cache[key]
        value=self._status_uncached(b,hashcheck)
        if cache is not None:cache[key]=value
        return value
    def _status_uncached(self,b,hashcheck=False):
        root=self.bundle_root(b); manifest=json.loads(b['manifest']); files=self.bundle_files(b) if not hashcheck else [root/k for k in manifest if inside(root/k,root) and (root/k).is_file()]
        if not files:return 0
        if len(files)!=len(manifest):return 1
        for p in files:
            try:
                if p.stat().st_size==0 or any(not (q:=relative_ref(p,ref,root)) or not q.is_file() for ref in references(p)):return 1
                if hashcheck and digest(p,progress=getattr(self,'progress',None),stage='파일 무결성 검사 · '+p.name)!=manifest[p.relative_to(root).as_posix()]:return 1
            except Exception:return 1
        return 2
    def is_archive_only(self,b):
        return bool(self.db.execute('SELECT 1 FROM archive_only WHERE bundle=?',(b['id'],)).fetchone())
    def set_archive_only(self,b,enabled):
        if b['role']!='patch' or b['deleted']:raise ValueError('한글패치 보관함에서만 변경할 수 있습니다.')
        with self.db:
            if enabled:self.db.execute('INSERT OR IGNORE INTO archive_only VALUES(?)',(b['id'],))
            else:self.db.execute('DELETE FROM archive_only WHERE bundle=?',(b['id'],))
    def patch_analysis(self,b):
        # Read-only identification. Never execute a patcher or extract an archive.
        paths=self.bundle_files(b);names=[];types=set()
        for path in paths:
            rel=path.relative_to(self.bundle_root(b)).as_posix();names.append(rel)
            suffix=path.suffix.lower()
            if suffix in BINARY_PATCH_SUFFIXES:
                with path.open('rb') as f:head=f.read(5)
                types.add('IPS · 바이너리 패치 후보' if suffix=='.ips' and head==b'PATCH' else 'BPS · 바이너리 패치 후보' if suffix=='.bps' and head[:4]==b'BPS1' else 'Xdelta · 바이너리 패치 후보' if suffix not in ('.ips','.bps') and head[:3]==b'\xd6\xc3\xc4' else '패치 헤더 불일치 · 수동 확인')
            elif suffix=='.zip':
                try:
                    with zipfile.ZipFile(path) as z:
                        if len(z.infolist())>10000:types.add('ZIP · 파일 수가 많아 수동 확인')
                        else:names.extend(x.filename for x in z.infolist() if not x.is_dir())
                except (OSError,zipfile.BadZipFile):types.add('손상되었거나 읽을 수 없는 ZIP')
            elif suffix in ('.7z','.rar'):types.add('압축 파일 · 수동 확인')
            elif suffix in ('.exe','.bat','.cmd','.ps1','.py','.sh'):types.add('전용 패처 · 수동 실행')
        for name in names:
            parts=name.replace('\\','/').casefold().split('/')
            if 'rules.txt' in parts or 'graphicpacks' in parts or 'graphicpack' in parts:types.add('Graphic Pack 후보 · 별도 보관/수동 적용')
            if any(x in parts for x in ('romfs','exefs','extractedromfs','extractedexefs')):types.add('3DS 내부 파일 교체 후보 · 수동 적용')
            if any(x in parts for x in ('code','content','meta','aoc')):types.add('Wii U 내부 파일 교체 후보 · 수동 적용')
            if parts[-1].endswith(BINARY_PATCH_SUFFIXES) and name not in [p.relative_to(self.bundle_root(b)).as_posix() for p in paths]:types.add('압축 내부 바이너리 패치 후보 · 수동 확인')
        return sorted(types) or ['알 수 없는 패치 형식 · 수동 확인'],names[:100]
    def binary_patches(self,id):
        code=self.get(id)['platform'];result=[]
        for b in self.active_patches(id):
            for p in self.bundle_files(b):
                if p.suffix.lower() not in BINARY_PATCH_SUFFIXES:continue
                if code=='3DS' and (p.name.casefold() in ('code.ips','code.bps') or any(x.casefold() in ('romfs','exefs','extractedromfs','extractedexefs') for x in p.relative_to(self.bundle_root(b)).parts[:-1])):continue
                result.append(p)
        return result
    def active_patches(self,id):
        return [b for b in self.bundles(id,'patch') if not self.is_archive_only(b) and self.status(b)==2]
    def state(self,id):
        row=self.get(id); states={r:[self.status(b) for b in self.bundles(id,r)] for r in ROLES}
        result={r:2 in v for r,v in states.items()}; result['playable']=result['original'] or result['korean']
        official,fan=self.localization(id)
        result['official']=official;result['fan']=fan;result['korean']=official or fan
        patches=self.bundles(id,'patch')
        result['archive_only']=bool(patches) and all(self.is_archive_only(b) for b in patches)
        result['patch_ready']=result['original'] and bool(self.active_patches(id))
        return result
    def collect(self,id):
        states=[self.collect_slot(r['id']) for r in self.platform_rows(id)] if self.get(id)['kind'] in GAME_KINDS else [self.collect_slot(id)]
        return 2 if states and all(s==2 for s in states) else 1 if any(s>0 for s in states) else 0
    def collect_slot(self,id):
        r=self.get(id); s=self.state(id); existing=bool(any(self.bundle_files(b) for b in self.bundles(id)))
        roles=self.roles(id)
        optional_complete=all((s['fan'] if role=='korean' else s[role]) for role in roles if role in ('korean','patch','aux','update','korean_update','dlc'))
        localized_complete='patch' not in roles or s['fan'] or s['archive_only']
        if r['platform']=='WIIU' and any(x in roles for x in ('update','dlc')):
            optional_complete=optional_complete and any(self.status(b)==2 and ('update' not in roles or self.applied_flags(b)[0]) and ('dlc' not in roles or self.applied_flags(b)[1]) for b in self.bundles(id,'original'))
        elif 'update' in roles:optional_complete=optional_complete and any(self.is_updated(b) and self.status(b)==2 for b in self.bundles(id,'original'))
        return 2 if (not r['rom_required'] or s['playable']) and optional_complete and localized_complete else 1 if existing else 0
    def import_bundle(self,id,role,paths,region='',memo='',applied_update=None,wua_titles=None):
        progress=getattr(self,'progress',None)
        report_progress(progress,'파일 확인 중')
        row=self.get(id);code=row['platform'];pinfo=PLATFORMS.get(code,{})
        if not row['platform_active']:raise ValueError('선택 해제된 기종입니다.')
        if code=='WIIU' and role in ('original','korean','update','dlc') and any(Path(p).is_dir() for p in paths):
            if len(paths)!=1 or not Path(paths[0]).is_dir():raise ValueError('복호화된 Wii U 게임 폴더를 한 개씩 등록하세요.')
            if role=='original' and region not in ('일본','북미','유럽','세계','한국'):raise ValueError('지역을 선택하세요.')
            source=Path(paths[0])
            report_progress(progress,'Wii U 폴더 구조 및 타이틀 정보 검사')
            addon=role in ('update','dlc')
            prepared=wua_game_folder_plan(source,role if addon else None)
            with tempfile.TemporaryDirectory(prefix='GameArchiveWUAImport-',dir=self.root) as work:
                out=Path(work)/'converted.wua'
                result=wua_pack(source,out,progress,require_base=not addon,prepared_plan=prepared)
                return self._register_generated_wua(id,role,out,result,region,memo)
        plan,warnings=import_plan(paths)
        if code=='3DS' and role=='patch' and len(paths)==1:
            source=Path(paths[0])
            if source.is_dir() and source.name.casefold() in ('romfs','extractedromfs','exefs','extractedexefs'):
                plan={Path(source.name)/k:v for k,v in plan.items()}
        if code=='WIIU' and role=='patch' and len(paths)==1:
            source=Path(paths[0])
            if source.is_dir() and source.name.casefold() in ('code','content','meta','aoc'):
                plan={Path(source.name)/k:v for k,v in plan.items()}
        if code=='PC':raise ValueError('PC는 정보만 등록합니다.')
        preverified={}
        if code=='WIIU' and role in ('update','dlc'):
            if len(plan)==1 and next(iter(plan.values())).suffix.lower()=='.wua':
                checked={}
                with next(iter(plan.values())).open('rb') as stream:
                    wua_titles=wua_index(stream,progress,require_base=False,verified=checked)[4]
                preverified[next(iter(plan))]=checked['archive_sha256']
                wua_validate_addon_titles(wua_titles,role)
            else:raise ValueError('업데이트/DLC WUA 한 개 또는 복호화된 타이틀 폴더를 등록하세요.')
        elif role=='dlc':
            if code!='3DS' or len(plan)!=1 or next(iter(plan.values())).suffix.lower()!='.cia':raise ValueError('3DS DLC CIA 한 개를 등록하세요.')
            ctr_cia_metadata(next(iter(plan.values())),dlc=True)
        elif role in ('update','korean_update'):
            if code!='3DS' or len(plan)!=1 or next(iter(plan.values())).suffix.lower()!='.cia':raise ValueError('3DS 업데이트 CIA 한 개를 등록하세요.')
            ctr_update_metadata(next(iter(plan.values())))
        if code=='WIIU' and role in ('original','korean') and len(plan)==1 and next(iter(plan.values())).suffix.lower()=='.wua' and wua_titles is None:
            # Legacy imports allowed uninspected WUA. Preserve registration behavior;
            # only mark applied components when a structurally valid index is readable.
            try:
                with next(iter(plan.values())).open('rb') as stream:wua_titles=wua_index(stream,require_base=True,verify_hash=False)[4]
            except (ValueError,OSError):wua_titles=None
        if applied_update is not None and (code!='3DS' or role!='original' or len(plan)!=1):raise ValueError('잘못된 업데이트 적용판')
        # Incomplete descriptor sets are not silently treated as complete.
        if warnings: raise ValueError('연결 파일 누락: '+'; '.join(warnings[:5]))
        gc_extract=False
        if code=='GC' and role in ('original','korean'):
            # Accept the payload as-is under the user's selected GC release;
            # do not infer GameCube origin from the header or convert byte order.
            gc_extract=any([gc_n64_extract(src) for src in plan.values()])
        if role in ('original','korean') and pinfo.get('ext') and not gc_extract and not any(p.suffix.lower().lstrip('.') in pinfo['ext']+['zip','7z','rar'] for p in plan):raise ValueError('해당 기종의 알려진 게임 파일 형식이 아닙니다.')
        if role=='original' and region not in ('일본','북미','유럽','세계','한국'):raise ValueError('지역을 선택하세요.')
        rvz={k:rvz_header(src,code) for k,src in plan.items() if code in ('WII','GC') and role in ('original','korean') and src.suffix.lower()=='.rvz'}
        existing=self.bundles(id,role);source_hashes=dict(preverified)
        if existing or rvz:
            for i,(k,src) in enumerate(plan.items(),1):
                if k not in source_hashes:source_hashes[k]=digest(src,progress=progress,stage=f'원본 SHA-256 검사 ({i}/{len(plan)}) · {src.name}')
        hashes=sorted(source_hashes.values())
        for b in existing:
            stored=self.db.execute('SELECT hashes FROM source_hashes WHERE bundle=?',(b['id'],)).fetchone()
            if (hashes==sorted(json.loads(b['manifest']).values()) or (stored and hashes==json.loads(stored[0]))) and self.status(b)==2:raise ValueError('이미 등록된 동일 파일 묶음입니다.')
        bid=uuid.uuid4().hex; root=self.role_path(id,role)/bid; root.mkdir(parents=True,exist_ok=False)
        base=canonical_name(row['name'],role,region,applied_update is not None or any(x.lower().startswith('0005000e') for x in wua_titles or ()),any(x.lower().startswith('0005000c') for x in wua_titles or ()))
        # Single files rename except fixed-name systems. Complex sets preserve exact names/paths to avoid broken references.
        mapping={k:Path(base+src.suffix.lower()) if len(plan)==1 and role!='aux' and not (code=='WIIU' and role=='patch' and not wua_patch_archive(k)) and not (code=='3DS' and role=='patch' and (src.name.casefold() in ('code.ips','code.bps') or len(k.parts)>1 or src.suffix.lower() not in (*BINARY_PATCH_SUFFIXES,'.zip','.7z','.rar'))) and (role=='patch' or not pinfo.get('keep') or (code=='WIIU' and role in ('original','korean','update','dlc') and src.suffix.lower()=='.wua' and len(k.parts)==1)) and src.suffix.lower() not in ('.cue','.gdi','.m3u','.m3u8','.ccd') else k for k,src in plan.items()}
        # Flat CUE/M3U/CCD groups can be renamed safely when all internal references are rewritten.
        simple=not pinfo.get('keep') and role in ('original','korean') and len(plan)>1 and all(len(k.parts)==1 for k in plan) and not any(k.suffix.lower() in ('.gdi','.mds','.mdf','.toc','.sbi','.zip','.7z','.rar') for k in plan)
        if simple:
            stems=list(dict.fromkeys(k.stem for k in sorted(plan,key=lambda x:x.name.casefold()) if k.suffix.lower() not in ('.m3u','.m3u8')))
            # Avoid renaming arbitrary folder-based multi-file formats; only known descriptor sets or repeated disk images.
            if any(k.suffix.lower() in ('.cue','.ccd','.m3u','.m3u8') for k in plan) or all(k.suffix.lower() in ('.chd','.iso','.cso','.rvz','.nds','.gba') for k in plan):
                mapping={k:Path(base+(f' ({stems.index(k.stem)+1})' if k.stem in stems and len(stems)>1 else '')+k.suffix.lower()) for k in plan}
                if len({str(x).casefold() for x in mapping.values()})!=len(mapping):mapping={k:k for k in plan}
        try:
            for k in rvz:mapping[k]=mapping[k].with_suffix('.iso')
            if len({str(x).casefold() for x in mapping.values()})!=len(mapping):raise ValueError('ISO 변환 후 파일 이름이 겹칩니다. 파일을 나누어 등록하세요.')
            if rvz:
                needed=sum(rvz[k][0] if k in rvz else p.stat().st_size for k,p in plan.items())
                if shutil.disk_usage(root).free<needed:raise ValueError(f'ISO 변환에 필요한 저장 공간이 부족합니다. 필요: {needed/1024**3:.2f} GiB')
            with (dolphin_tool(self.data,progress) if rvz else no_dolphin()) as tool:
                for i,(k,src) in enumerate(plan.items(),1):
                    dst=root/mapping[k];dst.parent.mkdir(parents=True,exist_ok=True)
                    if k in rvz:rvz_to_iso(tool,src,dst,rvz[k],progress,f'RVZ → ISO 변환 ({i}/{len(plan)}) · {src.name}')
                    else:
                        stage=f'파일 복사 ({i}/{len(plan)}) · {src.name}'
                        if k in source_hashes:
                            report_progress(progress,stage);shutil.copy2(src,dst)
                        else:source_hashes[k]=copy_with_sha256(src,dst,progress,stage)
                    if k.suffix.lower() in ('.cue','.m3u','.m3u8') and any(x!=y for x,y in mapping.items()):
                        text=read_descriptor(src)
                        names={old.name.casefold():new.name for old,new in mapping.items() if old!=new}
                        if names:
                            pattern='|'.join(re.escape(n) for n in sorted(names,key=len,reverse=True))
                            text=re.sub(pattern,lambda m:names[m.group(0).casefold()],text,flags=re.I)
                        if k.suffix.lower()=='.cue':
                            # Ensure FILE operands containing spaces are quoted.
                            text=re.sub(r'^(\s*FILE\s+)(?!")(.*?)(\s+(?:BINARY|MOTOROLA|WAVE|MP3|AIFF)\s*)$',lambda m:m[1]+'"'+m[2].strip()+'"'+m[3],text,flags=re.I|re.M)
                        dst.write_text(text,encoding='utf-8')
                    stamp(dst,row['year'],row['month'],row['day'])
            for p in regular_files(root):
                for ref in references(p):
                    q=relative_ref(p,ref,root)
                    if not q or not q.is_file():raise ValueError(f'{p.name}: 파일 참조를 보존하지 못했습니다.')
            output_files=regular_files(root)
            manifest={p.relative_to(root).as_posix():digest(p,progress=progress,stage=f'결과 SHA-256 검사 ({i}/{len(output_files)}) · {p.name}') for i,p in enumerate(output_files,1)}
            for k,dst in mapping.items():
                if k not in rvz and not (k.suffix.lower() in ('.cue','.m3u','.m3u8') and any(x!=y for x,y in mapping.items())) and manifest.get(dst.as_posix())!=source_hashes[k]:raise ValueError('복사 결과 SHA-256 불일치: '+plan[k].name)
            hashes=sorted(source_hashes.values())
            if rvz:
                for old in self.bundles(id,role):
                    if self.status(old)==2 and sorted(json.loads(old['manifest']).values())==sorted(manifest.values()):
                        raise ValueError('동일한 ISO 파일 묶음이 이미 등록되어 있습니다.')
            report_progress(progress,'라이브러리 등록 중')
            with self.db:
                self.db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?,0)',(bid,id,role,region,memo,json.dumps(manifest,ensure_ascii=False))); self.db.execute('INSERT INTO source_hashes VALUES(?,?)',(bid,json.dumps(hashes))); self.db.execute('INSERT OR IGNORE INTO tabs VALUES(?,?)',(id,role))
                if applied_update is not None:self.db.execute('INSERT INTO applied_updates VALUES(?,?,?)',(bid,*applied_update))
                if wua_titles:self.db.execute('INSERT INTO wua_contents VALUES(?,?)',(bid,json.dumps(wua_titles)))
            return bid
        except Exception: shutil.rmtree(root);raise
    def trash(self,b):
        src=self.bundle_root(b); dst=self.root/'Trash'/b['id']; dst.parent.mkdir(exist_ok=True)
        if src.exists():src.rename(dst)
        with self.db:self.db.execute('UPDATE bundles SET deleted=1 WHERE id=?',(b['id'],))
    def empty_trash(self):
        # Only the program's Trash folder, never Library, BIOS, or separately
        # archived deleted nodes. Do not follow directory junctions/symlinks.
        root=self.root/'Trash'
        def reparse(p):
            st=p.lstat()
            return p.is_symlink() or bool(getattr(st,'st_file_attributes',0)&0x400)
        if os.path.lexists(root) and (reparse(root) or not root.is_dir()):
            raise ValueError('휴지통 경로가 일반 폴더가 아닙니다.')
        active={str(b['id']).casefold() for b in self.bundles()}
        entries=list(root.iterdir()) if root.is_dir() else []
        if any(p.name.casefold() in active for p in entries):
            raise ValueError('휴지통에 활성 파일 ID와 충돌하는 항목이 있습니다. 삭제를 중단했습니다.')
        deleted={str(b['id']):b for b in self.bundles(deleted=1)}
        if any(not re.fullmatch('[a-fA-F0-9]{32}',i) for i in deleted):
            raise ValueError('휴지통 기록의 파일 ID가 올바르지 않습니다.')
        failures=[];total=len(entries);progress=getattr(self,'progress',None)
        report_progress(progress,'휴지통 비우는 중',0,total)
        for n,p in enumerate(entries,1):
            try:
                if p.is_symlink():p.unlink()
                elif reparse(p):
                    if p.is_dir():p.rmdir()
                    else:p.unlink()
                elif p.is_dir():shutil.rmtree(p)
                else:p.unlink()
            except OSError as e:failures.append(f'{p.name}: {e}')
            report_progress(progress,'휴지통 비우는 중',n,total)
        # Remove only deleted records whose files no longer exist. Preserve
        # records of any failed or partially deleted bundle for a retry.
        with self.db:
            self.db.executemany('DELETE FROM bundles WHERE deleted=1 AND id=?',
                [(i,) for i in deleted if not os.path.lexists(root/i)])
        if failures:raise ValueError('일부 휴지통 항목을 삭제하지 못했습니다. 남은 파일은 다시 시도하세요.\n'+'\n'.join(failures[:5]))
    def untrash(self,b):
        src=self.bundle_root(b); dst=self.role_path(b['node'],b['role'])/b['id']; dst.parent.mkdir(parents=True,exist_ok=True)
        if not src.exists() or dst.exists():raise ValueError('복원할 파일이 없거나 대상이 존재합니다.')
        src.rename(dst)
        with self.db:
            self.db.execute('UPDATE bundles SET deleted=0 WHERE id=?',(b['id'],))
            self.db.execute('INSERT OR IGNORE INTO tabs VALUES(?,?)',(b['node'],b['role']))
    def bios_root(self,code):return self.root/'BIOS'/slug(code)
    def bios_files(self,code):return regular_files(self.bios_root(code))
    def bios_match(self,code,p):
        h=digest(p,'md5')
        name=next((name for name,md in BIOS.get(code,[]) if md and h==md),None)
        if name:return name
        if BIOS_ZIP.get(code) and zipfile.is_zipfile(p):
            return next((n for n,entries in BIOS_ZIP[code].items() if bios_zip_match(p,entries)),None)
        return None
    def bios_requirements(self,code):
        entries=BIOS.get(code,[])
        matches={self.bios_match(code,p) for p in self.bios_files(code)}
        missing=[n for n,h in entries if h and n not in matches]+[n for n in BIOS_ZIP.get(code,{}) if n not in matches]
        unknown=[n for n,h in entries if not h]
        return missing,unknown
    def bios_present(self,code):
        missing,unknown=self.bios_requirements(code)
        return not missing and not unknown
    def trash_bios(self,code,p):
        p=Path(p);root=self.bios_root(code)
        if not inside(p,root) or not p.is_file():raise ValueError('BIOS 파일이 없습니다.')
        trash=self.root/'Trash'/'BIOS'/code/uuid.uuid4().hex;trash.mkdir(parents=True)
        p.rename(trash/p.name)
        with self.db:self.db.execute('DELETE FROM firmware WHERE platform=? AND name=?',(code,p.name))
    def restore_bios(self,p):
        p=Path(p);base=self.root/'Trash'/'BIOS'
        if not inside(p,base) or not p.is_file():raise ValueError('복원 파일이 없습니다.')
        code=p.relative_to(base).parts[0];dst=self.bios_root(code)/p.name
        if dst.exists():raise ValueError('같은 이름이 이미 있습니다.')
        dst.parent.mkdir(parents=True,exist_ok=True);p.rename(dst)
        with self.db:self.db.execute('INSERT OR REPLACE INTO firmware VALUES(?,?,?)',(code,dst.name,digest(dst)))
    def migrate_legacy(self,legacy_db):
        if self.all():raise ValueError('기존 데이터가 없는 경우에만 v0.1 가져오기를 실행할 수 있습니다.')
        legacy_db=Path(legacy_db).resolve();oldroot=legacy_db.parent/'Library'
        if oldroot.resolve()==self.library.resolve():raise ValueError('v0.2는 다른 폴더에 압축을 풀어 실행하세요.')
        with closing(sqlite3.connect(legacy_db.as_uri()+'?mode=ro',uri=True)) as src:
            src.row_factory=sqlite3.Row; rows=src.execute('SELECT * FROM nodes').fetchall()
        if not rows:return
        from platforms import label,search
        ids={}; pending=list(rows); created=[]
        try:
            while pending:
                progressed=False
                for r in pending[:]:
                    if r['parent'] and r['parent'] not in ids:continue
                    code=r['platform']; matches=[c for c in PLATFORMS if code.casefold() in (c.casefold(),label(c).casefold(),PLATFORMS[c]['ko'].casefold())]; code=matches[0] if matches else code
                    nid=self.create(r['kind'],r['name'],ids.get(r['parent']),r['year'],code);ids[r['id']]=nid;created.append(nid)
                    self.update(nid,relation=r['relation'],remake_no=r['remake_no'],recommended=r['recommended'],official='yes' if r['official']=='yes' else 'no',fan='yes' if r['fan']=='yes' else 'no',notes=r['notes'],expected=1)
                    if r['kind'] in GAME_KINDS:
                        chain=[r];par=r['parent']
                        while par:
                            q=next(x for x in rows if x['id']==par);chain.insert(0,q);par=q['parent']
                        oldpath=oldroot.joinpath(*(x['folder'] for x in chain))
                        if not inside(oldpath,oldroot):raise ValueError('잘못된 이전 폴더 경로')
                        for role,d in ROLE_DIRS.items():
                            source=oldpath/d; files=regular_files(source)
                            if not files:continue
                            bid=uuid.uuid4().hex;target=self.role_path(nid,role)/bid;target.mkdir(parents=True);manifest={}
                            for p in files:
                                dest=target/p.relative_to(source);dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dest);stamp(dest,r['year']);manifest[dest.relative_to(target).as_posix()]=digest(dest)
                            region,memo=guess([p.name for p in files]);
                            with self.db:
                                self.db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?,0)',(bid,nid,role,region,memo,json.dumps(manifest,ensure_ascii=False)));self.db.execute('INSERT OR IGNORE INTO tabs VALUES(?,?)',(nid,role))
                    pending.remove(r);progressed=True
                if not progressed:raise ValueError('이전 데이터베이스의 계층 구조가 잘못되었습니다.')
        except Exception:
            for id in reversed(created):
                p=self.path(id)
                if p.exists():shutil.rmtree(p)
                with self.db:self.db.execute('DELETE FROM nodes WHERE id=?',(id,))
            raise
    def import_bios(self,code,paths):
        if not bios_supported(code):raise ValueError('검증 가능한 BIOS 목록이 없는 기종입니다.')
        plan,w=import_plan(paths);root=self.bios_root(code);root.mkdir(parents=True,exist_ok=True)
        pending={};existing={p.name.casefold():p for p in self.bios_files(code)};existing_hashes={digest(p) for p in self.bios_files(code)}
        for src in plan.values():
            name=self.bios_match(code,src)
            if not name:raise ValueError(src.name+' : 알려진 BIOS 해시 또는 ZIP 내부 ROM 기준과 일치하지 않습니다. 다른 덤프/버전은 구동 관련 파일로 보관하세요.')
            h=digest(src);dst=root/name
            if name.casefold() in existing:
                if digest(existing[name.casefold()])==h:continue
                raise ValueError(name+' : 기존 파일을 먼저 휴지통으로 이동하세요.')
            if h in existing_hashes:continue
            if name in pending and pending[name][1]!=h:raise ValueError('BIOS 충돌: '+name)
            pending[name]=(src,h)
        for name,(src,h) in pending.items():
            dst=root/name;shutil.copy2(src,dst)
            with self.db:self.db.execute('INSERT OR REPLACE INTO firmware VALUES(?,?,?)',(code,name,h))

def bios_zip_match(path,expected):
    try:
        with zipfile.ZipFile(path) as z:
            members={}
            for f in z.infolist():
                if f.is_dir():continue
                key=f.filename.casefold()
                if key in expected:
                    if key in members or f.flag_bits&1 or f.file_size>32*1024*1024:return False
                    members[key]=f
            if set(members)!=set(expected):return False
            for key,f in members.items():
                h=hashlib.md5()
                with z.open(f) as src:
                    for chunk in iter(lambda:src.read(1024*1024),b''):h.update(chunk)
                if h.hexdigest()!=expected[key]:return False
            return True
    except (OSError,RuntimeError,ValueError,zipfile.BadZipFile,NotImplementedError):return False

# CI appends the official upstream ZIP as a base64 constant, preserving the v0.4 update allowlist.

# Wii U Archive (ZArchive v1). Format reference: Exzap/ZArchive v0.1.2,
# zarchivecommon.h, zarchivereader.cpp and zarchivewriter.cpp (MIT-0).
# No encrypted-disc handling or external executable is needed.
WUA_BLOCK=65536
WUA_MAX_BYTES=128*1024**3
WUA_META_LIMIT=64*1024**2
WUA_MAGIC=0x169f52d6
WUA_VERSION=0x61bf3a01

def wua_zstd():
    try:
        from compression import zstd
    except ImportError:
        from backports import zstd
    return zstd

def wua_safe_name(name):
    if (not name or name in ('.','..') or name[-1] in ' .' or
        re.search(r'[<>:"/\\|?*\x00-\x1f]',name) or
        re.fullmatch(r'(?i)(CON|PRN|AUX|NUL|COM[1-9¹²³]|LPT[1-9¹²³])',name.split('.')[0].rstrip(' '))):
        raise ValueError('WUA에 안전하지 않은 파일 이름이 있습니다: '+repr(name))
    try:raw=name.encode('cp1252',errors='surrogateescape')
    except UnicodeError:raise ValueError('WUA 형식에서 지원하지 않는 파일 이름: '+repr(name))
    if len(raw)>255:raise ValueError('WUA 파일 이름이 너무 깁니다.')
    return raw

def wua_path_key(parts):
    # ZArchive comparison folds ASCII bytes only, not Unicode casefold (ß != ss).
    return tuple(wua_safe_name(part).lower() for part in parts)

def wua_disk_mapping(dirs,files):
    # Windows cannot represent every byte name or every case-distinct sibling.
    # Keep an in-memory reversible mapping; never overwrite an existing sibling.
    mapping={():()};used={};reserved={};display={}
    for parts in [*dirs,*files]:
        raw=wua_safe_name(parts[-1])
        try:name=raw.decode('utf-8') if any(b>=128 for b in raw) else parts[-1]
        except UnicodeError:name=raw.decode('cp1252',errors='surrogateescape')
        if any(0xdc80<=ord(ch)<=0xdcff for ch in name):name=None
        if name is not None:
            try:wua_safe_name(name)
            except ValueError:
                # Unicode UTF-8 names may not be encodable in CP1252; raw bytes already validated.
                if re.search(r'[<>:"/\\|?*\x00-\x1f]',name) or name[-1] in ' .':name=None
        display[parts]=name
        if name is not None:reserved.setdefault(parts[:-1],set()).add(name.upper())
    for parts in sorted(display,key=lambda x:(len(x),wua_path_key(x),x)):
        parent=parts[:-1];name=display[parts];siblings=used.setdefault(parent,set())
        if name is None or name.upper() in siblings:
            base='~wua-'+hashlib.sha256(wua_safe_name(parts[-1])).hexdigest()[:16]
            name=base;n=0
            while name.upper() in siblings or name.upper() in reserved.get(parent,set()):
                n+=1;name=base+'-'+str(n)
        siblings.add(name.upper());mapping[parts]=mapping[parent]+(name,)
    return mapping

def wua_title_layout(dirs,files,require_base=True):
    roots={p[0] for p in dirs if len(p)==1}
    if not roots or any(len(p)<2 or p[0] not in roots for p in files):
        raise ValueError('WUA 최상위에는 타이틀 폴더만 있어야 합니다.')
    if any(not re.fullmatch(r'[0-9a-fA-F]{16}_v[0-9]+',r) for r in roots):
        raise ValueError('WUA 타이틀 폴더 이름은 16자리 Title ID_v버전 형식이어야 합니다.')
    # Some playable WUA dumps use a zero ID placeholder; Cemu resolves the
    # actual title from the contained metadata. Do not guess or rewrite its ID.
    bases=[r for r in roots if r.lower().startswith(('00050000','00050002','00050010','00050030'))]
    zero='0000000000000000_v0'
    if zero in roots and all((zero,part) in dirs for part in ('code','content','meta')):bases.append(zero)
    if require_base and not bases:raise ValueError('WUA에 본편 code/content/meta가 있는 타이틀이 없습니다: '+', '.join(sorted(roots)))
    for r in bases:
        if not all((r,part) in dirs for part in ('code','content','meta')) or (r,'meta','meta.xml') not in files:
            raise ValueError('WUA 본편의 code/content/meta 또는 meta.xml이 누락되었습니다: '+r)
        if not any(len(p)==3 and p[:2]==(r,'code') and p[2].lower().endswith('.rpx') for p in files):
            raise ValueError('WUA 본편의 RPX 실행 파일이 누락되었습니다: '+r)
    return tuple(sorted(roots))

def wua_reparse(path):
    st=path.lstat()
    return path.is_symlink() or bool(getattr(st,'st_file_attributes',0)&0x400)

def wua_folder_plan(root,original=None,require_base=True,validate_layout=True):
    import stat
    root=Path(root)
    if not root.is_dir() or wua_reparse(root):raise ValueError('올바른 WUA 작업 폴더가 아닙니다.')
    dirs=set();files={};seen=set();total=0
    reverse={disk:archive for archive,disk in (original or {}).get('disk_mapping',{}).items()}
    resolved={():()}
    for folder,subdirs,names in os.walk(root,followlinks=False):
        parent=Path(folder)
        for name in sorted([*subdirs,*names]):
            p=parent/name;disk_parts=p.relative_to(root).parts
            if disk_parts in reverse:parts=reverse[disk_parts]
            else:
                try:raw=name.encode('cp1252')
                except UnicodeError:raw=name.encode('utf-8')
                parts=resolved[disk_parts[:-1]]+(raw.decode('cp1252',errors='surrogateescape'),)
            resolved[disk_parts]=parts
            key=wua_path_key(parts)
            if len(parts)>256 or key in seen or wua_reparse(p):raise ValueError('WUA 작업 폴더에 중복 경로 또는 링크가 있습니다: '+str(p))
            seen.add(key)
            if len(seen)>1000000:raise ValueError('WUA 파일 수 제한 초과')
            st=p.lstat()
            if stat.S_ISDIR(st.st_mode):dirs.add(parts)
            elif stat.S_ISREG(st.st_mode):
                files[parts]=(p,st.st_size);total+=st.st_size
            else:raise ValueError('WUA는 일반 파일과 폴더만 지원합니다.')
    if not files or not 0<total<=WUA_MAX_BYTES:raise ValueError('WUA 작업 데이터 크기 제한 초과 또는 빈 데이터')
    return dirs,files,total,wua_title_layout(dirs,files,require_base) if validate_layout else ()

def wua_read_exact(f,offset,size):
    f.seek(offset);data=f.read(size)
    if len(data)!=size:raise ValueError('잘린 WUA 파일')
    return data

def wua_footer_hash(f,size,footer,progress=None):
    h=hashlib.sha256();f.seek(0);left=size-144;done=0;last=0
    report_progress(progress,'WUA 무결성 검사',0,size)
    while left:
        b=f.read(min(left,4*1024**2))
        if not b:raise ValueError('잘린 WUA 파일')
        h.update(b);left-=len(b);done+=len(b)
        if time.monotonic()-last>=0.25:
            report_progress(progress,'WUA 무결성 검사',done,size);last=time.monotonic()
    actual=h.copy();actual.update(footer)
    h.update(footer[:96]+bytes(32)+footer[128:])
    if h.digest()!=footer[96:128]:raise ValueError('WUA 내부 SHA-256 불일치')
    report_progress(progress,'WUA 무결성 검사',size,size)
    return actual.hexdigest()

def wua_index(f,progress=None,require_base=True,verify_hash=True,verified=None):
    import struct
    f.seek(0,2);size=f.tell()
    if not 144<size<=WUA_MAX_BYTES+6*WUA_META_LIMIT:raise ValueError('지원하지 않는 WUA 크기')
    footer=wua_read_exact(f,size-144,144)
    values=struct.unpack('>12Q32sQII',footer)
    if values[-3:]!=(size,WUA_VERSION,WUA_MAGIC):raise ValueError('지원하지 않는 WUA/ZArchive 형식')
    sections=list(zip(values[:12:2],values[1:12:2]))
    data,records,names,tree,meta_dir,meta=sections
    end=0
    for offset,length in sections:
        if offset<end or offset+length>size-144:raise ValueError('잘못된 WUA 영역')
        end=offset+length
    if data[0]!=0 or meta_dir[1] or meta[1] or end!=size-144:raise ValueError('지원하지 않는 WUA 메타데이터')
    if any(n>WUA_META_LIMIT for _,n in sections[1:]) or not records[1] or records[1]%40 or not tree[1] or tree[1]%16:
        raise ValueError('잘못된 WUA 인덱스')
    if tree[1]//16>1000001:raise ValueError('WUA 파일 수 제한 초과')
    if verify_hash:
        archive_sha256=wua_footer_hash(f,size,footer,progress)
        if verified is not None:verified['archive_sha256']=archive_sha256
    offsets=wua_read_exact(f,*records);name_data=wua_read_exact(f,*names);nodes=wua_read_exact(f,*tree)
    count=len(nodes)//16
    def entry(i):return struct.unpack_from('>IIII',nodes,i*16)
    def get_name(i):
        if not 0<=i<len(name_data):raise ValueError('잘못된 WUA 이름 인덱스')
        n=name_data[i];i+=1
        if n&128:
            if i>=len(name_data):raise ValueError('잘린 WUA 이름')
            n=(n&127)|(name_data[i]<<7);i+=1
        if not n or i+n>len(name_data):raise ValueError('잘못된 WUA 이름 길이')
        name=name_data[i:i+n].decode('cp1252',errors='surrogateescape')
        wua_safe_name(name);return name
    root=entry(0)
    if root[0]!=0x7fffffff:raise ValueError('잘못된 WUA 루트')
    dirs=set();files={};seen={0};paths=set();pending=[(0,())];total=0;max_end=0;duplicates={}
    while pending:
        idx,parent=pending.pop();flag,start,n,reserved=entry(idx)
        if flag&0x80000000 or reserved or start>count or n>count-start or (n and start==0):
            raise ValueError('잘못된 WUA 디렉터리 인덱스')
        siblings={}
        reserved_names={wua_safe_name(get_name(entry(child)[0]&0x7fffffff)).lower() for child in range(start,start+n)}
        for child in range(start,start+n):
            if child in seen:raise ValueError('WUA 순환 또는 중복 노드')
            seen.add(child);flag,lo,sz,hi=entry(child)
            name=get_name(flag&0x7fffffff);raw=wua_safe_name(name).lower();path=parent+(name,);key=wua_path_key(path)
            ordinal=siblings.get(raw,0);siblings[raw]=ordinal+1
            if ordinal:
                # ZArchive/Cemu's LookUp returns the first matching node. Keep
                # all later file nodes separately rather than overwrite data.
                if not flag&0x80000000 or key in {wua_path_key(d) for d in dirs if d[:-1]==parent}:raise ValueError('WUA 중복 디렉터리/파일 충돌: '+repr('/'.join(path)))
                ext=Path(name).suffix
                if len(ext)>16:ext=''
                alias='~wua-duplicate-'+hashlib.sha256(raw).hexdigest()[:16]+'-'+str(ordinal)+ext
                while wua_safe_name(alias).lower() in reserved_names:alias='~'+alias
                path=parent+(alias,);key=wua_path_key(path)
                while key in paths:
                    alias='~'+alias;path=parent+(alias,);key=wua_path_key(path)
                duplicates[path]=(name,ordinal)
            if key in paths:raise ValueError('WUA 경로 충돌: '+repr('/'.join(path)))
            if len(path)>256:raise ValueError('WUA 경로 깊이 제한 초과: '+repr('/'.join(path)))
            paths.add(key)
            if flag&0x80000000:
                offset=lo|((hi&65535)<<32);length=sz|((hi>>16)<<32)
                total+=length;max_end=max(max_end,offset+length)
                if total>WUA_MAX_BYTES or max_end>WUA_MAX_BYTES:raise ValueError('WUA 압축 해제 크기 제한 초과')
                files[path]=(offset,length)
            else:dirs.add(path);pending.append((child,path))
    if len(seen)!=count or not files or not total:raise ValueError('잘못된 WUA 파일 트리')
    titles=wua_title_layout(dirs,files,require_base)
    # Shared identical byte ranges can be referenced by multiple file nodes.
    # Partial overlap is not expected and remains rejected.
    ranges=sorted({(offset,offset+length) for offset,length in files.values() if length})
    for prev,cur in zip(ranges,ranges[1:]):
        if cur[0]<prev[1]:raise ValueError('WUA 파일 데이터가 부분적으로 겹칩니다.')
    minimum_blocks=(max_end+WUA_BLOCK-1)//WUA_BLOCK
    if len(offsets)//40<(minimum_blocks+15)//16:raise ValueError('WUA 블록 인덱스 불일치')
    block_offsets=[];pos=0
    for i in range(0,len(offsets),40):
        start,*lengths=struct.unpack_from('>Q16H',offsets,i)
        if start!=pos:raise ValueError('WUA 압축 블록 위치 불일치')
        for n in lengths:
            if pos==data[1]:break
            n+=1
            if pos+n>data[1]:raise ValueError('WUA 압축 블록 범위 오류')
            block_offsets.append((pos,n));pos+=n
    if pos!=data[1] or len(block_offsets)<minimum_blocks:raise ValueError('WUA 압축 데이터 길이 불일치')
    return dirs,files,block_offsets,total,titles,duplicates

def wua_read_content(source,destination=None,progress=None,require_base=True,expected_sha256=None,details=None):
    source=Path(source)
    if source.suffix.lower()!='.wua' or not source.is_file() or wua_reparse(source):
        raise ValueError('일반 WUA 파일을 선택하세요.')
    zstd=wua_zstd();dest=Path(destination) if destination is not None else None
    with source.open('rb') as f:
        verified={}
        dirs,files,blocks,total,titles,duplicates=wua_index(f,progress,require_base,verified=verified)
        if expected_sha256 is not None and verified['archive_sha256']!=expected_sha256:raise ValueError('등록된 원본 WUA SHA-256 불일치')
        mapping=wua_disk_mapping(dirs,files) if dest is not None else {}
        if dest is not None:
            if os.path.lexists(dest):raise ValueError('WUA 작업 폴더가 이미 존재합니다.')
            if shutil.disk_usage(dest.parent).free<total:raise ValueError('WUA 분해에 필요한 저장 공간이 부족합니다.')
            dest.mkdir()
        manifest={};cached=-1;block=b'';done=0;last=0;metadata={};metadata_bytes=0
        # Read contiguous compressed blocks in groups instead of seeking and
        # reading 64 KiB frames one at a time. Decode only referenced blocks.
        raw_start=raw_end=-1;raw_batch=b'';raw_offset=0
        def compressed_block(index):
            nonlocal raw_start,raw_end,raw_batch,raw_offset
            if not raw_start<=index<raw_end:
                raw_start=index;raw_end=min(index+32,len(blocks));raw_offset=blocks[index][0]
                end,length=blocks[raw_end-1];raw_batch=wua_read_exact(f,raw_offset,end+length-raw_offset)
            offset,length=blocks[index];start=offset-raw_offset
            return raw_batch[start:start+length]
        stage='WUA 분해 중' if dest is not None else 'WUA 재조립 데이터 검증'
        try:
            if dest is not None:
                for parts in sorted(dirs,key=lambda p:(len(p),p)):dest.joinpath(*mapping[parts]).mkdir()
            report_progress(progress,stage,0,total)
            for parts,(offset,length) in sorted(files.items(),key=lambda kv:kv[1][0]):
                h=hashlib.sha256()
                capture=details is not None and len(parts)==3 and parts[1:] in (('meta','meta.xml'),('code','app.xml'))
                if capture:
                    metadata_bytes+=length
                    if length>2*1024**2 or metadata_bytes>16*1024**2:raise ValueError('Wii U 메타데이터 크기 제한 초과')
                xml=bytearray() if capture else None
                with (dest.joinpath(*mapping[parts]).open('xb') if dest is not None else no_dolphin()) as out:
                    left=length
                    while left:
                        index,inside_block=divmod(offset,WUA_BLOCK)
                        if index!=cached:
                            raw=compressed_block(index)
                            if len(raw)==WUA_BLOCK:block=raw
                            else:
                                dec=zstd.ZstdDecompressor(options={zstd.DecompressionParameter.window_log_max:16})
                                block=dec.decompress(raw,max_length=WUA_BLOCK+1)
                                if len(block)!=WUA_BLOCK or not dec.eof or dec.unused_data:
                                    raise ValueError('손상된 WUA 압축 블록')
                            cached=index
                        n=min(left,WUA_BLOCK-inside_block);chunk=block[inside_block:inside_block+n]
                        if out is not None:out.write(chunk)
                        if xml is not None:xml.extend(chunk)
                        h.update(chunk);offset+=n;left-=n;done+=n
                        if time.monotonic()-last>=0.25:
                            report_progress(progress,stage,done,total);last=time.monotonic()
                manifest[parts]=h.hexdigest()
                if xml is not None:metadata[parts]=bytes(xml)
            report_progress(progress,stage,total,total)
        except Exception:
            if dest is not None:shutil.rmtree(dest,ignore_errors=True)
            raise
    if details is not None:details.update(files=files,blocks=blocks,metadata=metadata)
    result={'titles':titles,'dirs':dirs,'manifest':manifest,**verified}
    if duplicates:result['duplicates']=duplicates
    if dest is not None and any(k!=v for k,v in mapping.items()):result['disk_mapping']=mapping
    return result

def wua_write_index(f,h,records,dirs,loc,duplicates):
    import struct
    from collections import deque
    def emit(data):f.write(data);h.update(data)
    sections=[(0,f.tell())];emit(bytes((-f.tell())%8))
    start=f.tell()
    for record in records:emit(struct.pack('>Q16H',*record))
    sections.append((start,f.tell()-start))
    def archive_name(parts):return duplicates.get(parts,(parts[-1],0))[0]
    name_offsets={};start=f.tell()
    for name in sorted({archive_name(parts) for parts in [*dirs,*loc]}):
        raw=wua_safe_name(name);name_offsets[name]=f.tell()-start;n=len(raw)
        emit(bytes([n]) if n<128 else bytes([(n&127)|128,n>>7]));emit(raw)
    sections.append((start,f.tell()-start))
    children={p:[] for p in [(),*dirs]}
    for parts in [*dirs,*loc]:children[parts[:-1]].append(parts)
    for items in children.values():items.sort(key=lambda p:(wua_safe_name(archive_name(p)).lower(),duplicates.get(p,('',0))[1]))
    queue=deque([()]);next_index=1;start=f.tell()
    while queue:
        p=queue.popleft();name=0x7fffffff if not p else name_offsets[archive_name(p)]
        if p in loc:
            off,length=loc[p]
            emit(struct.pack('>IIII',name|0x80000000,off&0xffffffff,length&0xffffffff,((length>>32)<<16)|(off>>32)))
        else:
            kids=children[p];emit(struct.pack('>IIII',name,next_index,len(kids),0))
            next_index+=len(kids);queue.extend(kids)
    sections.append((start,f.tell()-start));sections.extend([(f.tell(),0)]*2)
    footer=struct.pack('>12Q32sQII',*(x for pair in sections for x in pair),bytes(32),f.tell()+144,WUA_VERSION,WUA_MAGIC)
    h.update(footer);f.write(footer[:96]+h.digest()+footer[128:])

def wua_compression_workers():
    # Keep memory/CPU pressure bounded and leave capacity for the UI.
    return max(1,min(8,(os.cpu_count() or 2)-1))

def wua_pack(root,out,progress=None,original=None,require_base=True,allow_unchanged=False,prepared_plan=None,workers=None):
    import struct
    from collections import deque
    from concurrent.futures import ThreadPoolExecutor
    from threading import local
    root=Path(root);out=Path(out)
    if out.suffix.lower()!='.wua' or os.path.lexists(out) or inside(out,root):raise ValueError('잘못된 WUA 결과 경로')
    dirs,files,total,titles=prepared_plan if prepared_plan is not None else wua_folder_plan(root,original,require_base)
    duplicates=(original or {}).get('duplicates',{})
    if original is not None and titles!=original['titles']:raise ValueError('본편/업데이트/DLC 타이틀 폴더가 변경되었습니다.')
    if duplicates:
        if not set(duplicates)<=set(files):raise ValueError('중복 파일 보존용 임시 파일이 삭제되었습니다. 원래 작업 폴더를 유지하세요.')
        normal_keys={wua_path_key(p) for p in files if p not in duplicates}
        if any(wua_path_key(p[:-1]+(name,)) not in normal_keys for p,(name,ordinal) in duplicates.items()):
            raise ValueError('중복 파일의 최초 원본 경로가 삭제되었습니다.')
    if shutil.disk_usage(out.parent).free<total+min(64*1024**2,total+WUA_BLOCK):
        raise ValueError('WUA 재조립에 필요한 저장 공간이 부족합니다.')
    zstd=wua_zstd();manifest={};loc={};records=[];pending=bytearray();done=0;last=0;block_count=0
    # Independent frames are required by ZArchive. Parallelize groups of
    # frames, not a single multi-threaded frame, and keep the original order.
    batch_bytes=16*WUA_BLOCK
    workers=max(1,min(8,int(workers if workers is not None else wua_compression_workers()),(total+batch_bytes-1)//batch_bytes))
    context=local();queue_batches=deque();h=hashlib.sha256()
    def compress_batch(data):
        if not hasattr(context,'compressor'):
            context.compressor=zstd.ZstdCompressor(level=3)
        compressor=context.compressor;output=[];lengths=[]
        for start in range(0,len(data),WUA_BLOCK):
            raw=data[start:start+WUA_BLOCK]
            if len(raw)!=WUA_BLOCK:raise ValueError('잘못된 WUA 압축 블록 크기')
            compressor.set_pledged_input_size(WUA_BLOCK)
            packed=compressor.compress(raw,zstd.ZstdCompressor.FLUSH_FRAME)
            if len(packed)>=WUA_BLOCK:packed=raw
            output.append(packed);lengths.append(len(packed))
        return lengths,b''.join(output)
    stage=f'WUA 재조립 중 · 압축 작업자 {workers}개'
    try:
        with ThreadPoolExecutor(max_workers=workers,thread_name_prefix='WUA') as pool,out.open('xb') as f:
            def emit(data):
                f.write(data);h.update(data)
            def write_batch(batch):
                nonlocal block_count,last
                lengths,data=batch;pos=f.tell()
                for length in lengths:
                    if block_count%16==0:records.append([pos,*[0]*16])
                    records[-1][1+block_count%16]=length-1;block_count+=1;pos+=length
                emit(data)
                now=time.monotonic()
                if now-last>=0.25:
                    report_progress(progress,stage,min(block_count*WUA_BLOCK,total),total);last=now
            def submit_batch(data):
                if workers==1:write_batch(compress_batch(data));return
                queue_batches.append(pool.submit(compress_batch,data))
                # At most two batches per worker in flight (<=16 MiB raw).
                if len(queue_batches)>=workers*2:write_batch(queue_batches.popleft().result())
            report_progress(progress,stage,0,total)
            for parts,(path,length) in sorted(files.items()):
                if wua_reparse(path):raise ValueError('작업 중 파일이 링크로 변경되었습니다.')
                loc[parts]=(done,length);fh=hashlib.sha256();actual=0
                with path.open('rb') as src:
                    for chunk in iter(lambda:src.read(1024*1024),b''):
                        actual+=len(chunk);done+=len(chunk);fh.update(chunk)
                        if actual>length:raise ValueError('재조립 중 파일 크기가 변경되었습니다.')
                        pending.extend(chunk)
                        n=len(pending)//batch_bytes*batch_bytes
                        for j in range(0,n,batch_bytes):submit_batch(bytes(pending[j:j+batch_bytes]))
                        del pending[:n]
                        if time.monotonic()-last>=0.25:
                            report_progress(progress,stage,min(block_count*WUA_BLOCK,total),total);last=time.monotonic()
                if actual!=length:raise ValueError('재조립 중 파일 크기가 변경되었습니다.')
                manifest[parts]=fh.hexdigest()
            if original is not None and not allow_unchanged and manifest==original['manifest'] and dirs==original['dirs']:
                raise ValueError('수정된 게임 파일이 없습니다. 패치를 적용한 후 다시 확인하세요.')
            if pending:
                submit_batch(bytes(pending)+bytes((-len(pending))%WUA_BLOCK))
            while queue_batches:write_batch(queue_batches.popleft().result())
            wua_write_index(f,h,records,dirs,loc,duplicates)
        report_progress(progress,stage,total,total)
        checked=wua_read_content(out,None,progress,require_base)
        if checked['titles']!=titles or checked['dirs']!=dirs or checked['manifest']!=manifest or checked.get('duplicates',{})!=duplicates:
            raise ValueError('WUA 재조립 결과가 작업 파일과 일치하지 않습니다.')
        return checked
    except Exception:
        out.unlink(missing_ok=True);raise


def wua_validate_addon_titles(titles,role):
    prefix={'update':'0005000e','dlc':'0005000c'}[role]
    if len(titles)!=1 or not titles[0].lower().startswith(prefix):
        raise ValueError(ROLES[role]+' 전용 타이틀 하나가 포함된 WUA/복호화 폴더를 등록하세요.')
    title,version=titles[0].lower().split('_v')
    if not re.fullmatch(r'[0-9a-f]{16}',title) or not version.isdecimal() or int(version)>65535:raise ValueError('Wii U 타이틀 ID/버전 오류')

def wua_xml_title(path,app=False):
    import xml.etree.ElementTree as ET
    if isinstance(path,bytes):raw=path
    else:
        path=Path(path)
        if path.stat().st_size>2*1024**2:raise ValueError('Wii U 메타데이터 크기 제한 초과')
        raw=path.read_bytes()
    if len(raw)>2*1024**2:raise ValueError('Wii U 메타데이터 크기 제한 초과')
    if b'<!DOCTYPE' in raw.upper() or b'<!ENTITY' in raw.upper():raise ValueError('Wii U XML 외부 엔티티는 지원하지 않습니다.')
    try:root=ET.fromstring(raw)
    except ET.ParseError as exc:raise ValueError('Wii U meta.xml 오류') from exc
    title=(root.findtext('title_id') or '').strip().lower()
    version=(root.findtext('title_version') or '').strip()
    valid_version=re.fullmatch(r'[0-9a-fA-F]{1,4}' if app else r'[0-9]{1,5}',version)
    if not re.fullmatch(r'[0-9a-f]{16}',title) or not valid_version or int(version,16 if app else 10)>65535:raise ValueError('Wii U '+('app.xml' if app else 'meta.xml')+'에 올바른 Title ID/버전이 없습니다.')
    if app and root.tag!='app':raise ValueError('Wii U app.xml 루트 오류')
    return title+'_v'+str(int(version,16 if app else 10))

def wua_title_metadata(meta,app=None):
    # Cemu uses code/app.xml (hex version). Update meta.xml may contain
    # the base title ID and a different version; app.xml is authoritative.
    declared=wua_xml_title(meta)
    if app is None:return declared
    actual=wua_xml_title(app,app=True)
    aid,mid=actual[:16],declared[:16]
    if mid!=aid and not (aid[:8] in ('0005000e','0005000c') and mid=='00050000'+aid[8:]):
        raise ValueError('Wii U app.xml과 meta.xml의 타이틀 ID 불일치')
    return actual

def wua_install_sidecar(name):
    # Only WUP/NUS package files adjacent to a validated decrypted title.
    # Never filter by extension inside code/content/meta/aoc.
    name=name.lower()
    return bool(re.fullmatch(r'[0-9a-f]{8}\.(?:app|h3)',name) or name in ('title.tmd','title.tik','title.cert'))

def wua_game_folder_plan(root,addon_role=None):
    # Accept one decrypted title directory, or a directory containing
    # complete independent title directories (base + matching add-ons).
    # Recognize installation-package leftovers beside validated titles only.
    # Other unrelated files are still errors; nothing is deleted from source.
    dirs,files,total,_=wua_folder_plan(root,validate_layout=False)
    metas=[p for p in files if len(p) in (2,3) and tuple(x.lower() for x in p[-2:])==('meta','meta.xml')]
    if not metas:raise ValueError('Wii U 복호화 폴더에 meta/meta.xml이 없습니다. APP/H3 암호화 패키지는 먼저 복호화하세요.')
    prefixes={p[:-2]:p for p in metas}
    if len(prefixes)!=len(metas) or (() in prefixes and len(prefixes)!=1):raise ValueError('Wii U 타이틀 폴더 구조가 중복되었습니다.')
    normalized_dirs=set();normalized_files={};identities=set();base_ids=[];title_names={}
    for prefix,meta in prefixes.items():
        # Top-level filesystem directory names are canonicalized, not the
        # paths inside code/content/meta (which may be referenced by games).
        app=[p for p in files if p[:-2]==prefix and tuple(x.lower() for x in p[-2:])==('code','app.xml')]
        cos=[p for p in files if p[:-2]==prefix and tuple(x.lower() for x in p[-2:])==('code','cos.xml')]
        if len(app)>1 or len(cos)>1 or (not addon_role and (len(app)!=1 or len(cos)!=1)):raise ValueError('복호화 타이틀의 code/app.xml 및 code/cos.xml을 확인하세요: '+str(files[meta][0]))
        if addon_role and not app and any(p[:-1]==prefix and wua_install_sidecar(p[-1]) for p in files):raise ValueError('설치 패키지와 섞인 업데이트/DLC는 복호화된 code/app.xml로 타이틀 ID를 확인해야 합니다.')
        title=wua_title_metadata(files[meta][0],files[app[0]][0] if app else None);ident=title[:16]
        if ident in identities:raise ValueError('같은 Title ID의 타이틀이 여러 개 있습니다: '+title)
        identities.add(ident)
        if ident.startswith('00050000'):base_ids.append(ident)
        elif not ident.startswith(('0005000e','0005000c')):raise ValueError('지원하지 않는 Wii U 타이틀 종류: '+title)
        if prefix and re.fullmatch(r'[0-9a-fA-F]{16}_v[0-9]+',prefix[0]) and prefix[0].lower()!=title:raise ValueError('타이틀 폴더명과 app.xml Title ID/버전 불일치: '+prefix[0])
        title_names[prefix]=title;normalized_dirs.add((title,))
    if addon_role:
        wua_validate_addon_titles(tuple(title_names.values()),addon_role)
    else:
        if len(base_ids)!=1:raise ValueError('본편 Wii U 타이틀이 정확히 하나 필요합니다.')
        base_id=base_ids[0]
        if any(x not in (base_id,'0005000e'+base_id[8:],'0005000c'+base_id[8:]) for x in identities):raise ValueError('본편과 Title ID/지역이 다른 업데이트 또는 DLC가 섞여 있습니다.')
    keys=set()
    for parts in [*dirs,*files]:
        if parts in prefixes and parts in dirs:continue
        prefix=() if () in prefixes else parts[:1]
        if prefix not in title_names:raise ValueError('타이틀 폴더 외부의 파일 또는 폴더: '+repr('/'.join(parts)))
        rel=parts[len(prefix):]
        if parts in files and len(rel)==1 and wua_install_sidecar(rel[0]):
            continue
        if not rel or rel[0].lower() not in ('code','content','meta','aoc'):raise ValueError('Wii U 타이틀에 예상하지 않은 파일/폴더: '+repr('/'.join(parts)))
        if parts in files and len(rel)==1:raise ValueError('Wii U 타이틀 구성 폴더 대신 파일이 있습니다.')
        new=(title_names[prefix],rel[0].lower(),*rel[1:])
        # Standard XML filenames are canonical; other file paths stay exact.
        if len(new)==3 and new[1:]==('code',new[2]) and new[2].lower() in ('app.xml','cos.xml'):new=(new[0],new[1],new[2].lower())
        if len(new)==3 and new[1]=='meta' and new[2].lower()=='meta.xml':new=(new[0],new[1],'meta.xml')
        key=wua_path_key(new)
        if key in keys:raise ValueError('Wii U 정규화 경로 충돌: '+repr('/'.join(new)))
        keys.add(key)
        if parts in dirs:normalized_dirs.add(new)
        else:normalized_files[new]=files[parts]
    titles=wua_title_layout(normalized_dirs,normalized_files,require_base=not addon_role)
    for title in titles:
        if not any(p[0]==title and len(p)>2 and p[1] in ('content','aoc','code') for p in normalized_files if p[-1].lower() not in ('app.xml','cos.xml')):
            raise ValueError('Wii U 타이틀 실제 데이터 누락: '+title)
        if title.startswith('00050000'):
            executables=[v[0] for p,v in normalized_files.items() if len(p)==3 and p[:2]==(title,'code') and p[-1].lower().endswith('.rpx')]
            if not any(wua_rpx_header(p) for p in executables):raise ValueError('Wii U 본편 RPX 실행 파일 헤더 오류: '+title)
    return normalized_dirs,normalized_files,sum(size for _,size in normalized_files.values()),titles

def wua_rpx_header(path):
    with Path(path).open('rb') as stream:
        return stream.read(4)==b'\x7fELF'

def wua_addon_plan(plan,role):
    meta=[k for k in plan if len(k.parts)>=2 and tuple(x.lower() for x in k.parts[-2:])==('meta','meta.xml')]
    if len(meta)!=1:raise ValueError('복호화된 업데이트/DLC 폴더의 meta/meta.xml 하나가 필요합니다. 암호화된 APP/H3 패키지는 먼저 복호화하세요.')
    prefix=meta[0].parts[:-2]
    apps=[v for k,v in plan.items() if k.parts[:-2]==prefix and tuple(x.lower() for x in k.parts[-2:])==('code','app.xml')]
    if len(apps)>1:raise ValueError('Wii U app.xml 중복')
    title=wua_title_metadata(plan[meta[0]],apps[0] if apps else None)
    wua_validate_addon_titles((title,),role)
    result={};sidecars=[]
    for key,path in plan.items():
        if key.parts[:len(prefix)]!=prefix:raise ValueError('타이틀 폴더 밖의 파일이 섞여 있습니다.')
        parts=key.parts[len(prefix):]
        if len(parts)==1 and wua_install_sidecar(parts[0]):
            sidecars.append(key);continue
        if not parts or parts[0].lower() not in ('code','content','meta','aoc'):raise ValueError('복호화된 타이틀에 예상하지 않은 파일이 있습니다: '+str(key))
        result[Path(title).joinpath(*parts)]=path
    if not any(k.parts[1].lower() in ('content','code','aoc') and k.name.lower() not in ('app.xml','cos.xml') for k in result):raise ValueError('업데이트/DLC 실제 데이터가 없습니다. APP/H3만 있는 경우 먼저 복호화하세요.')
    if sidecars and not apps:raise ValueError('설치 패키지와 섞인 업데이트/DLC는 복호화된 code/app.xml로 타이틀 ID를 확인해야 합니다.')
    return result,(title,)

def wua_copy_blocks(archives,catalog,expected,out,progress=None):
    # Reuse independent compressed blocks referenced by selected titles.
    # Keep intra-block offsets and independently verify all output file hashes.
    from bisect import bisect_right
    out=Path(out)
    if out.suffix.lower()!='.wua' or os.path.lexists(out):raise ValueError('잘못된 WUA 통합 결과 경로')
    jobs=[];loc={};block_count=0;size=0
    for i,(source,info) in enumerate(archives):
        selected={p:info['files'][p] for item in catalog.values() if item['archive']==i for p in item['manifest']}
        intervals=sorted((off//WUA_BLOCK,(off+n+WUA_BLOCK-1)//WUA_BLOCK) for off,n in selected.values() if n)
        spans=[]
        for lo,hi in intervals:
            if spans and lo<=spans[-1][1]:spans[-1]=(spans[-1][0],max(hi,spans[-1][1]))
            else:spans.append((lo,hi))
        starts=[];remap=[]
        for lo,hi in spans:
            starts.append(lo);remap.append(block_count);block_count+=hi-lo
            blocks=info['blocks'];a=blocks[lo][0];b,n=blocks[hi-1];size+=b+n-a
            jobs.append((source,blocks,lo,hi))
        for p,(off,n) in selected.items():
            if not n:loc[p]=(0,0);continue
            index,inside_block=divmod(off,WUA_BLOCK);j=bisect_right(starts,index)-1
            if j<0 or index>=spans[j][1]:raise ValueError('WUA 통합 블록 위치 오류')
            loc[p]=((remap[j]+index-starts[j])*WUA_BLOCK+inside_block,n)
    if block_count*WUA_BLOCK>WUA_MAX_BYTES or not block_count or set(loc)!=set(expected['manifest']):raise ValueError('WUA 통합 크기/파일 수 제한 초과')
    if shutil.disk_usage(out.parent).free<size+min(64*1024**2,size+WUA_BLOCK):raise ValueError('WUA 통합에 필요한 저장 공간이 부족합니다.')
    records=[];count=0;h=hashlib.sha256();done=0;last=0;created=False
    stage='WUA 압축 블록 직접 통합 중'
    try:
        with out.open('xb') as dst:
            created=True
            report_progress(progress,stage,0,size)
            for source,blocks,lo,hi in jobs:
                with source.open('rb') as src:
                    for first in range(lo,hi,32):
                        group=blocks[first:min(first+32,hi)];offset=group[0][0];end,n=group[-1]
                        raw=wua_read_exact(src,offset,end+n-offset);pos=dst.tell()
                        for _,length in group:
                            if count%16==0:records.append([pos,*[0]*16])
                            records[-1][1+count%16]=length-1;count+=1;pos+=length
                        dst.write(raw);h.update(raw);done+=len(raw)
                        if time.monotonic()-last>=0.25:
                            report_progress(progress,stage,done,size);last=time.monotonic()
            wua_write_index(dst,h,records,expected['dirs'],loc,expected['duplicates'])
        report_progress(progress,stage,size,size)
        checked=wua_read_content(out,None,progress)
        if any(checked[key]!=expected[key] for key in ('titles','dirs','manifest')) or checked.get('duplicates',{})!=expected['duplicates']:
            raise ValueError('WUA 통합 데이터 검증 불일치')
        return checked
    except Exception:
        if created:out.unlink(missing_ok=True)
        raise

def wua_merge(sources,work,out,progress=None,archive_hashes=None):
    # Each update/DLC is a complete independent title. Never overlay files
    # onto the base game; Cemu mounts the matching title at runtime.
    work=Path(work);merged=work/'merged';direct=all(Path(source).is_file() for _,source in sources)
    if not direct:merged.mkdir()
    catalog={};base_id=None;original_names=();archives=[]
    def take(role,source,index):
        stage=work/('part-'+str(index))
        if Path(source).is_file():
            result=wua_read_content(source,stage,progress,require_base=role=='original',expected_sha256=(archive_hashes or {}).get(Path(source)))
        else:
            stage.mkdir()
            dirs,files,total,titles=wua_folder_plan(source,require_base=False)
            mapping=wua_disk_mapping(dirs,files)
            for p in sorted(dirs,key=lambda x:(len(x),x)):stage.joinpath(*mapping[p]).mkdir()
            manifest={}
            for p,(path,size) in files.items():
                target=stage.joinpath(*mapping[p]);shutil.copy2(path,target);manifest[p]=digest(target,progress=progress)
            result={'titles':titles,'dirs':dirs,'manifest':manifest,'disk_mapping':mapping}
        return stage,result
    for index,(role,source) in enumerate(sources):
        if direct:
            info={};stage=None
            result=wua_read_content(source,None,progress,require_base=role=='original',expected_sha256=(archive_hashes or {}).get(Path(source)),details=info)
            archives.append((Path(source),info))
            def xml(parts):return info['metadata'][parts]
        else:
            stage,result=take(role,source,index)
            def xml(parts):return stage.joinpath(*result.get('disk_mapping',{}).get(parts,parts))
        titles=result['titles']
        if role=='original':
            bases=[x for x in titles if x.lower().startswith('00050000')]
            if len(bases)==1:base_id=bases[0].lower()[:16]
            elif not bases and '0000000000000000_v0' in titles:
                root='0000000000000000_v0';meta=(root,'meta','meta.xml')
                app=(root,'code','app.xml');mapping=result.get('disk_mapping',{})
                actual=wua_title_metadata(xml(meta),xml(app) if app in result['manifest'] else None)
                if not actual.startswith('00050000'):raise ValueError('0 ID WUA의 실제 본편 Title ID를 확인할 수 없습니다.')
                base_id=actual[:16]
            else:raise ValueError('통합하려면 Wii U 본편 타이틀이 정확히 하나여야 합니다.')
            original_names=tuple(titles)
        else:wua_validate_addon_titles(titles,role)
        for title in titles:
            root_id=title[:16].lower();version=int(title.split('_v')[1])
            if root_id=='0000000000000000' and role=='original':
                # Preserve zero-ID folder as-is, but only use verified meta ID for matching.
                ident=base_id
            else:ident=root_id
            if ident!=base_id and ident not in ('0005000e'+base_id[8:],'0005000c'+base_id[8:]):raise ValueError('본편과 Title ID/지역이 다른 타이틀입니다: '+title)
            if role!='original' and ident[:8]!={'update':'0005000e','dlc':'0005000c'}[role]:raise ValueError('업데이트/DLC 타이틀 종류 불일치')
            dirs={p for p in result['dirs'] if p[0]==title};manifest={p:h for p,h in result['manifest'].items() if p[0]==title}
            duplicates={p:v for p,v in result.get('duplicates',{}).items() if p[0]==title}
            mapping={p:v for p,v in result.get('disk_mapping',{}).items() if p and p[0]==title}
            # Check declared metadata when available, especially add-ons.
            meta=(title,'meta','meta.xml')
            if ident[:8] in ('0005000e','0005000c'):
                if meta not in manifest or not any(len(p)>2 and p[1].lower() in ('code','content','aoc') for p in manifest):raise ValueError('업데이트/DLC 메타데이터 또는 데이터 누락: '+title)
                app=(title,'code','app.xml')
                actual=wua_title_metadata(xml(meta),xml(app) if app in manifest else None)
                if actual.lower()!=title.lower():raise ValueError('WUA 폴더와 meta.xml의 Title ID/버전 불일치: '+title)
            if ident in catalog:
                prior=catalog[ident]
                if role=='original':raise ValueError('본편 WUA에 동일 Title ID가 여러 버전 포함되어 있습니다.')
                if version<prior['version']:raise ValueError('기존보다 낮은 업데이트/DLC 버전은 적용하지 않습니다.')
                if version==prior['version']:
                    if manifest==prior['manifest'] and dirs==prior['dirs'] and duplicates==prior['duplicates']:continue
                    raise ValueError('같은 버전의 업데이트/DLC 데이터가 다릅니다. 원본을 확인하세요.')
                if not direct:shutil.rmtree(merged/prior['title'])
            if not direct:
                disk_root=mapping.get((title,),(title,))
                if disk_root!=(title,):raise ValueError('타이틀 루트 이름 충돌')
                (stage/title).rename(merged/title)
            catalog[ident]={'title':title,'version':version,'dirs':dirs,'manifest':manifest,'duplicates':duplicates,'disk_mapping':mapping,'archive':index}
    titles=tuple(sorted(x['title'] for x in catalog.values()))
    if titles==tuple(sorted(original_names)):raise ValueError('선택한 업데이트/DLC가 이미 포함되어 있습니다.')
    expected={'titles':titles,'dirs':set(),'manifest':{},'duplicates':{},'disk_mapping':{}}
    for item in catalog.values():
        expected['dirs'].update(item['dirs'])
        for key in ('manifest','duplicates','disk_mapping'):expected[key].update(item[key])
    result=wua_copy_blocks(archives,catalog,expected,out,progress) if direct else wua_pack(merged,out,progress,expected,allow_unchanged=True)
    if any(result[key]!=expected[key] for key in ('titles','dirs','manifest')) or result.get('duplicates',{})!=expected['duplicates']:
        out.unlink(missing_ok=True);raise ValueError('WUA 통합 데이터 검증 불일치')
    return result

XDELTA_PAYLOAD=''
XDELTA_ZIP_SHA256='d48f7651d86b78fdca397057b46601f89131f37219675df736db70af44ec3379'

@contextmanager
def xdelta_engine():
    if XDELTA_PAYLOAD:
        data=base64.b64decode(XDELTA_PAYLOAD,validate=True)
        if hashlib.sha256(data).hexdigest()!=XDELTA_ZIP_SHA256:raise ValueError('내장 Xdelta 무결성 오류')
        with zipfile.ZipFile(io.BytesIO(data)) as z, tempfile.TemporaryDirectory(prefix='GameArchiveXdelta-') as temp:
            members=[x for x in z.infolist() if not x.is_dir() and PurePosixPath(x.filename).name.lower()=='xdelta3.exe']
            if len(members)!=1:raise ValueError('내장 Xdelta 실행 파일 오류')
            exe=Path(temp)/'xdelta3.exe';exe.write_bytes(z.read(members[0]))
            yield str(exe)
    else:
        exe=Path(__file__).parent/'xdelta3.exe'; cmd=str(exe) if exe.is_file() else shutil.which('xdelta3')
        if not cmd:raise ValueError('개발 환경에 Xdelta가 없습니다. 공식 Windows 릴리스에는 내장되어 있습니다.')
        yield cmd


# BPS1: byuu's public-domain Beat Patch System specification.
# Stream the source and target in bounded chunks; validate all three CRC32s.
def bps_apply(source,patch,out,progress=None):
    import struct
    source,patch,out=map(Path,(source,patch,out))
    limit=128*1024**3;chunk_size=1024*1024
    created=False
    try:
        with patch.open('rb') as p,source.open('rb') as s:
            size=os.fstat(p.fileno()).st_size
            if size<19 or p.read(4)!=b'BPS1':raise ValueError('BPS 헤더 오류')
            end=size-12;p.seek(end)
            source_crc,target_crc,patch_crc=struct.unpack('<III',p.read(12))
            def crc_prefix(stream,length,stage):
                stream.seek(0);crc=0;done=0;last=0
                report_progress(progress,stage,0,length)
                while done<length:
                    data=stream.read(min(chunk_size,length-done))
                    if not data:raise ValueError('BPS 검사 중 파일이 잘렸습니다.')
                    crc=zlib.crc32(data,crc);done+=len(data)
                    if time.monotonic()-last>=0.25:
                        report_progress(progress,stage,done,length);last=time.monotonic()
                report_progress(progress,stage,length,length)
                return crc&0xffffffff
            if crc_prefix(p,size-4,'BPS 패치 CRC32 검사')!=patch_crc:raise ValueError('BPS 패치 CRC32 불일치')
            p.seek(4)
            def read(n):
                if n<0 or n>end-p.tell():raise ValueError('BPS 명령 또는 메타데이터 잘림')
                data=p.read(n)
                if len(data)!=n:raise ValueError('BPS 데이터 잘림')
                return data
            def number():
                value=0;shift=1
                for _ in range(10):
                    byte=read(1)[0];value+=(byte&127)*shift
                    if value>0xffffffffffffffff:raise ValueError('BPS 정수 범위 초과')
                    if byte&128:return value
                    shift<<=7;value+=shift
                raise ValueError('BPS 가변 정수 오류')
            def signed():
                value=number()
                return -(value>>1) if value&1 else value>>1
            source_size,target_size,metadata_size=number(),number(),number()
            if source_size!=os.fstat(s.fileno()).st_size:raise ValueError('BPS 원본 크기 불일치')
            if target_size>limit:raise ValueError('BPS 결과 크기 제한 초과')
            if metadata_size>end-p.tell():raise ValueError('BPS 메타데이터 잘림')
            p.seek(metadata_size,1)
            if crc_prefix(s,source_size,'BPS 원본 CRC32 검사')!=source_crc:raise ValueError('BPS 원본 CRC32 불일치: 패치에 맞는 원본 ROM을 선택하세요.')
            if shutil.disk_usage(out.parent).free<target_size:raise ValueError('BPS 결과 저장 공간 부족')
            pos=0;source_rel=0;target_rel=0;crc=0;last=0
            with out.open('x+b') as target:
                created=True
                def emit(data):
                    nonlocal pos,crc,last
                    target.seek(pos);target.write(data);pos+=len(data)
                    crc=zlib.crc32(data,crc)
                    if time.monotonic()-last>=0.25:
                        report_progress(progress,'BPS 패치 적용',pos,target_size);last=time.monotonic()
                def source_copy(offset,length):
                    if offset<0 or offset+length>source_size:raise ValueError('BPS 원본 참조 범위 오류')
                    s.seek(offset)
                    while length:
                        n=min(length,chunk_size);data=s.read(n)
                        if len(data)!=n:raise ValueError('BPS 원본 데이터 잘림')
                        emit(data);length-=n
                report_progress(progress,'BPS 패치 적용',0,target_size)
                while p.tell()<end:
                    command=number();action=command&3;length=(command>>2)+1
                    if length>target_size-pos:raise ValueError('BPS 결과 범위 초과')
                    if action==0:source_copy(pos,length)
                    elif action==1:
                        while length:
                            n=min(length,chunk_size);emit(read(n));length-=n
                    elif action==2:
                        source_rel+=signed();source_copy(source_rel,length);source_rel+=length
                    else:
                        target_rel+=signed()
                        if not 0<=target_rel<pos:raise ValueError('BPS 결과 참조 범위 오류')
                        # TargetCopy may overlap its own output, repeating bytes.
                        while length:
                            n=min(length,chunk_size);distance=pos-target_rel
                            available=min(n,distance)
                            target.seek(target_rel);seed=target.read(available)
                            if len(seed)!=available:raise ValueError('BPS 결과 데이터 잘림')
                            data=seed if available==n else (seed*((n+available-1)//available))[:n]
                            emit(data);target_rel+=n;length-=n
                if pos!=target_size or p.tell()!=end:raise ValueError('BPS 결과 크기 또는 명령 길이 불일치')
                if crc&0xffffffff!=target_crc:raise ValueError('BPS 결과 CRC32 불일치')
                report_progress(progress,'BPS 패치 적용',target_size,target_size)
    except Exception:
        if created:out.unlink(missing_ok=True)
        raise

def patch_file(source,patch,out,expected='',progress=None):
    source,patch,out=map(Path,(source,patch,out)); expected=expected_hashes(expected)
    if out.exists():raise FileExistsError(str(out))
    try:
        if patch.suffix.lower()=='.ips':
            raw=patch.read_bytes()
            if not raw.startswith(b'PATCH'):raise ValueError('IPS 헤더 오류')
            shutil.copyfile(source,out); i=5
            with out.open('r+b') as f:
                while True:
                    if i+3>len(raw):raise ValueError('IPS EOF 누락')
                    if raw[i:i+3]==b'EOF':
                        i+=3
                        if len(raw)-i==3:f.truncate(int.from_bytes(raw[i:i+3],'big'))
                        elif len(raw)!=i:raise ValueError('IPS 꼬리 데이터 오류')
                        break
                    offset=int.from_bytes(raw[i:i+3],'big');i+=3
                    if i+2>len(raw):raise ValueError('IPS 레코드 오류')
                    size=int.from_bytes(raw[i:i+2],'big');i+=2
                    if size:
                        data=raw[i:i+size];i+=size
                        if len(data)!=size:raise ValueError('IPS 레코드 잘림')
                    else:
                        if i+3>len(raw):raise ValueError('IPS RLE 오류')
                        data=raw[i+2:i+3]*int.from_bytes(raw[i:i+2],'big');i+=3
                    f.seek(offset);f.write(data)
        elif patch.suffix.lower()=='.bps':
            bps_apply(source,patch,out,progress)
        elif patch.suffix.lower() in ('.xdelta','.xdelta3','.vcdiff'):
            with xdelta_engine() as cmd:
                env=os.environ.copy();env.pop('XDELTA',None)
                p=subprocess.run([cmd,'-d','-D','-R','-s',str(source),str(patch),str(out)],capture_output=True,timeout=1800,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env=env)
            if p.returncode:raise ValueError('Xdelta 적용 실패: '+p.stderr.decode(errors='replace')[-500:])
        else:raise ValueError('IPS/BPS/Xdelta만 지원합니다.')
        actual=file_hashes(out)
        check_hashes(actual,expected)
        return actual['md5']
    except Exception:out.unlink(missing_ok=True);raise

# 3DS file-overlay patch support. Only plaintext user-supplied NCCH is accepted.
# Build-time payloads are kept in core.py for compatibility with existing update allowlists.
CTR_TOOL_PAYLOADS={}
CTR_TOOL_HASHES={}
CTR_SOURCE_SUFFIXES={'.3ds','.cci','.cia','.cxi'}
CTR_PATCH_ROOTS={'romfs':'romfs','extractedromfs':'romfs','exefs':'exefs','extractedexefs':'exefs'}
CTR_PATCH_LIMIT=8*1024**3
CTR_PATCH_COUNT=100000

def ctr_u(data,offset,length=4,order='little'):
    return int.from_bytes(data[offset:offset+length],order)

def ctr_align(n,unit=64):
    return (n+unit-1)//unit*unit

def ctr_read(path,offset,length):
    with Path(path).open('rb') as f:
        f.seek(offset); data=f.read(length)
    if len(data)!=length:raise ValueError('3DS 컨테이너 데이터가 잘렸습니다.')
    return data

def ctr_copy_range(src,dst,offset,length):
    if offset<0 or length<=0 or offset+length>Path(src).stat().st_size:raise ValueError('3DS 파티션 범위 오류')
    with Path(src).open('rb') as f,Path(dst).open('xb') as out:
        f.seek(offset);remaining=length
        while remaining:
            b=f.read(min(remaining,4*1024*1024))
            if not b:raise ValueError('3DS 파티션 누락')
            out.write(b);remaining-=len(b)

def ctr_ncch_header(path,offset=0,limit=None,plaintext=True):
    h=ctr_read(path,offset,0x200)
    if h[0x100:0x104]!=b'NCCH' or h[0x18e]>4:raise ValueError('지원하지 않는 NCCH 형식입니다.')
    unit=512<<h[0x18e];length=ctr_u(h,0x104)*unit
    if length<0x200 or length>(limit if limit is not None else Path(path).stat().st_size-offset):raise ValueError('잘못된 NCCH 크기')
    if plaintext and not h[0x18f]&4:raise ValueError('복호화된 3DS/CIA/CXI 원본만 지원합니다. 암호화된 NCCH입니다.')
    # Check section ranges before passing the file to a native utility.
    for pos in (0x190,0x198,0x1a0,0x1b0):
        start=ctr_u(h,pos)*unit;size=ctr_u(h,pos+4)*unit
        if size and (start<0x200 or start+size>length):raise ValueError('잘못된 NCCH 내부 영역')
    if ctr_u(h,0x180) not in (0,0x400) or ctr_u(h,0x180) and length<0xa00:raise ValueError('지원하지 않는 ExHeader 크기')
    return h,length

def ctr_ncsd_parts(path,plaintext=True):
    h=ctr_read(path,0,0x200)
    if h[0x100:0x104]!=b'NCSD' or h[0x18e]>4:raise ValueError('잘못된 3DS 카드 이미지')
    unit=512<<h[0x18e];parts={};spans=[];total=Path(path).stat().st_size
    for i in range(8):
        offset=ctr_u(h,0x120+8*i)*unit;length=ctr_u(h,0x124+8*i)*unit
        if not length:continue
        if offset<0x4000 or offset+length>total or any(offset<e and offset+length>s for s,e in spans):raise ValueError('잘못된 NCSD 파티션 범위')
        spans.append((offset,offset+length))
        # Only the game partition is modified; other partitions are preserved byte-for-byte.
        ctr_ncch_header(path,offset,length,plaintext=(plaintext and i==0));parts[i]=(offset,length)
    if 0 not in parts:raise ValueError('본편 파티션이 없습니다.')
    return parts

def ctr_cia_parts(path,update=False,metadata_only=False,dlc=False):
    h=ctr_read(path,0,0x2020)
    if ctr_u(h,0)!=0x2020:raise ValueError('지원하지 않는 CIA 헤더')
    cert,ticket,tmd_size=(ctr_u(h,p) for p in (8,12,16))
    tmd_offset=ctr_align(ctr_align(ctr_align(0x2020)+cert)+ticket)
    if not 0x140<=tmd_size<=16*1024*1024:raise ValueError('잘못된 CIA TMD 크기')
    tmd=ctr_read(path,tmd_offset,tmd_size)
    sig=ctr_u(tmd,0,4,'big');body={0x10000:0x240,0x10001:0x140,0x10002:0x80,0x10003:0x240,0x10004:0x140,0x10005:0x80}.get(sig)
    if body is None or body+0x9c4>len(tmd):raise ValueError('지원하지 않는 CIA TMD')
    count=ctr_u(tmd,body+0x9e,2,'big')
    if not 1<=count<=4096 or body+0x9c4+count*0x30>len(tmd):raise ValueError('지원하지 않는 CIA 콘텐츠 수')
    offset=ctr_align(tmd_offset+tmd_size);start=offset;end=Path(path).stat().st_size;parts={};records={}
    title=ctr_u(tmd,body+0x4c,8,'big')
    if title>>32!=(0x0004008c if dlc else 0x0004000e if update else 0x00040000):raise ValueError('선택한 탭과 CIA Title ID 종류가 일치하지 않습니다.')
    for i in range(count):
        r=body+0x9c4+i*0x30
        cid=ctr_u(tmd,r,4,'big');idx=ctr_u(tmd,r+4,2,'big');flags=ctr_u(tmd,r+6,2,'big');size=ctr_u(tmd,r+8,8,'big')
        if not h[0x20+idx//8]&(0x80>>(idx%8)):
            if dlc:continue
            raise ValueError('일부 콘텐츠가 빠진 CIA입니다.')
        if flags&1 and not metadata_only:raise ValueError('복호화된 CIA만 지원합니다. 암호화된 콘텐츠입니다.')
        if idx in parts or size<=0 or offset+size>end:raise ValueError('잘못된 CIA 콘텐츠 범위')
        if not metadata_only:ctr_ncch_header(path,offset,size,plaintext=True)
        records[idx]=(offset,size,flags,tmd[r+16:r+48],tmd_offset+r)
        parts[idx]=(offset,size,cid);offset=ctr_align(offset+size)
    if not parts or (not dlc and 0 not in parts):raise ValueError('CIA 필수 콘텐츠가 없습니다.')
    if metadata_only:return title,ctr_u(tmd,body+0x9c,2,'big'),records
    if not dlc:
        main=ctr_read(path,parts[0][0],0x200)
        if ctr_u(main,0x118,8)!=title:raise ValueError('CIA와 본편의 Title ID 불일치')
    return parts,ctr_u(tmd,body+0x9c,2,'big')

def ctr_patch_path(name):
    # Windows-safe relative names; reject links, streams, traversal and ambiguous names.
    name=name.replace('\\','/')
    if name.startswith('/') or re.match(r'^[A-Za-z]:',name):raise ValueError('패치에 절대 경로가 있습니다.')
    p=PurePosixPath(name)
    if not p.parts or any(x in ('.','..') or x.endswith((' ','.')) or re.search(r'[<>:"|?*\x00-\x1f]',x) or re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?',x,re.I) for x in p.parts):raise ValueError('패치에 안전하지 않은 파일 경로가 있습니다.')
    return p

def ctr_unpack_patch(paths,root,workspace):
    root=Path(root).resolve();workspace=Path(workspace);workspace.mkdir()
    files=[];size=0
    for p in paths:
        p=Path(p)
        if not inside(p,root) or p.is_symlink() or not p.is_file():raise ValueError('잘못된 패치 파일')
        if p.suffix.lower() in ('.rar','.7z'):raise ValueError('RAR/7z 패치는 먼저 압축을 풀어 폴더로 등록하세요.')
        if p.suffix.lower()=='.zip':
            with zipfile.ZipFile(p) as z:
                seen=set()
                for info in z.infolist():
                    if info.is_dir():continue
                    rel=ctr_patch_path(info.filename);key=str(rel).casefold()
                    if key in seen or (info.external_attr>>16)&0o170000==0o120000 or info.flag_bits&1:raise ValueError('중복 경로, 링크 또는 암호화된 ZIP 파일')
                    seen.add(key);size+=info.file_size
                    if size>CTR_PATCH_LIMIT or len(files)>=CTR_PATCH_COUNT:raise ValueError('패치 압축 해제 한도 초과')
                    dest=workspace/str(len(files))/Path(*rel.parts).name;dest.parent.mkdir()
                    with z.open(info) as src,dest.open('xb') as out:shutil.copyfileobj(src,out,1024*1024)
                    files.append((rel,dest))
        else:
            size+=p.stat().st_size
            if size>CTR_PATCH_LIMIT or len(files)>=CTR_PATCH_COUNT:raise ValueError('패치 파일 한도 초과')
            files.append((ctr_patch_path(p.relative_to(root).as_posix()),p))
    return files

def ctr_overlay_plan(entries,title_id):
    plan={};roots={};seen=set();expected=f'{title_id:016x}'
    for rel,p in entries:
        parts=rel.parts;lower=[x.casefold() for x in parts];matches=[i for i,x in enumerate(lower[:-1]) if x in CTR_PATCH_ROOTS]
        if matches:
            i=matches[0];role=CTR_PATCH_ROOTS[lower[i]];prefix=tuple(lower[:i]);tail=parts[i+1:]
            ids=[x for x in prefix if re.fullmatch('[0-9a-f]{16}',x)]
            if ids and any(x!=expected for x in ids):raise ValueError('패치 Title ID가 원본과 다릅니다.')
            roots.setdefault(role,set()).add(prefix)
            if role=='exefs' and len(tail)!=1:raise ValueError('ExeFS는 단일 파일 계층만 지원합니다.')
            name=tail[0] if role=='exefs' else None
            if role=='exefs' and name.casefold() in ('.code','code.bin'):tail=('code.bin',)
            key=(role,tuple(tail))
        elif lower[-1] in ('decryptedexheader.bin','exheader.bin','exh.bin','code.bin'):
            ids=[x for x in lower[:-1] if re.fullmatch('[0-9a-f]{16}',x)]
            if ids and any(x!=expected for x in ids):raise ValueError('패치 Title ID가 원본과 다릅니다.')
            key=('exefs',('code.bin',)) if lower[-1]=='code.bin' else ('exheader',('exheader.bin',))
        elif lower[-1] in ('code.ips','code.bps','romfs.bin','exefs.bin'):
            raise ValueError('내부 코드 IPS/BPS 또는 전체 RomFS/ExeFS 이미지는 이 방식에서 지원하지 않습니다.')
        else:continue
        folded=(key[0],tuple(x.casefold() for x in key[1]))
        if folded in seen:raise ValueError('패치 내부 대상 경로 중복')
        seen.add(folded);plan[key]=p
    if any(len(x)>1 for x in roots.values()):raise ValueError('여러 패치 버전이 섞여 있습니다. 하나의 버전만 등록하세요.')
    if not plan:raise ValueError('romfs/ExtractedRomFS, exefs/ExtractedExeFS 또는 code.bin 패치 파일을 찾지 못했습니다.')
    return plan

@contextmanager
def ctr_tools():
    if not CTR_TOOL_PAYLOADS:raise ValueError('개발용 소스에는 3DS 엔진이 없습니다. 공식 릴리스를 사용하세요.')
    with tempfile.TemporaryDirectory(prefix='GameArchiveCTR-') as t:
        result={}
        for name in ('3dstool','makerom'):
            data=base64.b64decode(CTR_TOOL_PAYLOADS[name],validate=True)
            if hashlib.sha256(data).hexdigest()!=CTR_TOOL_HASHES[name]:raise ValueError('내장 3DS 엔진 무결성 오류')
            folder=Path(t)/name;folder.mkdir()
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                candidates=[x for x in z.infolist() if not x.is_dir() and PurePosixPath(x.filename.replace('\\','/')).name.lower()==name+'.exe']
                if len(candidates)!=1:raise ValueError('내장 3DS 도구 실행 파일 오류')
                exe=folder/(name+'.exe');exe.write_bytes(z.read(candidates[0]))
                # Only companion DLLs next to the selected executable.
                base=PurePosixPath(candidates[0].filename.replace('\\','/')).parent
                for info in z.infolist():
                    p=PurePosixPath(info.filename.replace('\\','/'))
                    if p.parent==base and p.suffix.lower()=='.dll' and not info.is_dir():
                        dest=folder/p.name
                        if dest.exists():raise ValueError('중복 DLL')
                        dest.write_bytes(z.read(info))
            if name=='3dstool':(folder/'ignore_3dstool.txt').write_text('',encoding='utf-8')
            result[name]=str(exe)
        yield result

def ctr_run(exe,args,work,outputs=()):
    p=subprocess.run([str(exe),*map(str,args)],cwd=str(work),capture_output=True,timeout=3600,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    log=(p.stdout+p.stderr).decode(errors='replace')
    if p.returncode or re.search(r'(^|\n)\s*ERROR:',log,re.I) or any(not Path(f).exists() or (Path(f).is_file() and not Path(f).stat().st_size) for f in outputs):
        raise ValueError('3DS 처리 실패: '+log[-1300:])

def ctr_rebuild(source,patches,patch_root,out,expected='',output_kind=None,update=None):
    source,out=Path(source).resolve(),Path(out).resolve()
    expected=expected_hashes(expected)
    if out.exists():raise FileExistsError(str(out))
    if source.suffix.lower() not in CTR_SOURCE_SUFFIXES:raise ValueError('3DS/CIA/CXI 원본을 선택하세요.')
    # Only full local plaintext game backups; no key search or decryption.
    fmt=source.suffix.lower();kind=output_kind or ('cia' if fmt=='.cia' else '3ds' if fmt in ('.3ds','.cci') else 'cxi')
    if kind not in ('3ds','cia','cxi') or kind=='3ds' and fmt not in ('.3ds','.cci') or out.suffix.lower()!=('.'+kind):raise ValueError('지원하지 않는 출력 형식')
    with tempfile.TemporaryDirectory(prefix='GameArchive3DSPatch-') as tmp, ctr_tools() as engines:
        w=Path(tmp);tool=engines['3dstool'];parts={};ids={};version=0
        if fmt in ('.3ds','.cci'):
            specs=ctr_ncsd_parts(source)
            for i,(off,n) in specs.items():
                parts[i]=w/f'part{i}.bin';ctr_copy_range(source,parts[i],off,n)
            header=w/'ncsd.bin';ctr_copy_range(source,header,0,0x4000)
        elif fmt=='.cia':
            specs,version=ctr_cia_parts(source)
            for i,(off,n,cid) in specs.items():
                parts[i]=w/f'part{i}.bin';ids[i]=cid;ctr_copy_range(source,parts[i],off,n)
        else:
            parts[0]=w/'part0.bin';shutil.copy2(source,parts[0])
        orig=parts[0];ncch,_=ctr_ncch_header(orig);title=ctr_u(ncch,0x118,8)
        if title>>32!=0x00040000:raise ValueError('본편 게임 NCCH만 지원합니다. 업데이트/DLC/시스템 파일은 제외됩니다.')
        if update is not None:
            update_title,version=ctr_update_info(update)
            if update_title!=(title | (0xe<<32)):raise ValueError('업데이트와 원본의 Title ID가 일치하지 않습니다.')
            plan={}
        else:
            entries=ctr_unpack_patch(patches,patch_root,w/'patch');plan=ctr_overlay_plan(entries,title)
        # Validate executable filesystem entry names before native extraction.
        unit=512<<ncch[0x18e]
        if ctr_u(ncch,0x1a4):
            eh=ctr_read(orig,ctr_u(ncch,0x1a0)*unit,0x200)
            for i in range(8):
                name=eh[16*i:16*i+8].split(b'\0',1)[0]
                if name and not re.fullmatch(rb'[A-Za-z0-9_.-]{1,8}',name):raise ValueError('지원하지 않는 ExeFS 항목 이름')
        ch=w/'ncch.bin';sections={'--header':ch}
        for flag,name,field in [('--exh','exh.bin',0x180),('--logo','logo.bin',0x19c),('--plain','plain.bin',0x194),('--exefs','exefs.bin',0x1a4),('--romfs','romfs.bin',0x1b4)]:
            if ctr_u(ncch,field):sections[flag]=w/name
        if '--exh' not in sections or '--exefs' not in sections:raise ValueError('본편 실행 영역이 없는 NCCH')
        args=[a for kv in sections.items() for a in (kv[0],kv[1].name)]
        ctr_run(tool,['-xvtf','cxi',orig.name,*args],w,sections.values())
        romdir=w/'romfs';exedir=w/'exefs';exeh=w/'exefsheader.bin'
        has_rom=any(k[0]=='romfs' for k in plan);has_exe=any(k[0]=='exefs' for k in plan);code_patch=('exefs',('code.bin',)) in plan
        if has_rom:
            if '--romfs' not in sections:raise ValueError('원본에 RomFS가 없습니다.')
            romdir.mkdir();ctr_run(tool,['-xvtf','romfs','romfs.bin','--romfs-dir',romdir.name],w,[romdir])
        if has_exe:
            exedir.mkdir();ctr_run(tool,['-xvtf','exefs','exefs.bin','--header',exeh.name,'--exefs-dir',exedir.name],w,[exedir,exeh])
        if update is not None:
            ctr_merge_update(update,title,w,tool,sections)
            extras,_=ctr_cia_parts(update,update=True)
            for i,(off,n,cid) in extras.items():
                if i==0:continue
                if i not in (1,2) and kind=='3ds':raise ValueError('이 업데이트의 추가 콘텐츠는 CIA 출력으로 보존해야 합니다.')
                if kind=='cxi':raise ValueError('추가 콘텐츠가 있는 업데이트는 CIA 또는 3DS로 생성하세요.')
                h,_=ctr_ncch_header(update,off,n)
                if ctr_u(h,0x180) or h[0x18d]&2:raise ValueError('별도 실행 콘텐츠의 자동 병합은 지원하지 않습니다.')
                p=w/f'updated_part{i}.bin';ctr_copy_range(update,p,off,n);parts[i]=p;ids.setdefault(i,cid)
            args=[a for kv in sections.items() for a in (kv[0],kv[1].name)]
        old_exh=(w/'exh.bin').read_bytes();new_exh=bytearray(old_exh)
        if len(old_exh)!=0x800:raise ValueError('지원하지 않는 원본 ExHeader')
        for (role,tail),p in plan.items():
            if role=='exheader':
                new_exh=bytearray(p.read_bytes())
                if len(new_exh)!=0x800 or new_exh[0x200:0x208]!=old_exh[0x200:0x208]:raise ValueError('ExHeader 크기 또는 프로그램 ID 불일치')
                continue
            base=romdir if role=='romfs' else exedir;dst=base.joinpath(*tail)
            if not inside(dst,base) or dst.is_symlink():raise ValueError('잘못된 패치 대상')
            if role=='exefs' and not dst.is_file():raise ValueError('원본에 없는 ExeFS 항목: '+dst.name)
            dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
        if code_patch:
            # Conventional extracted/Luma code.bin replacements contain uncompressed code.
            new_exh[0xd]&=0xfe
        elif (new_exh[0xd]^old_exh[0xd])&1:raise ValueError('코드 없이 ExHeader 압축 설정을 바꿀 수 없습니다.')
        (w/'exh.bin').write_bytes(new_exh)
        if has_rom:
            (w/'romfs.bin').unlink();ctr_run(tool,['-cvtf','romfs','romfs.bin','--romfs-dir',romdir.name],w,[w/'romfs.bin'])
        if has_exe:
            (w/'exefs.bin').unlink();ctr_run(tool,['-cvtf','exefs','exefs.bin','--header',exeh.name,'--exefs-dir',exedir.name],w,[w/'exefs.bin'])
        rebuilt=w/'rebuilt.cxi';ctr_run(tool,['-cvtf','cxi',rebuilt.name,*args,'--not-encrypt'],w,[rebuilt])
        rebuilt_h,_=ctr_ncch_header(rebuilt)
        if ctr_u(rebuilt_h,0x118,8)!=title:raise ValueError('재구성 Title ID 불일치')
        if update is not None:
            for flag,offset in (('--exh',0),('--exefs',0),('--romfs',0)):
                if flag not in sections:continue
                verify=w/('merged_'+sections[flag].name)
                ctr_run(tool,['-xvtf','cxi',rebuilt.name,flag,verify.name],w,[verify])
                if digest(verify)!=digest(sections[flag]):raise ValueError('업데이트 재구성 영역 검증 실패: '+flag)
        # Re-extract changed sections and compare actual overlay bytes; a tool exit code alone is insufficient.
        checked=w/'check';checked.mkdir()
        if has_rom:
            ctr_run(tool,['-xvtf','cxi',rebuilt.name,'--romfs','verify_romfs.bin'],w,[w/'verify_romfs.bin'])
            (checked/'romfs').mkdir();ctr_run(tool,['-xvtf','romfs','verify_romfs.bin','--romfs-dir',str(checked/'romfs')],w,[checked/'romfs'])
        if has_exe:
            ctr_run(tool,['-xvtf','cxi',rebuilt.name,'--exefs','verify_exefs.bin'],w,[w/'verify_exefs.bin'])
            (checked/'exefs').mkdir();ctr_run(tool,['-xvtf','exefs','verify_exefs.bin','--exefs-dir',str(checked/'exefs')],w,[checked/'exefs'])
        for (role,tail),p in plan.items():
            if role=='exheader':continue
            target=(checked/role).joinpath(*tail)
            if not target.is_file() or digest(target)!=digest(p):raise ValueError('재구성 파일 내용 검증 실패: '+str(target.name))
        parts[0]=rebuilt
        result=w/('result.'+kind)
        if kind=='cxi':shutil.copy2(rebuilt,result)
        elif kind=='3ds':
            indexes=[i for i in sorted(parts)]
            # 3dstool rebuilds the NCSD table and retains each untouched partition.
            ctr_run(tool,['-cvt'+''.join(str(i) for i in indexes)+'f','cci',*[parts[i].name for i in indexes],result.name,'--header',header.name,'--not-pad'],w,[result])
            actual=ctr_ncsd_parts(result)
            if set(actual)!=set(parts):raise ValueError('재구성 파티션 누락')
            for i,(off,n) in actual.items():
                # Compare the real NCCH bytes (container padding may differ).
                _,size=ctr_ncch_header(parts[i],plaintext=(i==0))
                verify=w/f'verify_part{i}.bin';ctr_copy_range(result,verify,off,size)
                if digest(verify)!=digest_prefix(parts[i],size):raise ValueError('파티션 검증 실패')
        else:
            # CIA packages include main, manual and Download Play; card update partitions are not installable game content.
            chosen=[i for i in sorted(parts) if fmt=='.cia' or i in (0,1,2) or i in ids]
            if len(chosen)>64:raise ValueError('재구성 가능한 CIA 콘텐츠 수를 초과했습니다.')
            for i in chosen:
                _,actual_size=ctr_ncch_header(parts[i],plaintext=True)
                if parts[i].stat().st_size!=actual_size:
                    with parts[i].open('r+b') as f:f.truncate(actual_size)
            # Rebuilt local NCCH does not have its original valid publisher signature.
            # Explicitly use the upstream homebrew/test container option; no user key material.
            ctr_pack_cia(engines['makerom'],w,result,{i:parts[i] for i in chosen},{i:ids.get(i,i) for i in chosen},version)
        hashes=file_hashes(result);check_hashes(hashes,expected)
        # Only publish a fully validated result; caller imports it into the archive.
        try:
            with result.open('rb') as src,out.open('xb') as dst:shutil.copyfileobj(src,dst,4*1024*1024)
        except Exception:
            out.unlink(missing_ok=True);raise
        return hashes

def ctr_pack_cia(makerom,work,result,parts,ids,version):
    # makerom v0.19.0's ImportNcchContent reads contentPath[i] using a dense
    # ordinal instead of content.index[i]. Feed consecutive temporary slots,
    # then restore the original indexes, TMD and ticket rights if necessary.
    work,result=Path(work),Path(result)
    indexes=sorted(parts)
    if not indexes or indexes[0]!=0 or len(indexes)>64 or any(not 0<=i<=65535 for i in indexes) or not 0<=version<=65535:
        raise ValueError('지원하지 않는 CIA 콘텐츠 번호 또는 버전')
    if set(ids)!=set(parts) or len(set(ids.values()))!=len(ids):
        raise ValueError('CIA 콘텐츠 ID 누락 또는 충돌')
    dense={j:parts[i] for j,i in enumerate(indexes)}
    dense_ids={j:ids[i] for j,i in enumerate(indexes)}
    sparse=indexes!=list(range(len(indexes)))
    packed=work/'packed_dense.cia' if sparse else result
    cmd=['-f','cia','-target','t','-ignoresign','-o',packed.name,'-ver',str(version)]
    for j,p in dense.items():
        # Absolute Windows paths have a drive-letter colon. Use relative paths
        # and stage only when the native tool needs NCCH padding removed.
        p=Path(p);_,size=ctr_ncch_header(p)
        if p.stat().st_size!=size:
            stage=work/f'pack_content_{j}.bin';ctr_copy_range(p,stage,0,size);p=stage
        rel=os.path.relpath(p,work)
        cmd+=['-content',f'{rel}:{j}:0x{dense_ids[j]:08x}']
    ctr_run(makerom,cmd,work,[packed])
    # The pinned Windows makerom binary can silently drop version bits.
    # Verify every generated payload against the expected content before
    # correcting the unsigned local TMD/ticket version fields.
    _,native_version=ctr_cia_parts(packed)
    ctr_verify_rebuilt_cia(packed,dense,native_version,dense_ids)
    ctr_fix_local_cia_version(packed,native_version,version)
    ctr_verify_rebuilt_cia(packed,dense,version,dense_ids)
    if sparse:
        ctr_restore_cia_indexes(packed,result,indexes,version)
        ctr_verify_rebuilt_cia(result,parts,version,ids)

def ctr_fix_local_cia_version(path,native_version,version):
    # Only called on freshly generated, payload-verified plaintext output.
    # Never modify the source game or claim the changed metadata is signed.
    if not 0<=version<=65535:raise ValueError('CIA 버전 범위 오류')
    h=ctr_read(path,0,0x2020);tikoff=ctr_align(ctr_align(0x2020)+ctr_u(h,8));tmdoff=ctr_align(tikoff+ctr_u(h,12))
    tik=bytearray(ctr_read(path,tikoff,ctr_u(h,12)));tmd=bytearray(ctr_read(path,tmdoff,ctr_u(h,16)))
    if len(tik)<0x2a4 or len(tmd)<0x140+0x9c4 or ctr_u(tik,0,4,'big')!=0x10004 or ctr_u(tmd,0,4,'big')!=0x10004:
        raise ValueError('지원하지 않는 재조립 CIA 버전 메타데이터')
    if ctr_u(tmd,0x18c,8,'big')!=ctr_u(tik,0x1dc,8,'big'):
        raise ValueError('CIA 생성 티켓과 TMD Title ID 불일치')
    if ctr_u(tmd,0x1dc,2,'big')!=native_version:
        raise ValueError('CIA 생성 TMD 버전 불일치')
    if native_version==version and ctr_u(tik,0x1e6,2,'big')==version:return
    encoded=version.to_bytes(2,'big')
    tik[0x1e6:0x1e8]=encoded;tmd[0x1dc:0x1de]=encoded
    tik[4:0x140]=bytes(0x13c);tmd[4:0x140]=bytes(0x13c)
    with Path(path).open('r+b') as f:
        f.seek(tikoff);f.write(tik);f.seek(tmdoff);f.write(tmd)
    _,verified=ctr_cia_parts(path)
    if verified!=version or ctr_u(ctr_read(path,tikoff,ctr_u(h,12)),0x1e6,2,'big')!=version:
        raise ValueError(f'CIA 버전 보정 검증 실패: 필요 {version}, 생성 {verified}')

def ctr_restore_cia_indexes(source,result,indexes,version):
    # Rebuild metadata only for a verified, plaintext, locally generated CIA.
    # This is not an authentic Nintendo-signed ticket/TMD.
    source,result=Path(source),Path(result)
    parts,v=ctr_cia_parts(source);title,_,records=ctr_cia_parts(source,metadata_only=True)
    if v!=version or sorted(parts)!=list(range(len(indexes))) or sorted(set(indexes))!=indexes or indexes[0]!=0:
        raise ValueError('CIA 임시 콘텐츠 번호 또는 버전 불일치')
    h=bytearray(ctr_read(source,0,0x2020));certoff=ctr_align(0x2020);certsize=ctr_u(h,8)
    tikoff=ctr_align(certoff+certsize);tiksize=ctr_u(h,12);tmdoff=ctr_align(tikoff+tiksize);tmdsize=ctr_u(h,16)
    tik=bytearray(ctr_read(source,tikoff,tiksize));tmd=bytearray(ctr_read(source,tmdoff,tmdsize))
    if ctr_u(tik,0,4,'big')!=0x10004 or ctr_u(tmd,0,4,'big')!=0x10004 or len(tik)<0x2a4+40:
        raise ValueError('지원하지 않는 재조립 CIA 티켓 형식')
    if ctr_u(tik,0x1dc,8,'big')!=title or ctr_u(tik,0x1e6,2,'big')!=version:
        raise ValueError('CIA 임시 티켓 Title ID 또는 버전 불일치')
    # Ticket content-rights sections group 1024 consecutive indexes.
    groups={}
    for i in indexes:
        level=i//1024*1024;bitmap=groups.setdefault(level,bytearray(128))
        bitmap[(i%1024)//8]|=1<<(i%8)
    segments=b''.join(level.to_bytes(4,'big')+bitmap for level,bitmap in sorted(groups.items()))
    size=len(segments)
    rights=b''.join(x.to_bytes(4,'big') for x in (0x00010014,40+size,0x14,0x00010014,0,40,len(groups),132,size,0x00030000))
    tik=tik[:0x2a4]+rights+segments
    tik[4:0x140]=bytes(0x13c)
    # TMD record order remains the dense packing order; restore only index fields.
    h[0x20:0x2020]=bytes(0x2000)
    for j,i in enumerate(indexes):
        off=0x140+0x9c4+j*0x30
        if ctr_u(tmd,off+4,2,'big')!=j:raise ValueError('CIA TMD 레코드 순서 불일치')
        tmd[off+4:off+6]=i.to_bytes(2,'big')
        h[0x20+i//8]|=0x80>>(i%8)
    h[12:16]=len(tik).to_bytes(4,'little')
    contentoff=ctr_align(tmdoff+tmdsize);metasize=ctr_u(h,20);contentsize=ctr_u(h,24,8)
    metaoff=ctr_align(contentoff+contentsize)
    if contentoff+contentsize>source.stat().st_size or metasize and metaoff+metasize>source.stat().st_size:
        raise ValueError('CIA 임시 콘텐츠 범위 불일치')
    def pad(dst):
        dst.write(bytes(ctr_align(dst.tell())-dst.tell()))
    def copy(src,dst,off,size):
        src.seek(off)
        while size:
            b=src.read(min(size,4*1024*1024))
            if not b:raise ValueError('CIA 임시 파일 누락')
            dst.write(b);size-=len(b)
    try:
        with source.open('rb') as src,result.open('xb') as dst:
            dst.write(h);pad(dst);copy(src,dst,certoff,certsize);pad(dst);dst.write(tik);pad(dst);dst.write(tmd);pad(dst)
            copy(src,dst,contentoff,contentsize)
            if metasize:pad(dst);copy(src,dst,metaoff,metasize)
        ctr_rehash_tmd(result)
    except BaseException:
        result.unlink(missing_ok=True);raise

def ctr_verify_rebuilt_cia(result,parts,version,ids=None):
    actual,v=ctr_cia_parts(result)
    title,_,records=ctr_cia_parts(result,metadata_only=True)
    if set(actual)!=set(parts):raise ValueError(f'CIA 콘텐츠 번호 검증 실패: 필요 {sorted(parts)}, 생성 {sorted(actual)}')
    if v!=version:raise ValueError(f'CIA 버전 검증 실패: 필요 {version}, 생성 {v}')
    if ids is not None and any(cid!=ids[i] for i,(_,_,cid) in actual.items()):raise ValueError('CIA 콘텐츠 ID 검증 실패')
    for i,(off,n,cid) in actual.items():
        src=parts[i];expected,size=ctr_ncch_header(src);observed,actual_size=ctr_ncch_header(result,off,n)
        if n!=size or actual_size!=size:raise ValueError(f'CIA 콘텐츠 {i} 길이 검증 실패')
        actual_hash=ctr_range_hash(result,off,n)
        if actual_hash!=records[i][3]:raise ValueError(f'CIA 콘텐츠 {i} TMD SHA-256 검증 실패')
        if actual_hash.hex()==digest_prefix(src,size):continue
        # makerom ImportNcchContent rewrites only Program ID and RSA signature of
        # additional plaintext CFA when its Program ID differs from NCCH0.
        if i==0 or expected[0x18d]&3!=1 or observed[0x18d]&3!=1 or expected[0x118:0x120]==observed[0x118:0x120] or ctr_u(observed,0x118,8)!=title:
            raise ValueError(f'CIA 콘텐츠 {i} 검증 실패 (예상하지 않은 변경)')
        if expected[0x100:0x118]!=observed[0x100:0x118] or expected[0x120:0x200]!=observed[0x120:0x200]:
            raise ValueError(f'CIA 콘텐츠 {i} 헤더 검증 실패')
        if ctr_range_hash(src,0x200,size-0x200)!=ctr_range_hash(result,off+0x200,size-0x200):
            raise ValueError(f'CIA 콘텐츠 {i} 실제 데이터 검증 실패')

def digest_prefix(path,length):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        while length:
            b=f.read(min(length,4*1024*1024))
            if not b:raise ValueError('파티션이 잘렸습니다.')
            h.update(b);length-=len(b)
    return h.hexdigest()


# Wii RVZ conversion. Fetch only the pinned official Dolphin distribution on demand,
# keeping the release ZIP small and compatible with older update size limits.
DOLPHIN_URL='https://dl.dolphin-emu.org/releases/2512/dolphin-2512-x64.7z'
DOLPHIN_SHA256='315a78b30fd9723923634efd426b0ad68d4ec61a4ad579847507f91e2fa12f91'
DOLPHIN_LIMIT=64*1024**2

def rvz_header(src,platform=None):
    src=Path(src)
    with src.open('rb') as f:
        h=f.read(0x48)
        if len(h)!=0x48 or h[:4]!=b'RVZ\x01' or hashlib.sha1(h[:0x34]).digest()!=h[0x34:]:raise ValueError('유효한 RVZ 헤더가 아닙니다.')
        n=int.from_bytes(h[0xc:0x10],'big')
        if not 0x90<=n<=4096:raise ValueError('지원하지 않는 RVZ 헤더 크기')
        h2=f.read(n)
    size=int.from_bytes(h[0x24:0x2c],'big')
    if int.from_bytes(h[0x2c:0x34],'big')!=src.stat().st_size or len(h2)!=n or hashlib.sha1(h2).digest()!=h[0x10:0x24]:raise ValueError('손상된 RVZ 파일입니다.')
    disc=h2[0x10:0x90]
    wii=disc[0x18:0x1c]==b'\x5d\x1c\x9e\xa3'
    gc=disc[0x1c:0x20]==b'\xc2\x33\x9f\x3d'
    if not (wii or gc) or (platform=='WII' and not wii) or (platform=='GC' and not gc):raise ValueError('RVZ 디스크 기종이 선택한 기종과 일치하지 않습니다.')
    if not 0x80<=size<=16*1024**3:raise ValueError('지원하지 않는 ISO 크기')
    return size,disc

@contextmanager
def no_dolphin():
    yield None

def dolphin_archive(data,progress=None):
    cache=Path(data)/'Tools'/'Dolphin-2512';cache.mkdir(parents=True,exist_ok=True)
    archive=cache/'dolphin-2512-x64.7z'
    if archive.is_file() and digest(archive,progress=progress,stage='DolphinTool 캐시 검증')==DOLPHIN_SHA256:return archive
    fd,name=tempfile.mkstemp(prefix='download-',suffix='.7z',dir=cache);os.close(fd);temp=Path(name)
    try:
        req=urllib.request.Request(DOLPHIN_URL,headers={'User-Agent':'GameArchive/0.6.1'})
        total=0;last=0
        report_progress(progress,'DolphinTool 다운로드 중')
        with urllib.request.urlopen(req,timeout=60) as response,temp.open('wb') as out:
            try:expected_size=int(response.headers.get('Content-Length') or 0)
            except ValueError:expected_size=0
            while True:
                chunk=response.read(1024*1024)
                if not chunk:break
                total+=len(chunk)
                if total>DOLPHIN_LIMIT:raise ValueError('Dolphin 다운로드 크기 제한 초과')
                out.write(chunk)
                now=time.monotonic()
                if now-last>=0.25:
                    report_progress(progress,'DolphinTool 다운로드 중',total,expected_size);last=now
            report_progress(progress,'DolphinTool 다운로드 중',total,expected_size)
        if digest(temp,progress=progress,stage='DolphinTool 다운로드 검증')!=DOLPHIN_SHA256:raise ValueError('Dolphin 다운로드 SHA-256 불일치')
        os.replace(temp,archive);return archive
    finally:temp.unlink(missing_ok=True)

@contextmanager
def dolphin_tool(data,progress=None):
    if os.name!='nt':raise ValueError('자동 RVZ 변환은 Windows x64에서 지원합니다.')
    archive=dolphin_archive(data,progress)
    report_progress(progress,'DolphinTool 압축 해제 중')
    with tempfile.TemporaryDirectory(prefix='GameArchiveDolphin-') as tmp:
        folder=Path(tmp)
        extract_dolphin_archive(archive,folder)
        tools=list(folder.rglob('DolphinTool.exe'))
        if len(tools)!=1 or not inside(tools[0],folder):raise ValueError('DolphinTool을 찾을 수 없습니다.')
        yield tools[0]

def rvz_to_iso(tool,source,dest,info=None,progress=None,stage='RVZ → ISO 변환'):
    source,dest=Path(source).resolve(),Path(dest).resolve()
    if dest.exists() or dest==source:raise FileExistsError(str(dest))
    size,header=info or rvz_header(source)
    try:
        with tempfile.TemporaryDirectory(prefix='GameArchiveDolphinUser-') as user:
            # DolphinTool writes the ISO sequentially. Observe bytes on disk, not an invented timer.
            # A temp log avoids blocking on a full stdout/stderr pipe.
            report_progress(progress,stage,0,size)
            with tempfile.TemporaryFile() as log:
                with subprocess.Popen([str(tool),'convert','-i',str(source),'-o',str(dest),'-f','iso','-u',user],cwd=str(Path(tool).parent),stdout=log,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0)) as p:
                    started=time.monotonic()
                    try:
                        while p.poll() is None:
                            if time.monotonic()-started>7200:raise TimeoutError('RVZ 변환 제한 시간 초과')
                            try:written=dest.stat().st_size
                            except FileNotFoundError:written=0
                            # Reserve completion until process exit and validation.
                            report_progress(progress,stage,min(written,max(0,size-1)),size)
                            time.sleep(0.25)
                    except BaseException:
                        p.kill();p.wait();raise
                    if p.returncode or not dest.is_file():
                        log.seek(max(0,log.seek(0,os.SEEK_END)-4096))
                        raise ValueError('RVZ → ISO 변환 실패: '+log.read().decode(errors='replace')[-800:])
        with dest.open('rb') as f:actual=f.read(0x80)
        if dest.stat().st_size!=size or actual!=header:raise ValueError('변환된 ISO의 크기 또는 디스크 헤더가 원본 RVZ와 다릅니다.')
        report_progress(progress,stage,size,size)
    except Exception:
        dest.unlink(missing_ok=True);raise


def ctr_update_info(path):
    parts,version=ctr_cia_parts(path,update=True)
    if 0 not in parts:raise ValueError('업데이트 본편 콘텐츠가 없습니다.')
    h,_=ctr_ncch_header(path,parts[0][0],parts[0][1])
    if not ctr_u(h,0x180) or not ctr_u(h,0x1a4):raise ValueError('실행 영역이 없는 업데이트는 지원하지 않습니다.')
    return ctr_u(h,0x118,8),version

def ctr_exefs_entries(path):
    path=Path(path);h=ctr_read(path,0,0x200);result={}
    for i in range(10):
        name=h[i*16:i*16+8].split(b'\0',1)[0]
        if not name:continue
        if not re.fullmatch(rb'[A-Za-z0-9_.-]{1,8}',name) or name in result:raise ValueError('잘못된 ExeFS 이름')
        start=ctr_u(h,i*16+8)+0x200;n=ctr_u(h,i*16+12)
        if not n or start+n>path.stat().st_size:raise ValueError('잘못된 ExeFS 범위')
        data=ctr_read(path,start,n)
        if hashlib.sha256(data).digest()!=h[0x1e0-i*32:0x200-i*32]:raise ValueError('ExeFS 해시 불일치')
        result[name]=data
    return result

def ctr_write_exefs(path,entries):
    if len(entries)>10:raise ValueError('ExeFS 항목 수 초과')
    h=bytearray(0x200);pos=0
    with Path(path).open('wb') as f:
        f.write(h)
        for i,(name,data) in enumerate(entries.items()):
            h[i*16:i*16+len(name)]=name
            h[i*16+8:i*16+12]=pos.to_bytes(4,'little')
            h[i*16+12:i*16+16]=len(data).to_bytes(4,'little')
            h[0x1e0-i*32:0x200-i*32]=hashlib.sha256(data).digest()
            f.write(data);pad=(-len(data))%512;f.write(b'\0'*pad);pos+=len(data)+pad
        f.seek(0);f.write(h)

def ctr_merge_update(update,title,w,tool,sections):
    specs,_=ctr_cia_parts(update,update=True);off,n,_=specs[0]
    upd=w/'update.cxi';ctr_copy_range(update,upd,off,n)
    h,_=ctr_ncch_header(upd)
    if ctr_u(h,0x118,8)!=(title | (0xe<<32)):raise ValueError('업데이트 Title ID 불일치')
    update_sections={'--exh':w/'update_exh.bin','--exefs':w/'update_exefs.bin'}
    if ctr_u(h,0x1b4):update_sections['--romfs']=w/'update_romfs.bin'
    args=[a for kv in update_sections.items() for a in (kv[0],kv[1].name)]
    ctr_run(tool,['-xvtf','cxi',upd.name,*args],w,update_sections.values())
    exh=update_sections['--exh'].read_bytes()
    if len(exh)!=0x800 or ctr_u(exh,0x200,8)!=title:raise ValueError('업데이트 ExHeader의 본편 Program ID 불일치')
    entries=ctr_exefs_entries(sections['--exefs']);patch=ctr_exefs_entries(update_sections['--exefs'])
    # The update code and ExHeader must be from the same revision. Preserve compressed bytes.
    if b'.code' not in patch:raise ValueError('실행 코드가 없는 업데이트는 현재 지원하지 않습니다.')
    entries.update(patch);ctr_write_exefs(sections['--exefs'],entries)
    sections['--exh'].write_bytes(exh)
    if '--romfs' in update_sections:
        base=w/'merged_romfs';overlay=w/'update_romfs';base.mkdir();overlay.mkdir()
        if '--romfs' in sections:ctr_run(tool,['-xvtf','romfs',sections['--romfs'].name,'--romfs-dir',base.name],w,[base])
        ctr_run(tool,['-xvtf','romfs',update_sections['--romfs'].name,'--romfs-dir',overlay.name],w,[overlay])
        for p in regular_files(overlay):
            dst=base/p.relative_to(overlay)
            if not inside(dst,base):raise ValueError('잘못된 업데이트 내부 경로')
            dst.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(p,dst)
        target=sections.setdefault('--romfs',w/'romfs.bin')
        target.unlink(missing_ok=True)
        ctr_run(tool,['-cvtf','romfs',target.name,'--romfs-dir',base.name],w,[target])


def extract_dolphin_archive(archive,folder):
    try:import py7zr
    except ImportError:raise ValueError('7z 압축 해제 모듈이 누락되었습니다. 프로그램을 종료하고 다시 실행하세요.')
    try:
        with py7zr.SevenZipFile(archive,'r') as z:
            for name in z.getnames():
                ctr_patch_path(name)
            z.extractall(path=folder)
    except Exception as e:raise ValueError('공식 Dolphin 7z 압축 해제 실패: '+str(e)) from e


# Encrypted update support. Only user-provided AES keys; never stored or transmitted.
def ctr_cia_metadata(path,update=False,dlc=False):
    title,version,records=ctr_cia_parts(path,update=update,metadata_only=True,dlc=dlc)
    modes=set()
    for idx,(off,n,flags,_,_) in records.items():
        if flags&1:
            if n%16:raise ValueError('암호화 콘텐츠 길이 오류')
            modes.add('cia')
        else:
            h,_=ctr_ncch_header(path,off,n,plaintext=False)
            if idx==0 and not dlc and ctr_u(h,0x118,8)!=title:raise ValueError('CIA와 본편의 Title ID 불일치')
            if idx==0 and update and (not ctr_u(h,0x180) or not ctr_u(h,0x1a4)):raise ValueError('실행 영역이 없는 업데이트입니다.')
            if not h[0x18f]&4:modes.add('ncch')
    return title,version,'cia' if 'cia' in modes else 'ncch' if modes else 'plain'

def ctr_update_metadata(path):
    return ctr_cia_metadata(path,update=True)

def ctr_base_mode(path):
    p=Path(path);ext=p.suffix.lower()
    if ext=='.cia':return ctr_cia_metadata(p)[2]
    if ext in ('.3ds','.cci'):
        off,n=ctr_ncsd_parts(p,False)[0]
        h,_=ctr_ncch_header(p,off,n,plaintext=False)
    elif ext=='.cxi':h,_=ctr_ncch_header(p,plaintext=False)
    else:raise ValueError('지원하지 않는 3DS 원본 형식')
    return 'plain' if h[0x18f]&4 else 'ncch'

def ctr_partition_keys(keys,index):
    keys=keys or {};return {**keys,**keys.get('parts',{}).get(str(index),{})}

def ctr_key(value,label):
    if isinstance(value,bytes) and len(value)==16:return value
    if isinstance(value,str) and re.fullmatch('[a-fA-F0-9]{32}',value.strip()):return bytes.fromhex(value.strip())
    raise ValueError(label+' : 32자리 16진수 AES 키를 입력하세요.')

def ctr_title_key(path,title,keys):
    from Crypto.Cipher import AES
    if 'boot9' in keys:
        engine=ctr_local_engine(keys)
        h=ctr_read(path,0,0x2020);off=ctr_align(ctr_align(0x2020)+ctr_u(h,8));n=ctr_u(h,12)
        if not 0x2ac<=n<=1024*1024:raise ValueError('지원하지 않는 CIA 티켓')
        ticket=ctr_read(path,off,n)
        if ctr_u(ticket,0x1dc,8,'big')!=title:raise ValueError('CIA 티켓 Title ID 불일치')
        try:
            from pyctr.crypto import Keyslot
            engine.load_from_ticket(ticket);return engine.key_normal[Keyslot.DecryptedTitlekey]
        except Exception:raise ValueError('로컬 복호화 자료로 CIA 티켓을 처리할 수 없습니다.') from None
    if keys.get('title'):return ctr_key(keys['title'],'Title Key')
    common=ctr_key(keys.get('common'),'Common Normal Key')
    h=ctr_read(path,0,0x2020);off=ctr_align(ctr_align(0x2020)+ctr_u(h,8));n=ctr_u(h,12)
    if not 0x80<=n<=1024*1024:raise ValueError('지원하지 않는 CIA 티켓')
    ticket=ctr_read(path,off,n);body={0x10000:0x240,0x10001:0x140,0x10002:0x80,0x10003:0x240,0x10004:0x140,0x10005:0x80}.get(ctr_u(ticket,0,4,'big'))
    if body is None or body+0xb2>len(ticket) or ctr_u(ticket,body+0x9c,8,'big')!=title:raise ValueError('CIA 티켓 Title ID 오류')
    return AES.new(common,AES.MODE_CBC,title.to_bytes(8,'big')+b'\0'*8).decrypt(ticket[body+0x7f:body+0x8f])

def ctr_ncch_counter(h,section,offset):
    version=ctr_u(h,0x112,2)
    if version in (0,2):return int.from_bytes(h[0x108:0x110][::-1]+bytes([section])+b'\0'*7,'big')
    if version==1:return int.from_bytes(h[0x108:0x110]+b'\0'*4+offset.to_bytes(4,'big'),'big')
    raise ValueError('지원하지 않는 NCCH 암호화 버전')

def ctr_transform_range(f,offset,n,key,counter,skip=0):
    from Crypto.Cipher import AES
    if not n:return
    cipher=AES.new(key,AES.MODE_CTR,nonce=b'',initial_value=counter+skip//16)
    if skip%16:cipher.encrypt(b'\0'*(skip%16))
    f.seek(offset)
    while n:
        data=f.read(min(n,4*1024*1024))
        if not data:raise ValueError('NCCH 암호화 영역이 잘렸습니다.')
        f.seek(-len(data),1);f.write(cipher.decrypt(data));n-=len(data)

def ctr_range_hash(path,offset,n):
    h=hashlib.sha256()
    with Path(path).open('rb') as f:
        f.seek(offset)
        while n:
            b=f.read(min(n,4*1024*1024))
            if not b:raise ValueError('해시 검사 영역 누락')
            h.update(b);n-=len(b)
    return h.digest()

def ctr_decrypt_ncch(path,off,n,keys):
    h,length=ctr_ncch_header(path,off,n,plaintext=False)
    if h[0x18f]&4:return
    if 'boot9' in keys:keys=ctr_local_ncch_keys(path,off,keys)
    primary=ctr_key(keys.get('primary'),'NCCH Primary Normal Key')
    secondary=ctr_key(keys.get('secondary'),'NCCH Secondary Normal Key') if h[0x18b] or h[0x18f]&0x20 else primary
    if h[0x18f]&1:secondary=primary
    unit=512<<h[0x18e];exh=ctr_u(h,0x180);exofs=ctr_u(h,0x1a0)*unit;exsize=ctr_u(h,0x1a4)*unit;romofs=ctr_u(h,0x1b0)*unit;romsize=ctr_u(h,0x1b4)*unit
    if (exh not in (0,0x400) or (exsize and (exsize<512 or exofs<(0xa00 if exh else 0x200))) or not (exh or exsize or romsize)):raise ValueError('지원하지 않는 암호화 NCCH 영역')
    if romsize and (romofs<(0xa00 if exh else 0x200) or exsize and romofs<exofs+exsize and exofs<romofs+romsize):raise ValueError('NCCH 영역 중복')
    with Path(path).open('r+b') as f:
        if exh:ctr_transform_range(f,off+0x200,0x800,primary,ctr_ncch_counter(h,1,0x200))
        exctr=ctr_ncch_counter(h,2,exofs)
        eh=bytes(512);ranges=[]
        if exsize:
            ctr_transform_range(f,off+exofs,512,primary,exctr)
            f.seek(off+exofs);eh=f.read(512)
        for i in range(10):
            name=eh[i*16:i*16+8].split(b'\0',1)[0]
            if not name:continue
            if not re.fullmatch(rb'[A-Za-z0-9_.-]{1,8}',name):raise ValueError('NCCH 키 또는 ExeFS 헤더 오류')
            start=512+ctr_u(eh,i*16+8);size=ctr_u(eh,i*16+12)
            if not size or start+size>exsize or any(start<e and b<start+size for b,e in ranges):raise ValueError('NCCH 키 또는 ExeFS 범위 오류')
            ranges.append((start,start+size))
            key=primary if name in (b'icon',b'banner') else secondary
            ctr_transform_range(f,off+exofs+start,size,key,exctr,start)
        if exsize and not ranges:raise ValueError('ExeFS 항목이 없습니다.')
        # Padding is not content; normalize gaps for the temporary plaintext view.
        last=512
        for start,end in sorted(ranges)+[(exsize,exsize)]:
            if start>last:
                f.seek(off+exofs+last);remain=start-last
                while remain:
                    chunk=min(remain,1024*1024);f.write(b'\0'*chunk);remain-=chunk
            last=end
        if romsize:ctr_transform_range(f,off+romofs,romsize,secondary,ctr_ncch_counter(h,3,romofs))
    if exh and ctr_range_hash(path,off+0x200,exh)!=h[0x160:0x180]:raise ValueError('NCCH Primary Key 검증 실패 (ExHeader)')
    for i in range(10):
        name=eh[i*16:i*16+8].split(b'\0',1)[0]
        if name and ctr_range_hash(path,off+exofs+512+ctr_u(eh,i*16+8),ctr_u(eh,i*16+12))!=eh[0x1e0-i*32:0x200-i*32]:raise ValueError('NCCH ExeFS 키 또는 해시 불일치')
    for start,size,hashsize,expected in [(exofs,exsize,ctr_u(h,0x1a8)*unit,h[0x1c0:0x1e0]),(romofs,romsize,ctr_u(h,0x1b8)*unit,h[0x1e0:0x200])]:
        if size and (not 0<hashsize<=size or ctr_range_hash(path,off+start,hashsize)!=expected):raise ValueError('NCCH 내부 해시 불일치')
    with Path(path).open('r+b') as f:
        f.seek(off+0x18b);f.write(b'\0')
        f.seek(off+0x18f);f.write(bytes([(h[0x18f]&~0x21)|4]))

def ctr_rehash_tmd(path):
    h=ctr_read(path,0,0x2020);start=ctr_align(ctr_align(ctr_align(0x2020)+ctr_u(h,8))+ctr_u(h,12))
    tmd=bytearray(ctr_read(path,start,ctr_u(h,16)))
    body={0x10000:0x240,0x10001:0x140,0x10002:0x80,0x10003:0x240,0x10004:0x140,0x10005:0x80}[ctr_u(tmd,0,4,'big')]
    count=ctr_u(tmd,body+0x9e,2,'big')
    # Rebuild the content-info hash table over all TMD records, including absent DLC.
    tmd[body+0xc4:body+0x9c4]=bytes(0x900)
    pos=body+0xc4;tmd[pos+2:pos+4]=count.to_bytes(2,'big')
    tmd[pos+4:pos+36]=hashlib.sha256(tmd[body+0x9c4:body+0x9c4+count*0x30]).digest()
    tmd[body+0xa4:body+0xc4]=hashlib.sha256(tmd[body+0xc4:body+0x9c4]).digest()
    # Changed metadata is no longer publisher-signed; do not represent it as authentic.
    tmd[4:body]=bytes(body-4)
    with Path(path).open('r+b') as f:f.seek(start);f.write(tmd)

def ctr_prepare_cia(source,dest,keys,progress=None,update=False,dlc=False):
    from Crypto.Cipher import AES
    source,dest=Path(source),Path(dest);keys=keys or {}
    if dest.exists() or source.resolve()==dest.resolve():raise FileExistsError(str(dest))
    title,version,_=ctr_cia_metadata(source,update,dlc)
    _,_,records=ctr_cia_parts(source,update,True,dlc)
    try:
        shutil.copy2(source,dest)
        titlekey=ctr_title_key(source,title,keys) if any(r[2]&1 for r in records.values()) else None
        changed=False
        for idx,(off,n,flags,wanted,record) in records.items():
            if flags&1:
                changed=True;cipher=AES.new(titlekey,AES.MODE_CBC,idx.to_bytes(2,'big')+bytes(14))
                stage=f'CIA 콘텐츠 복호화 ({idx})';report_progress(progress,stage,0,n)
                with dest.open('r+b') as f:
                    f.seek(off);remaining=n;check=hashlib.sha256();last=0
                    while remaining:
                        data=f.read(min(remaining,4*1024*1024))
                        if not data:raise ValueError('CIA 콘텐츠 누락')
                        plain=cipher.decrypt(data);check.update(plain);f.seek(-len(data),1);f.write(plain);remaining-=len(data)
                        now=time.monotonic()
                        if now-last>=0.25:report_progress(progress,stage,n-remaining,n);last=now
                    if check.digest()!=wanted:raise ValueError('CIA 키 불일치 또는 콘텐츠 손상: TMD SHA-256 검증 실패')
                    f.seek(record+6);f.write((flags&~1).to_bytes(2,'big'))
                report_progress(progress,stage,n,n)
            elif ctr_range_hash(dest,off,n)!=wanted:raise ValueError('CIA 콘텐츠 TMD SHA-256 불일치')
            h,_=ctr_ncch_header(dest,off,n,plaintext=False)
            if not h[0x18f]&4:
                changed=True;report_progress(progress,f'NCCH 내부 복호화 및 검증 ({idx})')
                ctr_decrypt_ncch(dest,off,n,ctr_partition_keys(keys,idx))
            with dest.open('r+b') as f:
                f.seek(record+16);f.write(ctr_range_hash(dest,off,n))
        if changed:ctr_rehash_tmd(dest)
        ctr_cia_parts(dest,update=update,dlc=dlc)
        if update:ctr_update_info(dest)
        return title,version
    except BaseException:
        dest.unlink(missing_ok=True);raise

def ctr_prepare_update(source,dest,keys,progress=None):
    return ctr_prepare_cia(source,dest,keys,progress,update=True)

@contextmanager
def ctr_prepared_base(source,keys,work,progress=None,all_parts=False):
    source=Path(source);ext=source.suffix.lower()
    if ext=='.cia':
        if ctr_base_mode(source)=='plain':yield source;return
        dest=Path(work)/'base_plain.cia';ctr_prepare_cia(source,dest,keys,progress);yield dest;return
    if ext in ('.3ds','.cci'):
        specs=ctr_ncsd_parts(source,False)
        targets=[i for i in specs if i==0 or all_parts and i in (1,2)]
        encrypted=[i for i in targets if not ctr_ncch_header(source,*specs[i],plaintext=False)[0][0x18f]&4]
    else:
        specs={0:(0,source.stat().st_size)};encrypted=[0] if ctr_base_mode(source)!='plain' else []
    if not encrypted:yield source;return
    dest=Path(work)/('base_plain'+ext);shutil.copy2(source,dest)
    try:
        for i in encrypted:
            report_progress(progress,f'원본 NCCH 복호화 및 검증 ({i})')
            ctr_decrypt_ncch(dest,*specs[i],ctr_partition_keys(keys,i))
        yield dest
    finally:dest.unlink(missing_ok=True)


# Local automatic key handling: only files already supplied by the user.
# PyCTR is the PC-side crypto library; GodMode9 is not a Windows executable.
def ctr_boot9_bytes(path):
    from pyctr.crypto.engine import BOOT9_PROT_HASH
    p=Path(path)
    if not p.is_file() or p.stat().st_size not in (0x8000,0x10000):
        raise ValueError('Boot9 파일 크기가 올바르지 않습니다. 32 KiB 또는 64 KiB 파일을 선택하세요.')
    with p.open('rb') as f:raw=f.read(0x10001)
    if len(raw) not in (0x8000,0x10000) or hashlib.sha256(raw[-0x8000:]).hexdigest()!=BOOT9_PROT_HASH:
        raise ValueError('Boot9 보호 영역의 SHA-256이 일치하지 않습니다. 올바른 파일을 선택하세요.')
    return raw

def ctr_register_boot9(source,data):
    raw=ctr_boot9_bytes(source)
    folder=Path(data)/'3DSKeys';folder.mkdir(parents=True,exist_ok=True)
    dest=folder/('boot9.bin' if len(raw)==0x10000 else 'boot9_prot.bin')
    if dest.exists() and dest.read_bytes()==raw:return dest
    fd,name=tempfile.mkstemp(prefix='boot9-',suffix='.tmp',dir=folder);os.close(fd);tmp=Path(name)
    try:
        tmp.write_bytes(raw);os.replace(tmp,dest)
    finally:tmp.unlink(missing_ok=True)
    return dest

def ctr_local_material(data):
    from pyctr.util import config_dirs
    dirs=[Path(data)/'3DSKeys',*map(Path,config_dirs)]
    for folder in dirs:
        for name in ('boot9.bin','boot9_prot.bin'):
            p=folder/name
            if p.is_file():
                try:ctr_boot9_bytes(p)
                except (ValueError,OSError):continue
                return p
    return None

def ctr_local_engine(keys):
    import logging
    from pyctr.crypto import CryptoEngine
    # PyCTR debug messages can contain secrets. Never emit them.
    logging.getLogger('pyctr').disabled=True
    for name in ('pyctr.crypto.engine','pyctr.type.ncch','pyctr.crypto.seeddb'):
        logging.getLogger(name).disabled=True
    try:
        boot=Path(keys['boot9'])
        ctr_boot9_bytes(boot)
        return CryptoEngine(boot9=str(boot))
    except Exception:raise ValueError('로컬 boot9 자료를 읽을 수 없습니다. 올바른 본인 소유 파일이 필요합니다.') from None

def ctr_seeddb_entries(path):
    p=Path(path);size=p.stat().st_size
    if size<16 or size>16+32*100000 or (size-16)%32:raise ValueError('seeddb.bin 파일 크기 오류')
    return ctr_seeddb_parse(p.read_bytes())

def ctr_seeddb_parse(raw):
    if len(raw)<16 or len(raw)>16+32*100000 or (len(raw)-16)%32:raise ValueError('seeddb.bin 파일 크기 오류')
    count=ctr_u(raw,0)
    if count!=(len(raw)-16)//32 or not count:raise ValueError('seeddb.bin 항목 수 오류 또는 비어 있는 파일')
    entries={}
    for offset in range(16,len(raw),32):
        tid=ctr_u(raw,offset,8);seed=raw[offset+8:offset+24]
        if not tid or tid in entries and entries[tid]!=seed:raise ValueError('seeddb.bin Title ID 중복 또는 오류')
        entries[tid]=seed
    return entries

def ctr_register_seeddb(source,data,required_title=None):
    entries=ctr_seeddb_entries(source)
    if required_title is not None and required_title not in entries:
        raise ValueError(f'선택한 seeddb.bin에 필요한 Title ID {required_title:016X} 항목이 없습니다. 같은 파일을 다시 등록해도 해결되지 않습니다.')
    folder=Path(data)/'3DSKeys';folder.mkdir(parents=True,exist_ok=True)
    dest=folder/'seeddb.bin';merged={}
    if dest.is_file():merged=ctr_seeddb_entries(dest)
    merged.update(entries)
    raw=len(merged).to_bytes(4,'little')+bytes(12)+b''.join(tid.to_bytes(8,'little')+seed+bytes(8) for tid,seed in sorted(merged.items()))
    fd,name=tempfile.mkstemp(prefix='seeddb-',suffix='.tmp',dir=folder);os.close(fd);tmp=Path(name)
    try:tmp.write_bytes(raw);os.replace(tmp,dest)
    finally:tmp.unlink(missing_ok=True)
    return len(merged)

def ctr_builtin_seeddb():
    raw=base64.b64decode(CTR_PUBLIC_SEEDDB_B64,validate=True)
    if hashlib.sha256(raw).hexdigest()!=CTR_PUBLIC_SEEDDB_SHA256:raise ValueError('내장 seeddb 무결성 오류')
    return ctr_seeddb_parse(raw)

def ctr_seed_for_header(h,keys):
    if not h[0x18f]&0x20:return None
    from pyctr.util import config_dirs
    tid=ctr_u(h,0x118,8);candidates=[]
    if keys.get('seeddb'):candidates.append(Path(keys['seeddb']))
    candidates.append(Path(keys['boot9']).with_name('seeddb.bin'))
    candidates.extend(Path(p)/'seeddb.bin' for p in config_dirs)
    wrong=False;invalid=False;registered=set();found_db=False
    for p in dict.fromkeys(candidates):
        if not p.is_file():continue
        found_db=True
        try:entries=ctr_seeddb_entries(p)
        except (ValueError,OSError):invalid=True;continue
        registered.update(entries)
        seed=entries.get(tid)
        if seed is None:continue
        if hashlib.sha256(seed+h[0x118:0x120]).digest()[:4]==h[0x114:0x118]:return seed
        wrong=True
    # Local entries are preferred; the bundled public snapshot is a verified fallback.
    entries=ctr_builtin_seeddb();registered.update(entries);found_db=found_db or bool(entries)
    seed=entries.get(tid)
    if seed is not None:
        if hashlib.sha256(seed+h[0x118:0x120]).digest()[:4]==h[0x114:0x118]:return seed
        wrong=True
    reason='게임의 seed 검증값 불일치' if wrong else 'seeddb.bin 파일 형식 오류' if invalid and not registered else '해당 게임의 seed 누락' if found_db else 'seeddb.bin 미등록'
    detail=f'내장 및 등록된 데이터베이스에서 확인한 고유 Title ID: {len(registered)}개. 해당 게임의 올바른 seed가 포함된 다른 파일이 필요합니다. 같은 파일을 다시 등록해도 해결되지 않습니다.' if found_db else '본인 기기의 seeddb.bin을 등록하세요.'
    raise ValueError(f'SEEDDB 필요: {reason} (Title ID {tid:016X}).\n{detail}\n설정 → 3DS seeddb 등록에서 파일을 확인할 수 있습니다.')

def ctr_local_ncch_keys(path,off,keys):
    from pyctr.type.ncch import NCCHReader,NCCHSeedError
    from pyctr.crypto import Keyslot
    from pyctr.crypto.seeddb import MissingSeedError
    h,_=ctr_ncch_header(path,off,plaintext=False)
    seed=ctr_seed_for_header(h,keys)
    engine=ctr_local_engine(keys)
    try:
        with Path(path).open('rb') as f:
            f.seek(off)
            with NCCHReader(f,closefd=False,crypto=engine,seed=seed,load_sections=False) as reader:
                return {'primary':engine.key_normal[reader.main_keyslot],'secondary':engine.key_normal[Keyslot.NCCHExtraKey]}
    except (MissingSeedError,NCCHSeedError):
        raise ValueError(f'SEEDDB 필요: 해당 게임의 seed를 사용할 수 없습니다 (Title ID {ctr_u(h,0x118,8):016X}).') from None
    except Exception as e:
        raise ValueError(f'NCCH 복호화 초기화 실패 ({type(e).__name__}, 암호화 방식 0x{h[0x18b]:02X}, Title ID {ctr_u(h,0x118,8):016X}). Boot9는 인식되었습니다. 오류 화면을 확인하세요.') from None

def ctr_manual_files(root):
    root=Path(root);result={}
    if not root.is_dir() or root.is_symlink():raise ValueError('작업 폴더가 누락되었습니다.')
    for parent,dirs,files in os.walk(root,followlinks=False):
        for name in dirs+files:
            p=Path(parent)/name
            if p.is_symlink() or not inside(p,root) or getattr(p.lstat(),'st_file_attributes',0)&0x400:raise ValueError('작업 폴더에 링크 또는 외부 경로가 있습니다.')
            ctr_patch_path(p.relative_to(root).as_posix())
        for name in files:
            p=Path(parent)/name
            if not p.is_file():raise ValueError('일반 파일만 지원합니다.')
            result[p.relative_to(root).as_posix()]=digest(p)
    return result

def ctr_manual_extract(source,work,progress=None):
    source=Path(source);work=Path(work);private=work/'private';edit=work/'CIA_Unpacked'
    private.mkdir();edit.mkdir()
    specs,version=ctr_cia_parts(source)
    if len(specs)>64:raise ValueError('CIA 콘텐츠 수 제한 초과')
    parts={};ids={}
    for idx,(off,n,cid) in specs.items():
        report_progress(progress,f'CIA 콘텐츠 분해 ({idx})')
        p=private/f'part{idx}.bin';ctr_copy_range(source,p,off,n)
        _,actual=ctr_ncch_header(p)
        if actual!=n:
            with p.open('r+b') as f:f.truncate(actual)
        parts[idx]=p;ids[idx]=cid
    h,_=ctr_ncch_header(parts[0]);title=ctr_u(h,0x118,8)
    sections={'--header':private/'HeaderNCCH0.bin'}
    for flag,name,field in [('--exh','DecryptedExHeader.bin',0x180),('--logo','LogoLZ.bin',0x19c),('--plain','PlainRGN.bin',0x194),('--exefs','DecryptedExeFS.bin',0x1a4),('--romfs','DecryptedRomFS.bin',0x1b4)]:
        if ctr_u(h,field):sections[flag]=private/name
    if '--exh' not in sections or '--exefs' not in sections:raise ValueError('실행 영역이 없는 본편 CIA')
    with ctr_tools() as engines:
        tool=engines['3dstool'];args=[a for flag,p in sections.items() for a in (flag,p.name)]
        ctr_run(tool,['-xvtf','cxi',parts[0].name,*args],private,sections.values())
        entries=ctr_exefs_entries(sections['--exefs'])
        exh=sections['--exh'].read_bytes()
        if len(exh)!=0x800:raise ValueError('지원하지 않는 ExHeader')
        exedir=edit/'ExtractedExeFS';exedir.mkdir()
        report_progress(progress,'ExeFS 분해 중')
        names={b'.code':'code.bin',b'banner':'banner.bin',b'icon':'icon.bin',b'logo':'logo.darc.lz'}
        mapping={k:names.get(k,k.decode('ascii')+'.bin') for k in entries}
        for k,name in mapping.items():
            data=entries[k]
            if k==b'.code' and exh[0xd]&1:
                from pyctr.type.exefs import decompress_code
                data=decompress_code(data)
                if data==entries[k]:raise ValueError('압축된 code.bin을 풀지 못했습니다.')
            (exedir/name).write_bytes(data)
        if '--romfs' in sections:
            rd=edit/'ExtractedRomFS';rd.mkdir();report_progress(progress,'RomFS 분해 중')
            ctr_run(tool,['-xvtf','romfs',sections['--romfs'].name,'--romfs-dir',str(rd)],private,[rd])
        for flag in ('--header','--exh','--logo','--plain'):
            if flag in sections:shutil.copy2(sections[flag],edit/sections[flag].name)
    initial=ctr_manual_files(edit)
    return {'edit':edit,'private':private,'parts':parts,'ids':ids,'version':version,'title':title,'sections':sections,'mapping':mapping,'initial':initial}

def ctr_manual_rebuild(session,out,expected='',progress=None):
    edit=session['edit'];private=session['private'];out=Path(out)
    if out.exists():raise FileExistsError(str(out))
    current=ctr_manual_files(edit);initial=session['initial']
    for name in set(initial)|set(current):
        if initial.get(name)!=current.get(name) and not (name=='DecryptedExHeader.bin' or name.startswith(('ExtractedRomFS/','ExtractedExeFS/'))):raise ValueError('수정할 수 없는 파일: '+name)
    if current==initial:raise ValueError('수정된 파일이 없습니다. 패치 후 다시 확인하세요.')
    with tempfile.TemporaryDirectory(prefix='rebuild-',dir=private) as tmp,ctr_tools() as engines:
        w=Path(tmp);tool=engines['3dstool'];sections={}
        for flag,p in session['sections'].items():
            target=w/p.name;shutil.copy2(p,target);sections[flag]=target
        exedir=edit/'ExtractedExeFS';mapping=session['mapping']
        actual={p.relative_to(exedir).as_posix() for p in regular_files(exedir)}
        if actual!=set(mapping.values()):raise ValueError('ExeFS 파일명/목록은 유지해야 합니다. 파일 내용만 교체하세요.')
        entries={k:(exedir/name).read_bytes() for k,name in mapping.items()}
        if any(not data for data in entries.values()):raise ValueError('빈 ExeFS 파일은 지원하지 않습니다.')
        exh=bytearray((edit/'DecryptedExHeader.bin').read_bytes());original=sections['--exh'].read_bytes()
        if len(exh)!=0x800 or exh[0x200:0x208]!=original[0x200:0x208]:raise ValueError('ExHeader 크기 또는 Program ID 불일치')
        if b'.code' in entries:exh[0xd]&=0xfe
        (sections['--exh']).write_bytes(exh);ctr_write_exefs(sections['--exefs'],entries)
        if '--romfs' in sections:
            rd=edit/'ExtractedRomFS'
            if not rd.is_dir():raise ValueError('ExtractedRomFS 폴더가 누락되었습니다.')
            sections['--romfs'].unlink();report_progress(progress,'RomFS 재조립 중')
            ctr_run(tool,['-cvtf','romfs',sections['--romfs'].name,'--romfs-dir',str(rd)],w,[sections['--romfs']])
        elif (edit/'ExtractedRomFS').exists():raise ValueError('원본에 없는 RomFS 영역은 추가할 수 없습니다.')
        rebuilt=w/'main.cxi';args=[a for flag,p in sections.items() for a in (flag,p.name)]
        report_progress(progress,'NCCH 재조립 및 검증 중')
        ctr_run(tool,['-cvtf','cxi',rebuilt.name,*args,'--not-encrypt'],w,[rebuilt])
        h,_=ctr_ncch_header(rebuilt)
        if ctr_u(h,0x118,8)!=session['title']:raise ValueError('재조립 Title ID 불일치')
        for flag in ('--exh','--exefs','--romfs'):
            if flag not in sections:continue
            verify=w/('verify_'+sections[flag].name)
            ctr_run(tool,['-xvtf','cxi',rebuilt.name,flag,verify.name],w,[verify])
            if digest(verify)!=digest(sections[flag]):raise ValueError('재조립 영역 불일치: '+flag)
            if flag=='--romfs':
                check=w/'verify_romfs';check.mkdir()
                ctr_run(tool,['-xvtf','romfs',verify.name,'--romfs-dir',check.name],w,[check])
                if ctr_manual_files(check)!=ctr_manual_files(edit/'ExtractedRomFS'):raise ValueError('재조립 RomFS 검증 실패')
        parts=dict(session['parts']);parts[0]=rebuilt;version=session['version'];result=w/'result.cia'
        report_progress(progress,'CIA 재조립 중')
        ctr_pack_cia(engines['makerom'],w,result,parts,session['ids'],version)
        hashes=file_hashes(result);check_hashes(hashes,expected_hashes(expected))
        try:
            with result.open('rb') as src,out.open('xb') as dst:shutil.copyfileobj(src,dst,4*1024*1024)
        except Exception:out.unlink(missing_ok=True);raise
        return hashes

# Public seed database snapshot explicitly supplied by the user; identical to upstream Git blob 223e0e9f7b9bac59b25a254d097bc4feb0269231.
# Source: https://github.com/ihaveamac/3DS-rom-tools/blob/master/seeddb/seeddb.bin
# Upstream repository does not specify a license. No personal console dumps are included.
CTR_PUBLIC_SEEDDB_SHA256='ccdcea5e4465194158737462436ec10ae48669dd961902282ac2861e260d03c9'
CTR_PUBLIC_SEEDDB_B64=(
    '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'
)
