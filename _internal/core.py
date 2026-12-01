from legacy import *
from platforms import PLATFORMS, BIOS, OPTIONAL, ALL_REQUIRED
import hashlib, datetime, tempfile, subprocess, json, time, shlex
from contextlib import closing, contextmanager
import zlib, base64, io, zipfile
from pathlib import Path

HASH_LENGTHS={'md5':32,'crc32':8,'sha256':64}
def file_hashes(p):
    md=hashlib.md5(); sha=hashlib.sha256(); crc=0
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):
            md.update(b); sha.update(b); crc=zlib.crc32(b,crc)
    return {'md5':md.hexdigest(),'crc32':f'{crc & 0xffffffff:08x}','sha256':sha.hexdigest()}

def digest(p,method='sha256'):
    method=method.lower()
    if method=='crc32':return file_hashes(p)[method]
    h=hashlib.new(method)
    with Path(p).open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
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

def canonical_name(name,role):
    return slug(name if role=='original' else name+' '+ROLES[role])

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
        needs_upgrade=not {'month','day','date_precision','rom_required'}<=cols or old_rec
        if needs_upgrade and self.db.execute('SELECT 1 FROM nodes LIMIT 1').fetchone():self.backup()
        with self.db:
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
    def children(self,parent=None):
        return self.db.execute("SELECT * FROM nodes WHERE parent IS ? ORDER BY CASE WHEN kind IN ('series','subseries') THEN 0 ELSE 1 END,COALESCE(year,0),month,day,name COLLATE NOCASE",(parent,)).fetchall()
    def bases(self,id):
        return self.db.execute('SELECT n.* FROM related r JOIN nodes n ON n.id=r.base WHERE r.version=? ORDER BY n.name',(id,)).fetchall()
    def family(self,base):
        if self.get(base)['kind']!='game':raise ValueError('추천 및 관련 작품은 원작 기준입니다.')
        return [self.get(base),*self.db.execute('SELECT n.* FROM related r JOIN nodes n ON n.id=r.version WHERE r.base=? ORDER BY year,month,day,name',(base,)).fetchall()]
    def top_series(self,id):
        row=self.get(id)
        while row['parent']:row=self.get(row['parent'])
        return row['id']
    def link_candidates(self,id):
        row=self.get(id); base=row['kind']=='game'
        linked={r['id'] for r in (self.family(id) if base else self.bases(id))}
        return [r for r in self.all() if r['kind']==('version' if base else 'game') and r['id'] not in linked and self.top_series(r['id'])==self.top_series(id)]
    def link(self,base,version):
        if self.get(base)['kind']!='game' or self.get(version)['kind']!='version':raise ValueError('원작과 관련 버전만 연결할 수 있습니다.')
        if self.top_series(base)!=self.top_series(version):raise ValueError('같은 최상위 시리즈의 작품만 연결할 수 있습니다.')
        with self.db:self.db.execute('INSERT OR IGNORE INTO related VALUES(?,?)',(base,version))
    def unlink(self,base,version):
        r=self.get(version)
        if r['parent']==base:
            others=[x['id'] for x in self.bases(version) if x['id']!=base]
            if not others:raise ValueError('마지막 원작 연결은 제거할 수 없습니다.')
            self.move(version,others[0])
        with self.db:
            self.db.execute('DELETE FROM related WHERE base=? AND version=?',(base,version))
            self.db.execute('DELETE FROM recommendations WHERE base=? AND version=?',(base,version))
    def recommendations(self,base):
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
        self.set_recommendations(base,self.recommendations(base)|{version})
    def is_recommended(self,id):
        return bool(self.db.execute('SELECT 1 FROM recommendations WHERE version=?',(id,)).fetchone())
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
    def create(self,*a,**kw):
        id=super().create(*a,**kw)
        if self.get(id)['kind'] in GAME_KINDS: self.update(id,rom_required=self.get(id)['platform']!='PC')
        if self.get(id)['kind']=='version':self.link(self.get(id)['parent'],id)
        return id
    def update(self,id,**values):
        old=self.get(id); precision=values.pop('date_precision',3 if 'day' in values else 2 if 'month' in values else old['date_precision']); month=values.pop('month',old['month']); day=values.pop('day',old['day']); rec=values.pop('recommended',None); required=bool(values.pop('rom_required',old['rom_required'])) and values.get('platform',old['platform'])!='PC'
        if old['kind'] in GAME_KINDS:datetime.date(values.get('year',old['year']),month,day)
        super().update(id,**values)
        with self.db:self.db.execute('UPDATE nodes SET month=?,day=?,date_precision=?,rom_required=? WHERE id=?',(month,day,precision,int(required),id))
        row=self.get(id)
        if rec and row['kind'] in GAME_KINDS:self.recommend(row['parent'] if row['kind']=='version' else id,id)
        if row['kind'] in GAME_KINDS and any(old[k]!=row[k] for k in ('year','month','day')):
            for b in self.bundles(id):
                for p in self.bundle_files(b): stamp(p,row['year'],row['month'],row['day'])
        # Rename only managed, canonical flat files; retain special layouts and arbitrary names.
        if row['kind'] in GAME_KINDS and old['name']!=row['name']:
            for b in self.bundles(id):
                self.rename_bundle(b,old['name'],row['name'])
    def rename_bundle(self,b,old,new):
        root=self.bundle_root(b); files=self.bundle_files(b); manifest=json.loads(b['manifest'])
        if len(regular_files(root))!=len(files) or not files or b['role']=='aux' or any(p.parent!=root for p in files) or self.status(b)!=2:return
        if PLATFORMS.get(self.get(b['node'])['platform'],{}).get('keep') or any(p.suffix.lower() in ('.gdi','.mds','.mdf','.toc','.sbi','.zip','.7z','.rar') for p in files):return
        oldbase=canonical_name(old,b['role'])
        if b['role']=='original':
            legacy=slug(old+' '+b['region']+'판')
            if all(p.name.startswith(legacy) for p in files):oldbase=legacy
        newbase=canonical_name(new,b['role'])
        mapping={p.name:newbase+p.name[len(oldbase):] for p in files if p.name.startswith(oldbase)}
        if not mapping or len(mapping)!=len(files) or oldbase==newbase:return
        if any((root/n).exists() and n not in mapping for n in mapping.values()):return
        # Stage a replacement directory and preserve the previous directory until DB commit.
        stage=root.with_name(root.name+'.renaming'); prev=root.with_name(root.name+'.previous')
        if stage.exists() or prev.exists():raise ValueError('이전 이름 변경 작업 폴더가 남아 있습니다.')
        stage.mkdir(); swapped=False
        try:
            for p in files:
                q=stage/mapping[p.name];shutil.copy2(p,q)
                if p.suffix.lower() in ('.cue','.m3u','.m3u8'):
                    names={k.casefold():v for k,v in mapping.items()};pat='|'.join(re.escape(n) for n in sorted(names,key=len,reverse=True));q.write_text(re.sub(pat,lambda m:names[m.group(0).casefold()],read_descriptor(p),flags=re.I),encoding='utf-8')
                stamp(q,*[self.get(b['node'])[k] for k in ('year','month','day')])
            updated={p.name:digest(p) for p in regular_files(stage)}
            root.rename(prev)
            try:stage.rename(root);swapped=True
            except Exception:prev.rename(root);raise
            with self.db:self.db.execute('UPDATE bundles SET manifest=? WHERE id=?',(json.dumps(updated,ensure_ascii=False),b['id']))
        except Exception:
            if swapped:shutil.rmtree(root);prev.rename(root)
            if stage.exists():shutil.rmtree(stage)
            raise
        shutil.rmtree(prev)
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
        if role not in ROLES: raise ValueError('잘못된 탭')
        with self.db:self.db.execute('INSERT OR IGNORE INTO tabs VALUES(?,?)',(id,role))
    def roles(self,id):
        row=self.get(id); roles={x[0] for x in self.db.execute('SELECT role FROM tabs WHERE node=?',(id,))}; roles.add('original')
        # Tabs and registered files, not manually checked localization flags, define the view.
        roles.update(b['role'] for b in self.bundles(id))
        return [r for r in ROLES if r in roles and (r!='original' or row['rom_required'] or self.bundles(id,r))]
    def remove_tab(self,id,role):
        if role not in ('korean','patch','aux'):raise ValueError('기본 탭은 제거할 수 없습니다.')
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
    def bundle_files(self,b):
        root=self.bundle_root(b)
        return [root/k for k in json.loads(b['manifest']) if inside(root/k,root) and (root/k).is_file()]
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
        root=self.bundle_root(b); manifest=json.loads(b['manifest']); files=self.bundle_files(b)
        if not files:return 0
        if len(files)!=len(manifest):return 1
        for p in files:
            try:
                if p.stat().st_size==0 or any(not (q:=relative_ref(p,ref,root)) or not q.is_file() for ref in references(p)):return 1
                if hashcheck and digest(p)!=manifest[p.relative_to(root).as_posix()]:return 1
            except Exception:return 1
        return 2
    def state(self,id):
        row=self.get(id); states={r:[self.status(b) for b in self.bundles(id,r)] for r in ROLES}
        result={r:2 in v for r,v in states.items()}; result['playable']=result['original'] or result['korean']
        official,fan=self.localization(id)
        result['official']=official;result['fan']=fan;result['korean']=official or fan
        result['patch_ready']=result['original'] and result['patch']; return result
    def collect(self,id):
        r=self.get(id); s=self.state(id); existing=bool(any(self.bundle_files(b) for b in self.bundles(id)))
        roles=self.roles(id)
        optional_complete=all((s['fan'] if role=='korean' else s[role]) for role in roles if role in ('korean','patch','aux'))
        localized_complete='patch' not in roles or s['fan']
        return 2 if (not r['rom_required'] or s['playable']) and optional_complete and localized_complete else 1 if existing else 0
    def import_bundle(self,id,role,paths,region='',memo=''):
        row=self.get(id); code=row['platform']; pinfo=PLATFORMS.get(code,{}); plan,warnings=import_plan(paths)
        if code=='PC':raise ValueError('PC는 정보만 등록합니다.')
        # Incomplete descriptor sets are not silently treated as complete.
        if warnings: raise ValueError('연결 파일 누락: '+'; '.join(warnings[:5]))
        if role in ('original','korean') and pinfo.get('ext') and not any(p.suffix.lower().lstrip('.') in pinfo['ext']+['zip','7z','rar'] for p in plan):raise ValueError('해당 기종의 알려진 게임 파일 형식이 아닙니다.')
        if role=='original' and region not in ('일본','북미','유럽','세계','한국'):raise ValueError('지역을 선택하세요.')
        hashes=sorted(digest(src) for src in plan.values())
        for b in self.bundles(id,role):
            stored=self.db.execute('SELECT hashes FROM source_hashes WHERE bundle=?',(b['id'],)).fetchone()
            if self.status(b) == 2 and (hashes==sorted(json.loads(b['manifest']).values()) or (stored and hashes==json.loads(stored[0]))):raise ValueError('이미 등록된 동일 파일 묶음입니다.')
        bid=uuid.uuid4().hex; root=self.role_path(id,role)/bid; root.mkdir(parents=True,exist_ok=False)
        base=canonical_name(row['name'],role)
        # Single files rename except fixed-name systems. Complex sets preserve exact names/paths to avoid broken references.
        mapping={k:Path(base+src.suffix.lower()) if len(plan)==1 and role!='aux' and (role=='patch' or not pinfo.get('keep')) and src.suffix.lower() not in ('.cue','.gdi','.m3u','.m3u8','.ccd') else k for k,src in plan.items()}
        # Flat CUE/M3U/CCD groups can be renamed safely when all internal references are rewritten.
        simple=not pinfo.get('keep') and role in ('original','korean') and len(plan)>1 and all(len(k.parts)==1 for k in plan) and not any(k.suffix.lower() in ('.gdi','.mds','.mdf','.toc','.sbi','.zip','.7z','.rar') for k in plan)
        if simple:
            stems=list(dict.fromkeys(k.stem for k in sorted(plan,key=lambda x:x.name.casefold()) if k.suffix.lower() not in ('.m3u','.m3u8')))
            # Avoid renaming arbitrary folder-based multi-file formats; only known descriptor sets or repeated disk images.
            if any(k.suffix.lower() in ('.cue','.ccd','.m3u','.m3u8') for k in plan) or all(k.suffix.lower() in ('.chd','.iso','.cso','.rvz','.nds','.gba') for k in plan):
                mapping={k:Path(base+(f' ({stems.index(k.stem)+1})' if k.stem in stems and len(stems)>1 else '')+k.suffix.lower()) for k in plan}
                if len({str(x).casefold() for x in mapping.values()})!=len(mapping):mapping={k:k for k in plan}
        try:
            for k,src in plan.items():
                dst=root/mapping[k]; dst.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(src,dst)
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
            manifest={p.relative_to(root).as_posix():digest(p) for p in regular_files(root)}
            with self.db:
                self.db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?,0)',(bid,id,role,region,memo,json.dumps(manifest,ensure_ascii=False))); self.db.execute('INSERT INTO source_hashes VALUES(?,?)',(bid,json.dumps(hashes))); self.db.execute('INSERT OR IGNORE INTO tabs VALUES(?,?)',(id,role))
            return bid
        except Exception: shutil.rmtree(root);raise
    def trash(self,b):
        src=self.bundle_root(b); dst=self.root/'Trash'/b['id']; dst.parent.mkdir(exist_ok=True)
        if src.exists():src.rename(dst)
        with self.db:self.db.execute('UPDATE bundles SET deleted=1 WHERE id=?',(b['id'],))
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
        return next((name for name,md in BIOS.get(code,[]) if md and h==md),None)
    def bios_present(self,code):
        entries=BIOS.get(code,[]); matches={self.bios_match(code,p) for p in self.bios_files(code)}
        verified={n for n,h in entries if h}
        if not entries:return True
        return bool(verified) and (verified<=matches if code in ALL_REQUIRED else bool(verified & matches))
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
        plan,w=import_plan(paths);root=self.bios_root(code);root.mkdir(parents=True,exist_ok=True)
        pending={};existing={p.name.casefold():p for p in self.bios_files(code)};existing_hashes={digest(p) for p in self.bios_files(code)}
        for src in plan.values():
            name=self.bios_match(code,src)
            if not name:raise ValueError(src.name+' : 알려진 BIOS MD5와 일치하지 않습니다. 해시 미등록 BIOS는 구동 관련 파일로 보관하세요.')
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

# CI appends the official upstream ZIP as a base64 constant, preserving the v0.4 update allowlist.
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

def patch_file(source,patch,out,expected=''):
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
        elif patch.suffix.lower() in ('.xdelta','.xdelta3','.vcdiff'):
            with xdelta_engine() as cmd:
                env=os.environ.copy();env.pop('XDELTA',None)
                p=subprocess.run([cmd,'-d','-D','-R','-s',str(source),str(patch),str(out)],capture_output=True,timeout=1800,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0),env=env)
            if p.returncode:raise ValueError('Xdelta 적용 실패: '+p.stderr.decode(errors='replace')[-500:])
        else:raise ValueError('IPS/Xdelta만 지원합니다.')
        actual=file_hashes(out)
        check_hashes(actual,expected)
        return actual['md5']
    except Exception:out.unlink(missing_ok=True);raise
