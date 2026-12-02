"""Local archive database and safe file operations (standard library only)."""
from pathlib import Path, PurePosixPath
import os, re, sqlite3, shutil, uuid, csv, codecs

KINDS={'series':'시리즈','subseries':'세부 시리즈','game':'게임','version':'세부 버전'}
ROLES={'original':'원본','korean':'한글판','patch':'한글패치','aux':'구동 관련 파일','update':'업데이트','korean_update':'한글 업데이트','dlc':'DLC'}
GAME_KINDS=('game','version')
FILE_KINDS=(*GAME_KINDS,'edition')
ROLE_DIRS={'original':'01_원본','korean':'02_한글판','patch':'03_한글패치','aux':'04_구동관련','update':'05_업데이트','korean_update':'07_한글업데이트','dlc':'06_DLC'}

def slug(name):
    s=re.sub(r'[<>:"/\\|?*\x00-\x1f]', '_',name).strip(' .')[:70].rstrip(' .')
    return s or '항목'

def inside(path, base):
    try: path.resolve().relative_to(base.resolve()); return True
    except (ValueError,OSError): return False

def unique_path(p):
    if not p.exists(): return p
    for i in range(2,100000):
        q=p.with_name(f'{p.stem} ({i}){p.suffix}')
        if not q.exists(): return q
    raise OSError('사용 가능한 이름을 찾을 수 없습니다.')

def read_descriptor(p):
    if p.stat().st_size>2_000_000: raise ValueError('목록 파일이 너무 큽니다.')
    raw=p.read_bytes()
    for enc in ('utf-8-sig','cp949','cp932','latin1'):
        try: return raw.decode(enc)
        except UnicodeDecodeError: pass
    return ''

def references(p):
    ext=p.suffix.lower()
    if ext=='.ccd':
        refs=[p.stem+'.img']; sub=p.with_suffix('.sub')
        if sub.exists(): refs.append(sub.name)
        return refs
    if ext not in ('.cue','.m3u','.m3u8','.gdi'): return []
    data=read_descriptor(p)
    if ext=='.cue':
        return [m.group(1) or m.group(2) for m in re.finditer(r'^\s*FILE\s+(?:"([^"]+)"|(\S+))\s+',data,re.I|re.M)]
    if ext in ('.m3u','.m3u8'):
        return [x.strip().strip('"') for x in data.splitlines() if x.strip() and not x.lstrip().startswith('#')]
    import shlex
    refs=[]
    for line in data.splitlines()[1:]:
        parts=shlex.split(line,posix=False)
        if len(parts)>=6: refs.append(parts[4].strip('"'))
    return refs

def relative_ref(p, ref, base):
    ref=ref.replace('\\','/')
    if ref.startswith('/') or re.match(r'^[A-Za-z]:',ref) or '://' in ref: return None
    target=p.parent.joinpath(*PurePosixPath(ref).parts)
    if not inside(target,base): return None
    return target.resolve()

def regular_files(root):
    if not root.is_dir() or root.is_symlink(): return []
    return sorted((p for p in root.rglob('*') if p.is_file() and not p.is_symlink() and inside(p,root)),key=lambda p:str(p).casefold())

def import_plan(paths):
    paths=[Path(x).absolute() for x in paths]
    if not paths: raise ValueError('파일을 선택하세요.')
    if any(not p.exists() or p.is_symlink() for p in paths): raise ValueError('존재하지 않거나 심볼릭 링크인 파일은 가져올 수 없습니다.')
    # Preserve directory hierarchy; selecting a directory imports its contents.
    if len(paths)==1 and paths[0].is_dir(): base=paths[0]
    else:
        try: base=Path(os.path.commonpath([str(p.parent) for p in paths]))
        except ValueError: raise ValueError('서로 다른 드라이브의 파일은 나누어 가져오세요.')
    todo=[]
    for p in paths: todo.extend(regular_files(p) if p.is_dir() else [p])
    seen={}; warnings=[]
    while todo:
        p=todo.pop()
        if not p.is_file() or p.is_symlink() or not inside(p,base): continue
        p=p.resolve(); rel=p.relative_to(base.resolve())
        if rel in seen: continue
        seen[rel]=p
        try:
            for ref in references(p):
                target=relative_ref(p,ref,base)
                if target and target.is_file() and not target.is_symlink(): todo.append(target)
                else: warnings.append(f'{p.name}: {ref} 누락 또는 외부 경로')
            if p.suffix.lower() in ('.bin','.img'):
                for ext in ('.cue','.ccd'):
                    sibling=p.with_suffix(ext)
                    if sibling.is_file(): todo.append(sibling)
        except (ValueError,OSError) as e: warnings.append(f'{p.name}: {e}')
    if not seen: raise ValueError('가져올 파일이 없습니다.')
    return seen,sorted(set(warnings))

class Archive:
    def __init__(self,root):
        self.root=Path(root).resolve(); self.root.mkdir(parents=True,exist_ok=True)
        self.library=self.root/'Library'; self.library.mkdir(exist_ok=True)
        self.db=sqlite3.connect(self.root/'archive.sqlite3'); self.db.row_factory=sqlite3.Row
        self.db.execute('PRAGMA foreign_keys=ON'); self.db.execute('PRAGMA journal_mode=WAL')
        self.db.executescript('''CREATE TABLE IF NOT EXISTS nodes(
          id TEXT PRIMARY KEY,parent TEXT REFERENCES nodes(id) ON DELETE CASCADE,
          kind TEXT NOT NULL,name TEXT NOT NULL,folder TEXT NOT NULL,
          year INTEGER,platform TEXT DEFAULT '',relation TEXT DEFAULT '',remake_no INTEGER,
          recommended INTEGER DEFAULT 0,official TEXT DEFAULT 'unknown',fan TEXT DEFAULT 'unknown',
          expected INTEGER DEFAULT 1,notes TEXT DEFAULT '');''')
    def get(self,id):
        row=self.db.execute('SELECT * FROM nodes WHERE id=?',(id,)).fetchone()
        if not row: raise ValueError('항목을 찾을 수 없습니다.')
        return row
    def children(self,parent=None):
        return self.db.execute('SELECT * FROM nodes WHERE parent IS ? ORDER BY CASE kind WHEN \'subseries\' THEN 0 WHEN \'series\' THEN 0 ELSE 1 END, COALESCE(year,0),name COLLATE NOCASE',(parent,)).fetchall()
    def all(self): return self.db.execute('SELECT * FROM nodes').fetchall()
    def path(self,id):
        row=self.get(id); return (self.path(row['parent']) if row['parent'] else self.library)/row['folder']
    def role_path(self,id,role):
        if role not in ROLES or self.get(id)['kind'] not in FILE_KINDS: raise ValueError('잘못된 파일 유형입니다.')
        return self.path(id)/ROLE_DIRS[role]
    def create(self,kind,name,parent=None,year=None,platform=''):
        name=name.strip(); pk=self.get(parent)['kind'] if parent else None
        allowed={None:['series'],'series':['subseries','game'],'subseries':['subseries','game'],'game':['version','edition'],'version':['edition'],'edition':[]}
        if kind not in allowed[pk] or not name: raise ValueError('항목 종류 또는 이름이 올바르지 않습니다.')
        if kind in FILE_KINDS and (not year or not platform.strip()): raise ValueError('발매년도와 기종을 입력하세요.')
        id=uuid.uuid4().hex; folder=f'{slug(name)} [{id[:8]}]'; p=(self.path(parent) if parent else self.library)/folder
        if not inside(p,self.library): raise ValueError('잘못된 경로입니다.')
        p.mkdir(parents=True,exist_ok=False)
        try:
            if kind in FILE_KINDS:
                for d in ROLE_DIRS.values(): (p/d).mkdir()
            with self.db: self.db.execute('INSERT INTO nodes(id,parent,kind,name,folder,year,platform) VALUES(?,?,?,?,?,?,?)',(id,parent,kind,name,folder,year,platform.strip()))
        except Exception: shutil.rmtree(p); raise
        return id
    def update(self,id,**values):
        row=self.get(id); fields={'name','year','platform','relation','remake_no','recommended','official','fan','expected','notes'}
        if not values.keys()<=fields: raise ValueError('알 수 없는 필드')
        name=values.get('name',row['name']).strip()
        if not name: raise ValueError('이름을 입력하세요.')
        values['name']=name
        if row['kind'] in FILE_KINDS and (not values.get('year',row['year']) or not values.get('platform',row['platform']).strip()): raise ValueError('발매년도와 기종을 입력하세요.')
        old=self.path(id); new=old.with_name(f'{slug(name)} [{id[:8]}]')
        renamed=False
        try:
            if new!=old and old.exists(): old.rename(new); renamed=True
            values['folder']=new.name
            with self.db:
                if values.get('recommended') and row['kind'] in GAME_KINDS:
                    base=row['parent'] if row['kind']=='version' else id
                    self.db.execute('UPDATE nodes SET recommended=0 WHERE id=? OR parent=?',(base,base))
                self.db.execute('UPDATE nodes SET '+','.join(k+'=?' for k in values)+' WHERE id=?',(*values.values(),id))
        except Exception:
            if renamed: new.rename(old)
            raise
    def delete(self,id):
        p=self.path(id); trash=self.root/'_보관된_삭제파일'; trash.mkdir(exist_ok=True); dst=unique_path(trash/p.name)
        moved=False
        try:
            if p.exists(): p.rename(dst); moved=True
            with self.db: self.db.execute('DELETE FROM nodes WHERE id=?',(id,))
        except Exception:
            if moved: dst.rename(p)
            raise
        return dst if moved else None
    def files(self,id,role): return regular_files(self.role_path(id,role))
    def inspect(self,id,role):
        root=self.role_path(id,role); files=self.files(id,role); issues=[]
        for p in files:
            try:
                refs=references(p)
                if p.suffix.lower() in ('.cue','.m3u','.m3u8','.gdi') and not refs: issues.append(f'{p.name}: 참조 목록이 비어 있음')
                for ref in refs:
                    q=relative_ref(p,ref,root)
                    if not q or not q.is_file(): issues.append(f'{p.name}: {ref} 누락')
                if p.stat().st_size==0: issues.append(f'{p.name}: 빈 파일')
            except (OSError,ValueError) as e: issues.append(f'{p.name}: {e}')
        # Count discs using descriptor roots, playlists, then common image extensions.
        exts={'.cue','.ccd','.gdi','.chd','.iso','.cso','.pbp','.rvz','.wbfs','.nkit','.mdf'}
        discs=sum(p.suffix.lower() in exts for p in files)
        expected=self.get(id)['expected'] or 1
        if role in ('original','korean') and files and expected>1 and discs<expected:
            issues.append(f'예상 디스크 {expected}장 / 식별된 디스크 {discs}장 (형식에 따라 수동 확인 필요)')
        return files,sorted(set(issues))
    def state(self,id):
        row=self.get(id); data={}
        for role in ROLES:
            f,i=self.inspect(id,role); data[role]=bool(f) and not i
        playable=data['original'] or data['korean']
        korean=data['korean'] or (row['official']=='yes' and data['original'])
        patch_ready=row['fan']=='yes' and data['original'] and data['patch']
        return {'playable':playable,'korean':korean,'patch_ready':patch_ready,**data}
    def descendants(self,id):
        for row in self.children(id):
            yield row
            yield from self.descendants(row['id'])
    def stats(self,id):
        root=self.get(id); rows=[root,*self.descendants(id)]; games=[x for x in rows if x['kind']=='game']; versions=[x for x in rows if x['kind'] in GAME_KINDS]
        states={x['id']:self.state(x['id']) for x in versions}
        groups=[[x,*[v for v in versions if v['parent']==x['id'] and v['kind']=='version']] for x in games]
        recommended=[x for x in versions if x['recommended']]
        return [('전체 등록 버전',sum(s['playable'] for s in states.values()),len(versions)),('작품별 보유 (어느 버전이든)',sum(any(states[v['id']]['playable'] for v in group) for group in groups),len(games)),('원작 보유',sum(states[x['id']]['playable'] for x in games),len(games)),('추천 버전 보유',sum(states[x['id']]['playable'] for x in recommended),len(recommended)),('한글판 보유',sum(any(states[v['id']]['korean'] for v in group) for group in groups),len(games)),('한글패치 준비',sum(any(states[v['id']]['patch_ready'] for v in group) for group in groups),len(games))]
    def import_files(self,id,role,plan):
        root=self.role_path(id,role)
        if not inside(root,self.library): raise ValueError('저장 경로가 라이브러리 외부입니다.')
        conflicts=[str(r) for r in plan if (root/r).exists()]
        if conflicts: raise FileExistsError('동일 이름 파일이 있습니다. 덮어쓰지 않습니다: '+', '.join(conflicts[:5]))
        created=[]
        try:
            for rel,src in plan.items():
                dst=root/rel
                if not inside(dst,root): raise ValueError('잘못된 대상 경로')
                dst.parent.mkdir(parents=True,exist_ok=True)
                # exclusive destination creation prevents overwrite
                with src.open('rb') as f,dst.open('xb') as out:
                    created.append(dst); shutil.copyfileobj(f,out,1024*1024)
                shutil.copystat(src,dst)
        except Exception:
            for p in created: p.unlink(missing_ok=True)
            raise
    def export(self,id,role,target):
        root=self.role_path(id,role); files=self.files(id,role); target=Path(target).resolve()
        if not files: raise ValueError('내보낼 파일이 없습니다.')
        if inside(target,self.root): raise ValueError('보관소 밖의 폴더를 선택하세요.')
        if len(files)==1 and files[0].parent==root:
            dst=unique_path(target/files[0].name)
            created=False
            try:
                with files[0].open('rb') as src,dst.open('xb') as out:
                    created=True; shutil.copyfileobj(src,out,1024*1024)
            except Exception:
                if created: dst.unlink(missing_ok=True)
                raise
        else:
            dst=unique_path(target/slug(self.get(id)['name']+' - '+ROLES[role])); dst.mkdir()
            try:
                for f in files:
                    p=dst/f.relative_to(root); p.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(f,p)
            except Exception: shutil.rmtree(dst); raise
        return dst
