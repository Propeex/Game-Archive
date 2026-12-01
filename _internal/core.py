from legacy import *
from platforms import PLATFORMS, BIOS, OPTIONAL, ALL_REQUIRED
import hashlib, datetime, tempfile, subprocess, json, time, shlex
from contextlib import closing, contextmanager
import zlib, base64, io, zipfile, urllib.request
from pathlib import Path

HASH_LENGTHS={'md5':32,'crc32':8,'sha256':64}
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

def canonical_name(name,role,region='',updated=False):
    if role=='original':
        base=slug(name+' '+region+'판' if region and region!='한국' else name)
        return base[:62].rstrip()+' 업데이트 적용' if updated else base
    return slug(name if role=='korean' else name+' '+ROLES[role])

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
            self.db.execute('CREATE TABLE IF NOT EXISTS archive_only(bundle TEXT PRIMARY KEY REFERENCES bundles(id) ON DELETE CASCADE)')
            self.db.execute('CREATE TABLE IF NOT EXISTS applied_updates(bundle TEXT PRIMARY KEY REFERENCES bundles(id) ON DELETE CASCADE, title TEXT NOT NULL, version INTEGER NOT NULL)')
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
        if self.get(b['node'])['platform']=='3DS' and b['role']=='patch' and any(p.suffix.lower() not in ('.ips','.xdelta','.xdelta3','.vcdiff','.zip','.rar','.7z') for p in self.bundle_files(b)):return
        root=self.bundle_root(b); files=self.bundle_files(b); manifest=json.loads(b['manifest'])
        if len(regular_files(root))!=len(files) or not files or b['role']=='aux' or any(p.parent!=root for p in files) or self.status(b)!=2:return
        if PLATFORMS.get(self.get(b['node'])['platform'],{}).get('keep') or any(p.suffix.lower() in ('.gdi','.mds','.mdf','.toc','.sbi') for p in files):return
        if len(files)>1 and any(p.suffix.lower() in ('.zip','.7z','.rar') for p in files):return
        updated=self.is_updated(b)
        oldbase=canonical_name(old,b['role'],b['region'],updated)
        candidates=[oldbase]
        if b['role']=='original':candidates.extend([slug(old+' '+b['region']+'판'),slug(old)])
        if b['role']=='korean':candidates.insert(0,slug(old+' 한글판'))
        for candidate in dict.fromkeys(candidates):
            if all(p.name.startswith(candidate) and re.fullmatch(r'(?: \(\d+\))?\.[^/\\]+',p.name[len(candidate):]) for p in files):
                oldbase=candidate;break
        else:return False
        newbase=canonical_name(new,b['role'],b['region'],updated)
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
    def is_updated(self,b):
        return bool(self.db.execute('SELECT 1 FROM applied_updates WHERE bundle=?',(b['id'],)).fetchone())
    def patch_sources(self,id,prefer_updated=True):
        rows=[b for b in self.bundles(id,'original') if self.status(b)==2 and len(json.loads(b['manifest']))==1]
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
        with tempfile.TemporaryDirectory(prefix='GameArchiveUpdateROM-') as t:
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
        with tempfile.TemporaryDirectory(prefix='GameArchiveDLC-') as t:
            out=Path(t)/'dlc.cia'
            title,version=ctr_prepare_cia(src,out,keys,getattr(self,'progress',None),dlc=True)
            return self.import_bundle(id,'dlc',[out],memo=f'복호화 작업용 · {title:016x} · v{version} (서명 미검증)')
    def migrate_rom_names(self):
        # Retry only old canonical names, including trash; never rename arbitrary fixed layouts.
        changed=0;issues=[];backed=False
        for role in ('original','korean'):
            for b in [*self.bundles(role=role),*self.bundles(role=role,deleted=1)]:
                if self.is_updated(b):continue
                row=self.get(b['node']);old=slug(row['name']+' 한글판') if role=='korean' else slug(row['name'])
                new=canonical_name(row['name'],role,b['region'])
                files=self.bundle_files(b)
                if old==new or not any(p.name.startswith(old) and re.fullmatch(r'(?: \(\d+\))?\.[^/\\]+',p.name[len(old):]) for p in files):continue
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
        if role in ('update','dlc') and self.get(id)['platform']!='3DS':raise ValueError('3DS 전용 탭입니다.')
        if role not in ROLES: raise ValueError('잘못된 탭')
        with self.db:self.db.execute('INSERT OR IGNORE INTO tabs VALUES(?,?)',(id,role))
    def roles(self,id):
        row=self.get(id); roles={x[0] for x in self.db.execute('SELECT role FROM tabs WHERE node=?',(id,))}; roles.add('original')
        # Tabs and registered files, not manually checked localization flags, define the view.
        roles.update(b['role'] for b in self.bundles(id))
        return [r for r in ROLES if r in roles and (r!='original' or row['rom_required'] or self.bundles(id,r))]
    def remove_tab(self,id,role):
        if role not in ('korean','patch','aux','update','dlc'):raise ValueError('기본 탭은 제거할 수 없습니다.')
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
    def is_archive_only(self,b):
        return bool(self.db.execute('SELECT 1 FROM archive_only WHERE bundle=?',(b['id'],)).fetchone())
    def set_archive_only(self,b,enabled):
        if b['role']!='patch' or b['deleted']:raise ValueError('한글패치 보관함에서만 변경할 수 있습니다.')
        with self.db:
            if enabled:self.db.execute('INSERT OR IGNORE INTO archive_only VALUES(?)',(b['id'],))
            else:self.db.execute('DELETE FROM archive_only WHERE bundle=?',(b['id'],))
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
        r=self.get(id); s=self.state(id); existing=bool(any(self.bundle_files(b) for b in self.bundles(id)))
        roles=self.roles(id)
        optional_complete=all((s['fan'] if role=='korean' else s[role]) for role in roles if role in ('korean','patch','aux','update','dlc'))
        localized_complete='patch' not in roles or s['fan'] or s['archive_only']
        if 'update' in roles:optional_complete=optional_complete and any(self.is_updated(b) and self.status(b)==2 for b in self.bundles(id,'original'))
        return 2 if (not r['rom_required'] or s['playable']) and optional_complete and localized_complete else 1 if existing else 0
    def import_bundle(self,id,role,paths,region='',memo='',applied_update=None):
        progress=getattr(self,'progress',None)
        report_progress(progress,'파일 확인 중')
        row=self.get(id); code=row['platform']; pinfo=PLATFORMS.get(code,{}); plan,warnings=import_plan(paths)
        if code=='3DS' and role=='patch' and len(paths)==1:
            source=Path(paths[0])
            if source.is_dir() and source.name.casefold() in ('romfs','extractedromfs','exefs','extractedexefs'):
                plan={Path(source.name)/k:v for k,v in plan.items()}
        if code=='PC':raise ValueError('PC는 정보만 등록합니다.')
        if role=='dlc':
            if code!='3DS' or len(plan)!=1 or next(iter(plan.values())).suffix.lower()!='.cia':raise ValueError('3DS DLC CIA 한 개를 등록하세요.')
            ctr_cia_metadata(next(iter(plan.values())),dlc=True)
        if role=='update':
            if code!='3DS' or len(plan)!=1 or next(iter(plan.values())).suffix.lower()!='.cia':raise ValueError('3DS 업데이트 CIA 한 개를 등록하세요.')
            ctr_update_metadata(next(iter(plan.values())))
        if applied_update is not None and (code!='3DS' or role!='original' or len(plan)!=1):raise ValueError('잘못된 업데이트 적용판')
        # Incomplete descriptor sets are not silently treated as complete.
        if warnings: raise ValueError('연결 파일 누락: '+'; '.join(warnings[:5]))
        if role in ('original','korean') and pinfo.get('ext') and not any(p.suffix.lower().lstrip('.') in pinfo['ext']+['zip','7z','rar'] for p in plan):raise ValueError('해당 기종의 알려진 게임 파일 형식이 아닙니다.')
        if role=='original' and region not in ('일본','북미','유럽','세계','한국'):raise ValueError('지역을 선택하세요.')
        rvz={k:rvz_header(src,code) for k,src in plan.items() if code in ('WII','GC') and role in ('original','korean') and src.suffix.lower()=='.rvz'}
        hashes=sorted(digest(src,progress=progress,stage=f'원본 SHA-256 검사 ({i}/{len(plan)}) · {src.name}') for i,src in enumerate(plan.values(),1))
        for b in self.bundles(id,role):
            stored=self.db.execute('SELECT hashes FROM source_hashes WHERE bundle=?',(b['id'],)).fetchone()
            if self.status(b) == 2 and (hashes==sorted(json.loads(b['manifest']).values()) or (stored and hashes==json.loads(stored[0]))):raise ValueError('이미 등록된 동일 파일 묶음입니다.')
        bid=uuid.uuid4().hex; root=self.role_path(id,role)/bid; root.mkdir(parents=True,exist_ok=False)
        base=canonical_name(row['name'],role,region,applied_update is not None)
        # Single files rename except fixed-name systems. Complex sets preserve exact names/paths to avoid broken references.
        mapping={k:Path(base+src.suffix.lower()) if len(plan)==1 and role!='aux' and not (code=='3DS' and role=='patch' and src.suffix.lower() not in ('.ips','.xdelta','.xdelta3','.vcdiff','.zip','.7z','.rar')) and (role=='patch' or not pinfo.get('keep')) and src.suffix.lower() not in ('.cue','.gdi','.m3u','.m3u8','.ccd') else k for k,src in plan.items()}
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
                        report_progress(progress,f'파일 복사 ({i}/{len(plan)}) · {src.name}')
                        shutil.copy2(src,dst)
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
            if rvz:
                for old in self.bundles(id,role):
                    if self.status(old)==2 and sorted(json.loads(old['manifest']).values())==sorted(manifest.values()):
                        raise ValueError('동일한 ISO 파일 묶음이 이미 등록되어 있습니다.')
            report_progress(progress,'라이브러리 등록 중')
            with self.db:
                self.db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?,0)',(bid,id,role,region,memo,json.dumps(manifest,ensure_ascii=False))); self.db.execute('INSERT INTO source_hashes VALUES(?,?)',(bid,json.dumps(hashes))); self.db.execute('INSERT OR IGNORE INTO tabs VALUES(?,?)',(id,role))
                if applied_update is not None:self.db.execute('INSERT INTO applied_updates VALUES(?,?,?)',(bid,*applied_update))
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
    def bios_requirements(self,code):
        entries=BIOS.get(code,[])
        matches={self.bios_match(code,p) for p in self.bios_files(code)}
        missing=[n for n,h in entries if h and n not in matches]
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
            args2=['-f','cia','-target','t','-ignoresign','-o',result.name,'-major',str(version>>10),'-minor',str((version>>4)&63),'-micro',str(version&15)]
            for i in chosen:args2+=['-content',f'{parts[i].name}:{i}:0x{ids.get(i,i):08x}']
            ctr_run(engines['makerom'],args2,w,[result])
            actual,_=ctr_cia_parts(result)
            if set(actual)!=set(chosen):raise ValueError('CIA 콘텐츠 누락')
            for i,(off,n,cid) in actual.items():
                verify=w/f'verify_cia{i}.bin';ctr_copy_range(result,verify,off,n)
                if digest(verify)!=digest(parts[i]):raise ValueError('CIA 콘텐츠 검증 실패')
        hashes=file_hashes(result);check_hashes(hashes,expected)
        # Only publish a fully validated result; caller imports it into the archive.
        try:
            with result.open('rb') as src,out.open('xb') as dst:shutil.copyfileobj(src,dst,4*1024*1024)
        except Exception:
            out.unlink(missing_ok=True);raise
        return hashes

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
    raw=p.read_bytes();count=ctr_u(raw,0)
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
    reason='게임의 seed 검증값 불일치' if wrong else 'seeddb.bin 파일 형식 오류' if invalid and not registered else '해당 게임의 seed 누락' if found_db else 'seeddb.bin 미등록'
    detail=f'등록된 데이터베이스에서 확인한 고유 Title ID: {len(registered)}개. 해당 게임의 올바른 seed가 포함된 다른 파일이 필요합니다. 같은 파일을 다시 등록해도 해결되지 않습니다.' if found_db else '본인 기기의 seeddb.bin을 등록하세요.'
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
        cmd=['-f','cia','-target','t','-ignoresign','-o',result.name,'-major',str(version>>10),'-minor',str((version>>4)&63),'-micro',str(version&15)]
        for i,p in sorted(parts.items()):cmd+=['-content',f'{p}:{i}:0x{session["ids"][i]:08x}']
        report_progress(progress,'CIA 재조립 중')
        ctr_run(engines['makerom'],cmd,w,[result])
        actual,v=ctr_cia_parts(result)
        if set(actual)!=set(parts) or v!=version:raise ValueError('CIA 콘텐츠 또는 버전 불일치')
        for i,(off,n,cid) in actual.items():
            if n!=parts[i].stat().st_size or ctr_range_hash(result,off,n).hex()!=digest(parts[i]):raise ValueError('CIA 콘텐츠 검증 실패')
        hashes=file_hashes(result);check_hashes(hashes,expected_hashes(expected))
        try:
            with result.open('rb') as src,out.open('xb') as dst:shutil.copyfileobj(src,dst,4*1024*1024)
        except Exception:out.unlink(missing_ok=True);raise
        return hashes
