import sys, os, json, tempfile, re
from pathlib import Path
from PySide6.QtCore import Qt,QMimeData,QUrl,QTimer,QThread,Signal,QStringListModel
from PySide6.QtGui import QDrag,QColor,QIcon,QIntValidator,QDesktopServices
from PySide6.QtWidgets import *
from core import *
import updater
from platforms import PLATFORMS,BIOS,BIOS_ZIP,OPTIONAL,label,search,SOURCES,bios_supported,canonical_platform,sort_platforms,preferred_format
ROOT=Path(sys.executable).parent if getattr(sys,'frozen',False) else Path(__file__).resolve().parent.parent
USER=int(Qt.ItemDataRole.UserRole)
COPY=Qt.DropAction.CopyAction

def button(text,fn):
    b=QPushButton(text);b.clicked.connect(fn);return b

def game_color(status,recommended,rom_required=True):
    return '#79adff' if not rom_required else '#77bd96' if recommended else '#e47b7b' if status!=2 else '#ececec'

def clear(l):
    while l.count():
        i=l.takeAt(0)
        w=i.widget()
        if w is not None:
            w.hide();w.setParent(None);w.deleteLater()
        elif i.layout():clear(i.layout())

def form_dialog(parent,title):
    d=QDialog(parent);d.setWindowTitle(title);d.resize(470,220);l=QVBoxLayout(d);f=QFormLayout();l.addLayout(f);bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);l.addWidget(bb);return d,f

def pick(parent,title,question,items):
    val,ok=QInputDialog.getItem(parent,title,question,items,0,False);return val if ok else None

class PlatformPicker(QDialog):
    """Searchable multi-select picker. Selections survive changing the search."""
    def __init__(self,parent,codes):
        super().__init__(parent);self.setWindowTitle('기종 추가');self.resize(430,440)
        self.codes=sort_platforms(codes);self.chosen=set()
        layout=QVBoxLayout(self)
        self.query=QLineEdit();self.query.setPlaceholderText('한글, 약칭, 영문 검색');layout.addWidget(self.query)
        self.items=QListWidget();layout.addWidget(self.items,1)
        self.summary=QLabel('');layout.addWidget(self.summary)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        self.add_button=buttons.button(QDialogButtonBox.StandardButton.Ok);self.add_button.setText('선택 기종 추가')
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
        self.items.itemChanged.connect(self.changed);self.query.textChanged.connect(self.populate)
        self.populate('');self.query.setFocus()
    def populate(self,text):
        q=text.strip().casefold();self.items.blockSignals(True);self.items.clear()
        for code in self.codes:
            if q not in search(code) and q not in label(code).casefold():continue
            item=QListWidgetItem(label(code));item.setData(USER,code)
            item.setFlags(item.flags()|Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(Qt.CheckState.Checked if code in self.chosen else Qt.CheckState.Unchecked)
            self.items.addItem(item)
        self.items.blockSignals(False);self.update_summary()
    def changed(self,item):
        code=item.data(USER)
        if item.checkState()==Qt.CheckState.Checked:self.chosen.add(code)
        else:self.chosen.discard(code)
        self.update_summary()
    def update_summary(self):
        self.summary.setText(f'{len(self.chosen)}개 선택' + (' · '+ ' '.join(sort_platforms(self.chosen)) if self.chosen else ''))
        self.add_button.setEnabled(bool(self.chosen))
    def selected_codes(self):
        return sort_platforms(self.chosen)

class Editor(QDialog):
    def __init__(self,parent,kind,row=None):
        super().__init__(parent);self.kind=kind;self.row=dict(row) if row else {};self.setWindowTitle(KINDS[kind]+(' 수정' if row else ' 생성'));self.resize(470,220);l=QVBoxLayout(self);f=QFormLayout();l.addLayout(f);r=self.row
        self.name=QLineEdit(r.get('name',''));f.addRow('이름',self.name)
        if kind in GAME_KINDS:
            self.year=QLineEdit(str(r.get('year') or ''));self.year.setPlaceholderText('연도 (필수)');self.year.setValidator(QIntValidator(1950,2100,self))
            self.month=QLineEdit(str(r.get('month') or '') if row and r.get('date_precision',1)>=2 else '');self.month.setPlaceholderText('월 (선택)');self.month.setValidator(QIntValidator(1,12,self))
            self.day=QLineEdit(str(r.get('day') or '') if row and r.get('date_precision',1)>=3 else '');self.day.setPlaceholderText('일 (선택)');self.day.setValidator(QIntValidator(1,31,self))
            dates=QHBoxLayout();dates.addWidget(self.year,2);dates.addWidget(self.month,1);dates.addWidget(self.day,1);f.addRow('발매일',dates)
            existing=parent.store.platform_rows(r['id']) if row and hasattr(parent,'store') else []
            first=dict(existing[0]) if existing else r
            self.platform=QLineEdit(label(first.get('platform','')));self.platform.setPlaceholderText('한글, 약칭, 영문 검색');self.model=QStringListModel([],self)
            self.alias_map={label(c):c for c in PLATFORMS};self.completer=QCompleter(self.model,self);self.completer.setCompletionMode(QCompleter.CompletionMode.UnfilteredPopupCompletion);self.completer.setCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive);self.platform.setCompleter(self.completer);self.completer.activated[str].connect(self.choose_platform);self.platform.textEdited.connect(self.platform_search);f.addRow('기종',self.platform)
            self.exempt={slot['platform']:not slot['rom_required'] for slot in
                         (parent.store.platform_rows(r['id'],False) if existing else [])}
            self.no_rom=QCheckBox('이 기종 롬 필요 없음')
            f.addRow('',self.no_rom)
            self.extra_platforms=QListWidget();self.extra_platforms.setMaximumHeight(90)
            for edition in existing[1:]:self.add_platform_item(edition['platform'])
            f.addRow('추가 기종\n체크 시 롬 필요 없음',self.extra_platforms)
            row_buttons=QHBoxLayout();row_buttons.addWidget(button('기종 추가',self.add_platform));row_buttons.addWidget(button('선택 기종 제거',self.remove_platform));f.addRow(row_buttons)
            self.platform.textChanged.connect(self.rom_policy);self.rom_policy(self.platform.text())
        bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);bb.accepted.connect(self.validate);bb.rejected.connect(self.reject);l.addWidget(bb)
    def add_platform_item(self,code):
        if any(self.extra_platforms.item(i).data(USER)==code for i in range(self.extra_platforms.count())):return
        item=QListWidgetItem(label(code));item.setData(USER,code)
        item.setCheckState(Qt.CheckState.Checked if code=='PC' or self.exempt.get(code,False) else Qt.CheckState.Unchecked)
        if code=='PC':item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsUserCheckable)
        item.setToolTip('PC는 항상 롬 필요 없음' if code=='PC' else '체크하면 이 기종의 롬이 없어도 됩니다.')
        order=sort_platforms([code,*[self.extra_platforms.item(i).data(USER) for i in range(self.extra_platforms.count())]])
        self.extra_platforms.insertItem(order.index(code),item)
    def add_platform(self):
        current=self.alias_map.get(self.platform.text(),canonical_platform(self.platform.text()))
        codes=[c for c in sort_platforms(PLATFORMS) if c!=current and not any(self.extra_platforms.item(i).data(USER)==c for i in range(self.extra_platforms.count()))]
        if not codes:return
        picker=PlatformPicker(self,codes)
        if picker.exec()==QDialog.DialogCode.Accepted:
            for code in picker.selected_codes():self.add_platform_item(code)
    def remove_platform(self):
        i=self.extra_platforms.currentRow()
        if i>=0:
            item=self.extra_platforms.takeItem(i)
            self.exempt[item.data(USER)]=item.checkState()==Qt.CheckState.Checked
    def platform_search(self,text):
        q=text.strip().casefold();self.model.setStringList(sorted(label(c) for c in PLATFORMS if q in search(c) or q in label(c).casefold()));self.completer.complete()
    def choose_platform(self,text):
        self.platform.setText(label(self.alias_map.get(text,text)))
    def rom_policy(self,text):
        code=self.alias_map.get(text,canonical_platform(text.strip()))
        previous=getattr(self,'rom_code',None)
        if previous in PLATFORMS:self.exempt[previous]=self.no_rom.isChecked()
        self.rom_code=code
        self.no_rom.setChecked(code=='PC' or self.exempt.get(code,False))
        self.no_rom.setEnabled(code!='PC')
    def validate(self):
        if not self.name.text().strip():return QMessageBox.warning(self,'입력','이름을 입력하세요.')
        if self.kind in GAME_KINDS:
            try:
                y=int(self.year.text());m=int(self.month.text() or 1);d=int(self.day.text() or 1)
                if not 1950<=y<=2100 or (self.day.text() and not self.month.text()):raise ValueError()
                datetime.date(y,m,d)
            except ValueError:return QMessageBox.warning(self,'발매일','올바른 연도, 월, 일을 입력하세요. 일은 월과 함께 입력하세요.')
            t=self.platform.text().strip();code=self.alias_map.get(t)
            if not code and canonical_platform(t) in PLATFORMS:code=canonical_platform(t)
            if not code:
                matches=[c for c in PLATFORMS if t.casefold() in (c.casefold(),label(c).casefold(),PLATFORMS[c]['ko'].casefold())];code=matches[0] if len(matches)==1 else None
            if not code:return QMessageBox.warning(self,'기종','목록에서 기종을 선택하세요.')
            if any(self.extra_platforms.item(i).data(USER)==code for i in range(self.extra_platforms.count())):
                return QMessageBox.warning(self,'기종','추가 기종에 이미 있는 기종입니다.')
            self.choose_platform(code)
        self.accept()
    def values(self):
        v={'name':self.name.text().strip()}
        if self.kind in GAME_KINDS:
            items=(self.extra_platforms.item(i) for i in range(self.extra_platforms.count()))
            extra={item.data(USER):item.checkState()!=Qt.CheckState.Checked for item in items}
            v.update(year=int(self.year.text()),month=int(self.month.text() or 1),day=int(self.day.text() or 1),date_precision=3 if self.day.text() else 2 if self.month.text() else 1,platform=self.alias_map[self.platform.text()],platforms=sort_platforms([self.alias_map[self.platform.text()],*extra]),extra_rom_required=extra,rom_required=not self.no_rom.isChecked(),expected=1)
        return v

class DragText(QLabel):
    def __init__(self,text,paths):
        super().__init__(text);self.paths=paths;self.start=None;self.setWordWrap(True);self.setCursor(Qt.CursorShape.OpenHandCursor);self.setStyleSheet('color:#ececec;padding:8px;')
    def mousePressEvent(self,e):self.start=e.position().toPoint() if e.button()==Qt.MouseButton.LeftButton else None
    def mouseMoveEvent(self,e):
        if self.start is None or not e.buttons() & Qt.MouseButton.LeftButton or (e.position().toPoint()-self.start).manhattanLength()<QApplication.startDragDistance():return
        self.start=None;paths=[p for p in self.paths if p.exists()]
        if not paths:return
        mime=QMimeData();mime.setUrls([QUrl.fromLocalFile(str(p)) for p in paths]);drag=QDrag(self);drag.setMimeData(mime);drag.exec(COPY,COPY)

class DropArea(QFrame):
    def __init__(self,fn,empty=True):
        super().__init__();self.fn=fn;self.setAcceptDrops(True);self.setObjectName('drop' if empty else 'filled');l=QVBoxLayout(self);l.setContentsMargins(8,8,8,8);self.layout_=l
        if empty:
            t=QLabel('파일 또는 폴더를 여기에 드래그');t.setAlignment(Qt.AlignmentFlag.AlignCenter);l.addWidget(t);self.setMinimumHeight(70)
    def dragEnterEvent(self,e):
        if e.mimeData().hasUrls() and all(u.isLocalFile() for u in e.mimeData().urls()):e.setDropAction(COPY);e.accept()
    def dropEvent(self,e):
        paths=[u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()];e.setDropAction(COPY);e.accept();self.fn(paths)

class RelatedList(QListWidget):
    def mousePressEvent(self,e):
        if not self.itemAt(e.position().toPoint()):self.clearSelection();self.setCurrentItem(None)
        super().mousePressEvent(e)

class Tree(QTreeWidget):
    def __init__(self,owner):super().__init__();self.owner=owner;self.setHeaderHidden(True);self.setAlternatingRowColors(False);self.setIndentation(12);self.setUniformRowHeights(True);self.setAllColumnsShowFocus(False);self.setTextElideMode(Qt.TextElideMode.ElideNone);self.header().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents);self.header().setStretchLastSection(False);self.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel);self.setDragEnabled(True);self.setAcceptDrops(True);self.setDropIndicatorShown(True);self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
    def mousePressEvent(self,e):
        if not self.itemAt(e.position().toPoint()):self.clearSelection();self.setCurrentItem(None)
        super().mousePressEvent(e)
    def dropEvent(self,e):
        src=self.currentItem();dst=self.itemAt(e.position().toPoint());e.ignore()
        if not src or src.data(0,USER+2) or (dst and dst.data(0,USER+2)):return
        id=src.data(0,USER);parent=dst.data(0,USER) if dst else None
        self.owner.act(lambda:self.owner.store.move(id,parent),id)

class Job(QThread):
    success=Signal();failed=Signal(str);progress=Signal(str,object,object)
    def __init__(self,root,data,fn):super().__init__();self.root=root;self.data=data;self.fn=fn;self.ok=False
    def run(self):
        s=None;last=0.;pending=None
        def report(stage,done,total):
            nonlocal last,pending
            pending=(stage,done,total);now=time.monotonic()
            if now-last>=0.15:
                self.progress.emit(*pending);last=now;pending=None
        try:
            s=Store(self.root,self.data);s.progress=report;self.fn(s)
            if pending is not None:self.progress.emit(*pending)
            self.ok=True;self.success.emit()
        except Exception as e:self.failed.emit(str(e))
        finally:
            if s:s.db.close()

class UpdateCheck(QThread):
    ready=Signal(object)
    def run(self):
        try:self.ready.emit(updater.fetch_update())
        except Exception:self.ready.emit(None)

class Main(QMainWindow):
    def __init__(self,root=ROOT,data=None):
        super().__init__();self.store=Store(root,data);self.selected=None;self.job=None;self.manual_session=None;self.tab='original';self.slot_tabs={};self.search_opened=None;self.lastsig=None;self.update_temp=None;self.update_check=None;self.setWindowTitle('Game Archive  ·  v'+updater.VERSION);self.resize(1170,790);self.setMinimumSize(780,530)
        w=QWidget();self.setCentralWidget(w);outer=QVBoxLayout(w);outer.setContentsMargins(18,16,18,12);bar=QHBoxLayout();outer.addLayout(bar);title=QLabel('GAME ARCHIVE');title.setObjectName('brand');bar.addWidget(title);bar.addStretch();menu=QMenu(self);menu.addAction('데이터베이스 내보내기',self.export_db);menu.addAction('데이터베이스 가져오기',self.import_db);menu.addAction('파일 무결성 검사',self.verify);menu.addAction('3DS seeddb 등록',lambda checked=False:self.seeddb_guide());settings=QPushButton();settings.setIcon(QIcon(str(Path(__file__).with_name('settings.svg'))));settings.setToolTip('설정');settings.setMenu(menu)
        split=QSplitter();outer.addWidget(split,1);left=QWidget();ll=QVBoxLayout(left);ll.setContentsMargins(0,0,8,0);split.addWidget(left);ll.addWidget(QLabel('라이브러리'));self.search=QLineEdit();self.search.setPlaceholderText('시리즈, 게임, 기종 검색');ll.addWidget(self.search);self.search.textChanged.connect(self.filter);self.tree=Tree(self);ll.addWidget(self.tree,1);self.tree.currentItemChanged.connect(self.selection);self.tree.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu);self.tree.customContextMenuRequested.connect(self.context);ll.addWidget(button('시리즈 생성',self.series))
        right=QWidget();rl=QVBoxLayout(right);rl.setContentsMargins(10,0,0,0);split.addWidget(right);split.setSizes([390,780]);split.setStretchFactor(1,1);a=QHBoxLayout();rl.addLayout(a);self.crumb=QLabel('');self.crumb.setWordWrap(True);a.addWidget(self.crumb,1);self.edit=button('정보 수정',self.edit_node);a.addWidget(self.edit);self.remove=button('항목 삭제',self.delete_node);a.addWidget(self.remove);scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setFrameShape(QFrame.Shape.NoFrame);rl.addWidget(scroll,1);body=QWidget();self.body=QVBoxLayout(body);self.body.setAlignment(Qt.AlignmentFlag.AlignTop);scroll.setWidget(body);trash=button('',self.trash_dialog);trash.setIcon(QIcon(str(Path(__file__).with_name('trash.svg'))));trash.setToolTip('휴지통');bar.addWidget(trash);bar.addWidget(settings);self.edit.hide();self.remove.hide();QTimer.singleShot(30,self.initial_refresh);self.timer=QTimer(self);self.timer.timeout.connect(self.sync);self.timer.start(3500)
        if sys.platform=='win32' and (self.store.root/'Game Archive.exe').exists():QTimer.singleShot(1500,self.check_update)
    def check_update(self):
        self.update_check=UpdateCheck(self);self.update_check.ready.connect(self.update_ready);self.update_check.start()
    def update_ready(self,temp):
        self.update_temp=temp
        if temp:self.statusBar().showMessage('새 버전 설치 중…');self.apply_update()
    def apply_update(self):
        if not self.update_temp:return
        if self.job or self.manual_session or QApplication.activeModalWidget():QTimer.singleShot(1000,self.apply_update);return
        if self.update_check and self.update_check.isRunning():QTimer.singleShot(250,self.apply_update);return
        try:
            self.store.backup();updater.start_install(self.update_temp,self.store.root);self.update_temp=None;self.close()
        except Exception as e:self.statusBar().showMessage('업데이트 실패: '+str(e),8000)
    def error(self,e):QMessageBox.warning(self,'작업 실패',str(e))
    def act(self,fn,id=None):
        try:fn();self.refresh(id if id is not None else self.selected)
        except Exception as e:self.error(e)
    def initial_refresh(self):
        if self.lastsig is not None:return
        try:
            count,issues=self.store.migrate_rom_names()
            self.refresh()
            if issues:
                QMessageBox.information(self,'파일명 변경',f'{count}개 묶음 변경 완료. 다음 파일은 원본을 보존하기 위해 건너뛰었습니다.\n'+'\n'.join(issues[:20]))
            elif count:self.statusBar().showMessage(f'{count}개 파일 묶음 이름 변경 완료',7000)
        except Exception as e:self.error(e)
    def expanded_ids(self):
        opened=set();it=QTreeWidgetItemIterator(self.tree)
        while it.value():
            if it.value().isExpanded():opened.add(it.value().data(0,USER))
            it+=1
        return opened
    def restore_expanded(self,opened):
        it=QTreeWidgetItemIterator(self.tree)
        while it.value():
            item=it.value();item.setExpanded(item.childCount()>0 and item.data(0,USER) in opened)
            it+=1
    def refresh(self,id=None):
        self.store.prune_missing()
        with self.store.read_snapshot():self._refresh(id)
    def _refresh(self,id=None):
        if id and self.store.db.execute('SELECT 1 FROM nodes WHERE id=?',(id,)).fetchone():id=self.store.owner(id)
        current=self.tree.currentItem();preferred=current.parent().data(0,USER) if current and current.parent() else None
        opened=self.expanded_ids()
        # A passive refresh must never reopen categories, even when all are closed.
        navigate=id is not None and id!=self.selected
        self.tree.blockSignals(True);self.tree.clear();found=None;collections={}
        def collected(id):
            if id not in collections:collections[id]=self.store.collect(id)
            return collections[id]
        def add(r,parent):
            nonlocal found
            nid=r['id'];game=r['kind'] in GAME_KINDS;status=collected(nid) if game else 0; text=r['name']+(f"  ·  {r['year']}  {self.store.platform_text(r['id'])}" if game else '');x=QTreeWidgetItem(parent,[text]);x.setData(0,USER,nid);x.setData(0,USER+2,False);x.setData(0,USER+1,(r['name']+' '+' '.join(search(code) for code in self.store.platform_codes(nid))).casefold());x.setToolTip(0,text);children=[add(c,x) for c in self.store.children(nid) if r['kind']!='game' or c['kind']!='version'];
            if r['kind']=='game':
                for c in self.store.family(nid)[1:]:
                    st=collected(c['id']);z=QTreeWidgetItem(x,[['○','◐','●'][st]+'  '+('★ ' if c['id'] in self.store.recommendations(nid) else '')+c['name']+f"  ·  {c['year']}  {self.store.platform_text(c['id'])}"]);z.setData(0,USER,c['id']);z.setData(0,USER+1,(c['name']+' '+' '.join(search(code) for code in self.store.platform_codes(c['id']))).casefold());z.setData(0,USER+2,c['parent']!=nid);z.setToolTip(0,c['name']);z.setForeground(0,QColor(game_color(st,c['id'] in self.store.recommendations(nid),self.store.any_rom_required(c['id']))));children.append([st]);
                    if c['id']==id and (found is None or preferred==nid or (preferred is None and c['parent']==nid)):found=z
                items=[x.takeChild(0) for _ in range(x.childCount())];items.sort(key=lambda item:tuple(self.store.get(item.data(0,USER))[k] for k in ('year','month','day','name')));x.addChildren(items)
            statuses=([status] if game else [])+[v for group in children for v in group];n=2 if statuses and all(v==2 for v in statuses) else 1 if any(v>0 for v in statuses) else 0;display=status if game else n;prefix=['○','◐','●'][display];recommended=game and nid in self.store.recommendations(nid);x.setText(0,prefix+'  '+('★ ' if recommended else '')+text);x.setForeground(0,QColor(game_color(display,recommended,self.store.any_rom_required(nid)) if game else '#ececec'))
            if game and status==2 and any(v!=2 for group in children for v in group):
                x.setForeground(0,QColor('#e6c45c'));x.setToolTip(0,text+'\n본편 수집 완료 · 하위 게임 미완료')
            if not game:
                font=x.font(0);font.setBold(True);x.setFont(0,font)
            if nid==id:found=x
            return statuses
        for r in self.store.children():add(r,self.tree)
        self.tree.setCurrentItem(found)
        self.restore_expanded(opened)
        if found and navigate:
            ancestor=found.parent()
            while ancestor:ancestor.setExpanded(True);ancestor=ancestor.parent()
            self.tree.scrollToItem(found)
        self.tree.blockSignals(False);self.selected=id if found else None;self.filter(self.search.text(),False);self.render();self.lastsig=self.signature()
    def filter(self,text,reveal=True):
        q=text.casefold().strip()
        if reveal:
            if q and self.search_opened is None:self.search_opened=self.expanded_ids()
            elif not q and self.search_opened is not None:
                self.restore_expanded(self.search_opened);self.search_opened=None
        def walk(it,ancestor=False):
            match=ancestor or q in it.data(0,USER+1);kids=[walk(it.child(i),match) for i in range(it.childCount())];show=match or any(kids);it.setHidden(not show)
            if reveal and q and not match and any(kids):it.setExpanded(True)
            return show
        for i in range(self.tree.topLevelItemCount()):walk(self.tree.topLevelItem(i))
    def selection(self,it,prev):self.selected=it.data(0,USER) if it else None;self.tab='original';self.render()
    def series(self):self.create('series',None)
    def game(self):
        if not self.selected:return
        p=self.store.get(self.selected)
        if p['kind'] in ('series','subseries'):self.create('game',p['id'])
        elif p['kind']=='game':self.create('version',p['id'])
    def related_panel(self,r):
        panel=QWidget();layout=QVBoxLayout(panel);layout.setContentsMargins(0,0,0,0)
        if r['kind']=='game':
            layout.addWidget(self.relation_list(r,True),1)
            layout.addWidget(self.relation_list(r,False),1)
        else:
            layout.addWidget(self.relation_list(r,False),1)
            promote=button('원작으로도 등록',lambda:self.promote_version(r['id']))
            promote.setToolTip('기존 관련 관계와 파일을 유지하고 독립 원작으로도 표시')
            layout.addWidget(promote)
        return panel
    def promote_version(self,id):
        if self.manual_session:return self.error('수동 편집을 완료하거나 취소한 뒤 변경하세요.')
        if QMessageBox.question(self,'원작으로도 등록','기존 관련 작품 연결과 등록 파일을 유지하면서 독립 원작으로도 등록할까요?\n작품 폴더는 같은 시리즈의 원작 위치로 이동합니다.')==QMessageBox.StandardButton.Yes:
            self.act(lambda:self.store.promote_version(id),id)
    def relation_list(self,r,isbase):
        id=r['id'];panel=QFrame();panel.setObjectName('relatedPanel');l=QVBoxLayout(panel);l.setContentsMargins(8,8,8,8)
        heading=QHBoxLayout();heading.addWidget(QLabel('관련 작품' if isbase else '연결된 원작'));heading.addStretch();l.addLayout(heading)
        ls=RelatedList();ls.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection);l.addWidget(ls,1)
        rows=self.store.family(id)[1:] if isbase else self.store.bases(id)
        for x in rows:
            recommended=isbase and x['id'] in self.store.recommendations(id)
            i=QListWidgetItem(('★ ' if recommended else '')+f"{x['name']}\n{x['year']} · {self.store.platform_text(x['id'])}");i.setData(USER,x['id']);ls.addItem(i)
            if not self.store.any_rom_required(x['id']):i.setForeground(QColor(game_color(2,recommended,False)))
            elif recommended:i.setForeground(QColor('#77bd96'))
        def create():
            self.create('version',id)
        def link_or_unlink():
            it=ls.currentItem()
            if it:
                other=it.data(USER);self.act(lambda:self.store.unlink(id,other) if isbase else self.store.unlink(other,id),id);return
            candidates=self.store.link_candidates(id,as_base=isbase);names=[f"{x['name']} · {x['year']} · {self.store.platform_text(x['id'])} [{x['id'][:8]}]" for x in candidates]
            if not names:return QMessageBox.information(self,'관련작품','같은 시리즈에서 연결할 작품이 없습니다.')
            value=pick(self,'기존 작품 연결','작품 선택',names)
            if value:
                other=candidates[names.index(value)]['id'];self.act(lambda:self.store.link(id,other) if isbase else self.store.link(other,id),id)
        assets=Path(__file__).parent
        new=button('',create);new.setIcon(QIcon(str(assets/'plus.svg')));new.setToolTip('관련 게임 생성');new.setVisible(isbase);heading.addWidget(new)
        link=button('',link_or_unlink);heading.addWidget(link)
        def mode():
            selected=ls.currentItem() is not None;link.setIcon(QIcon(str(assets/('unlink.svg' if selected else 'link.svg'))));link.setToolTip('선택한 연결 해제' if selected else '기존 작품 연결')
        ls.currentItemChanged.connect(lambda *_:mode());mode()
        ls.itemDoubleClicked.connect(lambda it:self.refresh(it.data(USER)))
        return panel
    def create(self,kind,parent):
        d=Editor(self,kind)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        v=d.values()
        try:
            id=self.store.create(kind,v['name'],parent,v.get('year'),v.get('platform',''));self.store.update_work(id,**v);self.refresh(id)
            for code in v.get('platforms',[]):
                if not bios_supported(code):continue
                missing,unknown=self.store.bios_requirements(code)
                if missing or unknown:QMessageBox.information(self,'BIOS 등록',f'{label(code)} BIOS 수집 목록 미완료.\n'+('\n필요 파일: '+', '.join(missing) if missing else '')+('\n검증 기준 미등록: '+', '.join(unknown) if unknown else '')+'\nBIOS 탭에 파일을 드래그하세요. 에뮬레이터별 필수 여부는 다를 수 있습니다.')
        except Exception as e:self.error(e)
    def edit_node(self):
        if not self.selected:return
        r=self.store.get(self.selected);d=Editor(self,r['kind'],r)
        if d.exec()==QDialog.DialogCode.Accepted:
            if self.manual_session:return self.error('수동 편집 완료 후 정보를 수정하세요.')
            self.act(lambda:self.store.update_work(r['id'],**d.values()))
    def context(self,pos):
        it=self.tree.itemAt(pos)
        if not it:return
        self.tree.setCurrentItem(it);m=QMenu(self);r=self.store.get(self.selected)
        if r['kind'] in ('series','subseries'):m.addAction('게임 생성',self.game)
        elif r['kind'] in GAME_KINDS:pass
        if r['kind']=='version':m.addAction('원작으로도 등록',lambda:self.promote_version(r['id']))
        m.addAction('정보 수정',self.edit_node);m.addAction('항목 삭제',self.delete_node);m.exec(self.tree.viewport().mapToGlobal(pos))
    def delete_node(self):
        if self.manual_session:return self.error('수동 편집을 완료하거나 취소한 뒤 항목을 삭제하세요.')
        if not self.selected:return
        r=self.store.get(self.selected)
        if QMessageBox.question(self,'삭제',f"'{r['name']}' 및 하위 등록 정보를 삭제할까요?\n다른 원작에 연결된 하위 관련작품은 보존됩니다. 선택한 작품 자체를 삭제하면 모든 표시 위치와 연결이 제거됩니다.\n파일은 별도 삭제 폴더에 보존됩니다. DB 자동 복원은 지원하지 않습니다.")!=QMessageBox.StandardButton.Yes:return
        self.act(lambda:(self.store.backup(),self.store.delete(r['id'])),r['parent'] or '')
    def render(self):
        with self.store.read_snapshot():self._render()
    def _render(self):
        clear(self.body);r=self.store.get(self.selected) if self.selected else None;self.edit.setVisible(bool(r));self.remove.setVisible(bool(r));self.crumb.setText('')
        if not r:return
        chain=[];p=r
        while p:chain.insert(0,p['name']);p=self.store.get(p['parent']) if p['parent'] else None
        self.crumb.setText(' / '.join(chain));h=QLabel(r['name']);h.setWordWrap(True);h.setObjectName('heading');self.body.addWidget(h)
        if r['kind'] not in GAME_KINDS:
            actions=QHBoxLayout();
            if r['kind']=='series':actions.addWidget(button('세부 시리즈 생성',lambda:self.create('subseries',r['id'])))
            actions.addWidget(button('게임 생성',self.game));actions.addStretch();self.body.addLayout(actions)
            for c in self.store.children(r['id']):self.body.addWidget(button(c['name']+(f"   ·   {c['year']}  {self.store.platform_text(c['id'])}" if c['year'] else ''),lambda checked=False,id=c['id']:self.refresh(id)))
            return
        id=r['id'];self.body.addWidget(QLabel(f"{display_date(r)}  ·  {self.store.platform_text(id)}"))
        if r['kind']=='game':
            chosen=self.store.recommendations(id);line=QHBoxLayout()
            if self.store.automatic_recommendation(id):
                auto=QLabel('★ 자동 추천');auto.setToolTip('관련 버전이 없고 모든 기종의 수집이 완료되면 자동 추천됩니다.');line.addWidget(auto)
            else:
                b=button(('★' if chosen else '☆')+' 추천 버전'+(f' ({len(chosen)})' if chosen else ''),lambda:self.recommend(id))
                b.setToolTip('이 원작 및 관련작품 중 복수 선택');line.addWidget(b)
            line.addStretch();self.body.addLayout(line)
        rows=self.store.platform_rows(id);panes=QHBoxLayout();self.body.addLayout(panes)
        if len(rows)>1:
            split=QSplitter(Qt.Orientation.Vertical);split.setObjectName('platformSplit');split.setChildrenCollapsible(False);split.setMinimumHeight(240*len(rows))
            for edition in rows:
                section=QWidget();layout=QVBoxLayout(section);layout.setContentsMargins(4,4,4,4);self.render_platform(edition,layout,True)
                scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(section);scroll.setFrameShape(QFrame.Shape.NoFrame);split.addWidget(scroll)
                split.setStretchFactor(split.count()-1,1)
            split.setSizes([240]*len(rows));panes.addWidget(split,2)
        elif rows:
            section=QWidget();layout=QVBoxLayout(section);layout.setContentsMargins(0,0,0,0);self.render_platform(rows[0],layout,False);panes.addWidget(section,2)
        panes.addWidget(self.related_panel(r),1)
    def render_platform(self,r,body,multiple):
        id=r['id'];code=r['platform'];heading=QLabel(code+'  ·  '+['미수집','부분 수집','수집 완료'][self.store.collect_slot(id)]);heading.setObjectName('platformHeading');body.addWidget(heading)
        state=self.store.state(id)
        if not r['rom_required']:body.addWidget(QLabel('롬 보유 대상 아님'))
        if state['original'] or state['fan']:
            info='공식 한글화 있음' if state['official'] else '공식 한글화 없음'
            if state['fan']:info+=' · 유저 한글화 있음'
            elif state['archive_only']:info+=' · 한글패치 보관용'
            elif state['patch']:info+=' · 한글패치 보유 (한글판 미생성)'
            else:info+=' · 유저 한글판 미보유'
            body.addWidget(QLabel(info))
        for memo in self.store.auxiliary_memos(id):
            note=QLabel(memo);note.setWordWrap(True);body.addWidget(note)
        if code=='PC':body.addWidget(QLabel('PC 게임은 정보 등록만 지원합니다.'));return
        recommended_format=preferred_format(code)
        if recommended_format:heading.setToolTip('권장 보관 형식: '+recommended_format)
        roles=self.store.roles(id)+(['bios'] if bios_supported(code) else []);tabs=QTabWidget();tabs.setProperty('slotId',id);body.addWidget(tabs,1)
        controls=QWidget();ctl=QHBoxLayout(controls);ctl.setContentsMargins(0,0,0,0);ctl.setSpacing(3)
        add=button('＋',lambda:self.add_tab(id));add.setToolTip('탭 추가');ctl.addWidget(add)
        remove_tab=button('−',lambda:self.remove_tab(id,roles[tabs.currentIndex()]) if 0<=tabs.currentIndex()<len(roles) else None);remove_tab.setToolTip('선택한 추가 탭 제거');ctl.addWidget(remove_tab)
        tabs.setCornerWidget(controls);
        for role in roles:
            if role=='bios':
                fs=self.store.bios_files(code);page=DropArea(lambda paths:self.run(lambda s:s.import_bios(code,paths)),empty=not fs);pl=page.layout_;tabs.addTab(page,'BIOS');missing,unknown=self.store.bios_requirements(code)
                pl.addWidget(QLabel('BIOS 수집 목록 완료' if not missing and not unknown else 'BIOS 수집 목록 미완료'))
                hint=QLabel('문서에서 확인된 지역·기기·버전별 보관 기준입니다. 실제 구동에 모든 파일이 필요한 것은 아닙니다. 펌웨어/ZIP은 다른 정상 덤프도 존재할 수 있습니다.');hint.setWordWrap(True);pl.addWidget(hint)
                if missing:
                    hint=QLabel('필요 파일:\n'+'\n'.join(missing));hint.setWordWrap(True);pl.addWidget(hint)
                if unknown:
                    hint=QLabel('검증 기준 미등록 (자동 검증 불가):\n'+'\n'.join(unknown));hint.setWordWrap(True);pl.addWidget(hint)
                for path in fs:
                    line=QHBoxLayout();name=self.store.bios_match(code,path);line.addWidget(DragText('⠿  '+path.name+('' if name else ' · 검증 불일치'),[path]),1)
                    remove=button('',lambda checked=False,p=path:self.act(lambda:self.store.trash_bios(code,p)));remove.setIcon(QIcon(str(Path(__file__).with_name('trash.svg'))));remove.setToolTip('휴지통으로 이동');line.addWidget(remove);pl.addLayout(line)
                pl.addStretch();continue
            bundles=self.store.bundles(id,role);page=DropArea(lambda paths,role=role:self.import_files(id,role,paths),empty=not bundles);pl=page.layout_;pl.setAlignment(Qt.AlignmentFlag.AlignTop);tabs.addTab(page,ROLES[role]);
            if role=='original' and recommended_format:page.setToolTip('권장 보관 형식: '+recommended_format)
            for b in bundles:
                box=QFrame();box.setObjectName('filecard');line=QHBoxLayout(box);files=self.store.bundle_files(b);root=self.store.bundle_root(b);manifest=json.loads(b['manifest']);name=next(iter(manifest),r['name']) if len(manifest)==1 else canonical_name(r['name'],role,b['region']);name+=f'  ·  {len(files)}개 파일' if len(manifest)>1 else '';meta=' · '.join(x for x in (b['memo'],'보관용' if role=='patch' and self.store.is_archive_only(b) else '') if x);text='⠿  '+name+ ('\n'+meta if meta else '');line.addWidget(DragText(text,[root] if any(p.parent!=root for p in files) else files),1)
                if role in ('original','aux','update','korean_update','dlc'):
                    edit=button('✎',lambda checked=False,b=b:self.memo(b));edit.setToolTip('버전/파일 메모 수정');line.addWidget(edit)
                if role=='patch':
                    analyze=button('분석',lambda checked=False,b=b:self.analyze_patch(b));analyze.setToolTip('파일 구조 및 패치 형식 확인 (읽기 전용)');line.addWidget(analyze)
                    archive=button('▣',lambda checked=False,b=b:self.act(lambda:self.store.set_archive_only(b,not self.store.is_archive_only(b))))
                    archive.setCheckable(True);archive.setChecked(self.store.is_archive_only(b));archive.setToolTip('보관용 해제 (자동 적용 대상)' if archive.isChecked() else '보관용 설정 (한글판 자동 생성 제외)');archive.setObjectName('archiveOnly');line.addWidget(archive)
                if code=='WIIU' and role in ('update','dlc') and self.store.legacy_wua_addon(b):
                    convert=button('WUA 변환',lambda checked=False,b=b:self.convert_wua_addon(id,b));convert.setToolTip('기존 폴더를 검증하여 단일 WUA로 변환');line.addWidget(convert)
                if code=='3DS' and role=='dlc' and files:
                    dec=button('복호화',lambda checked=False,b=b:self.decrypt_dlc(id,b));dec.setToolTip('DLC 작업용 사본 생성 (공식 서명 없음)');line.addWidget(dec)
                if files:
                    h=button('#',lambda checked=False,b=b:self.hash_dialog(b));h.setToolTip('MD5 / CRC32 / SHA-256 조회 및 검사');line.addWidget(h)
                trash=button('',lambda checked=False,b=b:self.act(lambda:self.store.trash(b)));trash.setIcon(QIcon(str(Path(__file__).with_name('trash.svg'))));trash.setToolTip('휴지통으로 이동');line.addWidget(trash);pl.addWidget(box)
            pl.addStretch()
        def tab_changed(i):
            role=roles[i] if 0<=i<len(roles) else None
            if role:
                self.slot_tabs[id]=role
                if not multiple:self.tab=role
            remove_tab.setEnabled(role in ('patch','korean','aux','update','korean_update','dlc'))
        preferred=self.slot_tabs.get(id,'original') if multiple else self.tab
        tabs.setCurrentIndex(roles.index(preferred) if preferred in roles else 0);tabs.currentChanged.connect(tab_changed);tab_changed(tabs.currentIndex())
        if code=='3DS' and self.store.patch_sources(id,False) and any(self.store.status(b)==2 for b in self.store.bundles(id,'update')):body.addWidget(button('업데이트 적용판 생성',lambda:self.apply_update_rom(id)))
        if code=='WIIU' and self.store.wua_sources(id):
            if self.store.wua_addons(id,'update') or self.store.wua_addons(id,'dlc'):body.addWidget(button('업데이트 / DLC 적용판 생성',lambda:self.apply_wua_addons(id)))
            body.addWidget(button('한글판 생성',lambda:self.patch_wua(id)))
        elif code!='WIIU' and (self.store.state(id)['patch_ready'] or (code=='3DS' and not self.store.state(id)['archive_only'] and any(p.suffix.lower()=='.cia' for b in self.store.patch_sources(id) for p in self.store.bundle_files(b)))):body.addWidget(button('한글판 생성',lambda:self.patch(id)))
    def set_slot_tab(self,id,role):
        self.slot_tabs[id]=role;self.tab=role
    def add_tab(self,id):
        r=self.store.get(id);available=[v for k,v in ROLES.items() if k!='original' and k not in self.store.roles(id) and (r['rom_required'] or k=='aux') and (k not in ('update','korean_update','dlc') or r['platform']=='3DS' or (r['platform']=='WIIU' and k in ('update','dlc')))]
        if not available:return
        v=pick(self,'탭 추가','추가할 보관함',available)
        if v:
            role=next(k for k,x in ROLES.items() if x==v);self.set_slot_tab(id,role);self.act(lambda:self.store.add_tab(id,role))
    def remove_tab(self,id,role):
        if role not in ('patch','korean','aux','update','korean_update','dlc'):return
        if self.store.bundles(id,role):
            return QMessageBox.information(self,'탭 제거','파일을 먼저 휴지통으로 이동한 뒤 탭을 제거하세요. 파일은 자동 삭제하지 않습니다.')
        self.set_slot_tab(id,'original');self.act(lambda:self.store.remove_tab(id,role))
    def recommend(self,base):
        if self.store.get(base)['kind']!='game':return
        if self.store.automatic_recommendation(base):return
        rows=self.store.family(base);chosen=self.store.recommendations(base)
        d=QDialog(self);d.setWindowTitle('추천 플레이 버전');d.resize(460,320);l=QVBoxLayout(d);l.addWidget(QLabel('추천할 버전을 모두 선택하세요.'))
        ls=QListWidget();l.addWidget(ls,1)
        for x in rows:
            i=QListWidgetItem(f"{x['name']} · {x['year']} · {self.store.platform_text(x['id'])}");i.setData(USER,x['id']);i.setFlags(i.flags()|Qt.ItemFlag.ItemIsUserCheckable);i.setCheckState(Qt.CheckState.Checked if x['id'] in chosen else Qt.CheckState.Unchecked);ls.addItem(i)
        bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);bb.accepted.connect(d.accept);bb.rejected.connect(d.reject);l.addWidget(bb)
        if d.exec()==QDialog.DialogCode.Accepted:
            selected=[ls.item(i).data(USER) for i in range(ls.count()) if ls.item(i).checkState()==Qt.CheckState.Checked]
            self.act(lambda:self.store.set_recommendations(base,selected))
    def hash_dialog(self,b):
        files=self.store.bundle_files(b)
        if not files:return
        d=QDialog(self);d.setWindowTitle('파일 해시');d.resize(680,330);l=QVBoxLayout(d);f=QFormLayout();l.addLayout(f)
        combo=QComboBox();root=self.store.bundle_root(b)
        for p in files:combo.addItem(p.relative_to(root).as_posix(),str(p))
        f.addRow('파일',combo);actual={};fields={};expected={}
        for key in HASH_LENGTHS:
            fields[key]=QLineEdit();fields[key].setReadOnly(True);f.addRow(key.upper(),fields[key])
            expected[key]=QLineEdit();expected[key].setPlaceholderText('선택 · 비교할 '+key.upper());f.addRow('비교 '+key.upper(),expected[key])
        def calculate():
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                actual.clear();actual.update(file_hashes(Path(combo.currentData())))
                for key in fields:fields[key].setText(actual[key])
            except Exception as e:self.error(e)
            finally:QApplication.restoreOverrideCursor()
        def verify():
            try:
                values=expected_hashes({key:w.text() for key,w in expected.items()})
                if not values:raise ValueError('비교할 해시를 입력하세요.')
                calculate();check_hashes(actual,values);QMessageBox.information(d,'해시 검사','입력한 해시 모두 일치합니다.')
            except Exception as e:self.error(e)
        combo.currentIndexChanged.connect(calculate);calculate();bar=QHBoxLayout();bar.addWidget(button('검사',verify));bar.addWidget(button('닫기',d.accept));l.addLayout(bar);d.exec()
    def memo(self,b):
        t,ok=QInputDialog.getText(self,'파일 메모','구동 관련 파일 메모' if b['role']=='aux' else '원본 파일 묶음 버전 메모',text=b['memo'])
        if ok:
            with self.store.db:self.store.db.execute('UPDATE bundles SET memo=? WHERE id=?',(t,b['id']))
            self.refresh(self.selected)
    def import_files(self,id,role,paths):
        region=memo=''
        if role=='original':
            region,memo=guess([Path(p).name for p in paths]);d,f=form_dialog(self,'원본 지역 및 버전');c=QComboBox();c.addItems(['선택','일본','북미','유럽','세계','한국']);c.setCurrentText(region or '선택');f.addRow('발매 지역',c);m=QLineEdit(memo);f.addRow('버전 메모',m)
            if self.store.get(id)['platform']=='WIIU' and any(Path(p).is_dir() for p in paths):
                note=QLabel('복호화된 게임 폴더를 검증하고 WUA로 변환하여 등록합니다. 타이틀 루트의 설치 패키지(APP/H3/TMD/TIK/CERT) 잔여 파일은 압축에서만 제외합니다. 원본 폴더는 그대로 유지됩니다.');note.setWordWrap(True);f.addRow(note)
            if self.store.get(id)['platform']=='GC' and any(Path(p).suffix.lower() in GC_N64_SUFFIXES for p in paths):
                note=QLabel('GC판에서 추출된 N64 ROM은 원래 데이터 그대로 보관합니다. GC 디스크 이미지가 아니며, 실제 GC판 출처는 직접 확인하세요.');note.setWordWrap(True);f.addRow(note)
            if d.exec()!=QDialog.DialogCode.Accepted:return
            region=c.currentText();memo=m.text()
            if region=='선택':return self.error('지역을 선택하세요.')
        if role=='aux':
            memo,ok=QInputDialog.getText(self,'파일 메모','구동 관련 파일 메모 (선택)')
            if not ok:return
        code=self.store.get(id)['platform']
        stage='파일 처리 중…'
        if code=='WIIU' and role in ('original','korean','update','dlc') and any(Path(p).is_dir() for p in paths):stage='Wii U '+ROLES[role]+' 폴더 검증 및 WUA 변환 중…'
        elif role in ('original','korean') and code in ('WII','GC') and any(Path(p).suffix.lower()=='.rvz' for p in paths):stage='GC/Wii RVZ 확인 및 ISO 변환 중…'
        self.set_slot_tab(id,role);self.run(lambda s:s.import_bundle(id,role,paths,region,memo),stage)
    def convert_wua_addon(self,id,b):
        if self.manual_session:return self.show_manual_cia()
        if QMessageBox.question(self,'WUA 변환','기존 '+ROLES[b['role']]+' 폴더를 단일 WUA로 변환할까요? 검증 및 등록에 성공한 뒤 기존 보관 폴더만 휴지통으로 이동합니다. 실패하면 기존 파일을 유지합니다.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
        self.set_slot_tab(id,b['role']);self.run(lambda s:s.convert_wua_addon(id,b['id']),'기존 Wii U 폴더 검증 및 WUA 변환 중…')
    def apply_wua_addons(self,id):
        if self.manual_session:return self.show_manual_cia()
        bases=self.store.wua_sources(id);updates=self.store.wua_addons(id,'update');dlcs=self.store.wua_addons(id,'dlc')
        if not bases or not (updates or dlcs):return self.error('원본 WUA와 업데이트/DLC가 필요합니다.')
        d,f=form_dialog(self,'Wii U 업데이트 / DLC 적용');d.resize(640,300)
        base=QComboBox();update=QComboBox();dlc=QComboBox()
        for b in bases:base.addItem(self.store.bundle_files(b)[0].name,b['id'])
        for combo,rows in ((update,updates),(dlc,dlcs)):
            combo.addItem('적용 안 함',None)
            for b in rows:
                titles=self.store.wua_titles(b);names=list(json.loads(b['manifest']))
                flat=len(names)==1 and len(Path(names[0]).parts)==1 and Path(names[0]).suffix.lower()=='.wua'
                name=names[0] if flat else canonical_name(self.store.get(id)['name'],b['role'])
                versions=list(dict.fromkeys(t.rsplit('_',1)[-1] for t in titles))
                label=' · '.join(x for x in (name,', '.join(versions),b['memo']) if x)
                combo.addItem(label,b['id'])
                combo.setItemData(combo.count()-1,'\n'.join(titles),Qt.ItemDataRole.ToolTipRole)
            combo.setEnabled(bool(rows))
            if rows:combo.setCurrentIndex(1)
        f.addRow('원본 WUA',base);f.addRow('업데이트',update);f.addRow('DLC',dlc)
        note=QLabel('본편/업데이트/DLC를 각각 독립 타이틀로 통합합니다. 이미 포함된 내용은 유지하고 Title ID 및 버전을 검사합니다. 원본과 개별 파일은 그대로 보존합니다.');note.setWordWrap(True);f.addRow(note)
        ok=d.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok)
        def changed():ok.setEnabled(bool(update.currentData() or dlc.currentData()))
        update.currentIndexChanged.connect(changed);dlc.currentIndexChanged.connect(changed);changed()
        if d.exec()!=QDialog.DialogCode.Accepted:return
        bid,uid,did=base.currentData(),update.currentData(),dlc.currentData()
        self.set_slot_tab(id,'original');self.run(lambda s:s.apply_wua_addons(id,bid,uid,did),'Wii U 업데이트/DLC 통합 중…')
    def apply_update_rom(self,id):
        bases=self.store.patch_sources(id,False);updates=[b for b in self.store.bundles(id,'update') if self.store.status(b)==2]
        if not bases or not updates:return
        d,f=form_dialog(self,'3DS 업데이트 적용');a=QComboBox();u=QComboBox()
        for b in bases:a.addItem(self.store.bundle_files(b)[0].name,b['id'])
        for b in updates:
            p=self.store.bundle_files(b)[0]
            try:_,v,mode=ctr_update_metadata(p)
            except (ValueError,OSError):continue
            u.addItem(p.name+f' · v{v}'+(' · 암호화' if mode!='plain' else ''),b['id'])
        if not u.count():return self.error('지원되는 업데이트 CIA가 없습니다.')
        f.addRow('원본',a);f.addRow('업데이트',u)
        note=QLabel('본편과 업데이트의 암호화 키는 각각 입력합니다. 원본은 보존되고 업데이트 적용판이 별도 생성됩니다. 3DS DLC CIA는 별도 설치 타이틀이므로 본편에 합치지 않습니다.');note.setWordWrap(True);f.addRow(note)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        base,update=a.currentData(),u.currentData()
        basepath=self.store.bundle_files(next(b for b in bases if b['id']==base))[0]
        upath=self.store.bundle_files(next(b for b in updates if b['id']==update))[0]
        try:
            base_mode=ctr_base_mode(basepath);_,_,mode=ctr_update_metadata(upath)
            base_keys=self.ctr_key_dialog(basepath,base_mode,'본편')
            if base_keys is None:return
            keys=self.ctr_key_dialog(upath,mode,'업데이트')
            if keys is None:return
        except Exception as e:return self.error(e)
        self.set_slot_tab(id,'original')
        self.run(lambda s:s.apply_ctr_update(id,base,update,keys if mode!='plain' else None,base_keys),'3DS 업데이트 적용 중…')
    def seeddb_guide(self,required_title=None):
        d=QDialog(self);d.setWindowTitle('3DS 추가 복호화 자료 등록');d.resize(600,400);layout=QVBoxLayout(d)
        current=Path(self.store.data)/'3DSKeys'/'seeddb.bin'
        entries={}
        try:
            if current.is_file():entries=ctr_seeddb_entries(current)
        except (ValueError,OSError):pass
        builtin=ctr_builtin_seeddb()
        info=QLabel(f'기본 내장: {len(builtin):,}개 · 추가 등록: {len(entries):,}개 · 전체 고유 Title ID: {len(set(builtin)|set(entries)):,}개');info.setWordWrap(True);layout.addWidget(info)
        if required_title is not None:
            target=QLabel(f'필요한 Title ID: {required_title:016X}\n기존 파일에 해당 항목이 없거나 검증되지 않았습니다. 다른 올바른 파일을 선택하세요.');target.setWordWrap(True);target.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);layout.addWidget(target)
        guide=QLabel('일부 3DS 게임은 Boot9 외에 게임별 seed가 필요합니다. 기본 내장 자료에 해당 게임이 없을 때만 추가 등록이 필요합니다. 이미 보유한 seeddb.bin을 등록하거나, 본인 3DS의 GodMode9에서 HOME → More... → Build support files 메뉴를 이용해 seeddb.bin을 생성하세요. 생성된 파일을 PC로 옮긴 후 등록하면 됩니다. 해당 게임의 seed가 포함되어 있어야 합니다.');guide.setWordWrap(True);layout.addWidget(guide)
        layout.addWidget(button('GodMode9 공식 안내',lambda:QDesktopServices.openUrl(QUrl('https://github.com/d0k3/GodMode9#support-file-handling'))))
        status=QLabel('');status.setWordWrap(True);layout.addWidget(status)
        bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel);register=bb.addButton('seeddb.bin 등록',QDialogButtonBox.ButtonRole.ActionRole);layout.addWidget(bb)
        def choose():
            name,_=QFileDialog.getOpenFileName(d,'seeddb.bin 선택','','Seed DB (*.bin);;모든 파일 (*)')
            if not name:return
            try:count=ctr_register_seeddb(name,self.store.data,required_title)
            except (ValueError,OSError) as e:status.setText(str(e));return
            self.statusBar().showMessage(f'seeddb 등록 완료 · {count}개 항목',7000);d.accept()
        register.clicked.connect(choose);bb.rejected.connect(d.reject)
        return d.exec()==QDialog.DialogCode.Accepted
    def boot9_guide(self):
        d=QDialog(self);d.setWindowTitle('3DS 복호화 자료 등록');d.resize(610,410);layout=QVBoxLayout(d)
        title=QLabel('Boot9 최초 등록');title.setObjectName('heading');layout.addWidget(title)
        intro=QLabel('Boot9는 3DS의 ARM9 부트 ROM입니다. 암호화된 CIA/3DS 파일을 PC에서 처리하려면 본인 기기에서 추출한 boot9.bin 또는 boot9_prot.bin을 한 번 등록해야 합니다.');intro.setWordWrap(True);layout.addWidget(intro)
        guide=QLabel('준비: boot9strap으로 GodMode9을 실행할 수 있는 3DS\n\n1. 본체 전원을 끄고 START를 누른 채 켜서 GodMode9을 실행합니다.\n2. [M:] MEMORY VIRTUAL에서 boot9.bin을 선택합니다.\n3. A를 눌러 Copy to 0:/gm9/out을 선택합니다.\n4. 전원을 끄고 SD 카드의 gm9/out/boot9.bin을 PC로 복사합니다.\n5. 아래 파일 등록 버튼으로 해당 파일을 선택합니다. 이미 추출해 둔 파일도 사용할 수 있습니다.');guide.setWordWrap(True);guide.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse);layout.addWidget(guide)
        links=QHBoxLayout();links.addWidget(button('시스템 파일 추출 안내',lambda:QDesktopServices.openUrl(QUrl('https://ihaveamac.github.io/dump.html'))));links.addWidget(button('GodMode9 사용 안내',lambda:QDesktopServices.openUrl(QUrl('https://3ds.hacks.guide/ko_KR/godmode9-usage.html'))));layout.addLayout(links)
        note=QLabel('등록된 파일은 이 PC에만 저장됩니다. 이후 SD 카드나 개별 키 입력은 필요 없습니다. OTP 등 다른 시스템 파일은 첨부하지 마세요. 게임별 seed는 기본 내장 데이터베이스에서 자동으로 찾습니다. 내장 자료에 없는 게임만 추가 seeddb.bin 등록이 필요할 수 있습니다.');note.setWordWrap(True);layout.addWidget(note)
        status=QLabel('');status.setWordWrap(True);layout.addWidget(status)
        result={'path':None};bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel);register=bb.addButton('Boot9 파일 등록',QDialogButtonBox.ButtonRole.ActionRole)
        def choose():
            chosen,_=QFileDialog.getOpenFileName(d,'Boot9 파일 선택','','Boot ROM (*.bin);;모든 파일 (*)')
            if not chosen:return
            try:result['path']=ctr_register_boot9(chosen,self.store.data)
            except (ValueError,OSError) as e:status.setText(str(e));return
            d.accept()
        register.clicked.connect(choose);bb.rejected.connect(d.reject);layout.addWidget(bb)
        if d.exec()!=QDialog.DialogCode.Accepted:return None
        return result['path']
    def ctr_key_dialog(self,path,mode,kind):
        if mode=='plain':return {}
        try:material=ctr_local_material(self.store.data)
        except ImportError:raise ValueError('복호화 모듈이 누락되었습니다. 프로그램을 재시작하세요.')
        if material is None:
            material=self.boot9_guide()
            if material is None:return None
        keys={'boot9':str(material),'seeddb':str(Path(self.store.data)/'3DSKeys'/'seeddb.bin')}
        ctr_local_engine(keys)
        return keys
    def decrypt_dlc(self,id,b):
        path=self.store.bundle_files(b)[0]
        try:
            _,_,mode=ctr_cia_metadata(path,dlc=True)
            if mode=='plain':return QMessageBox.information(self,'DLC','이미 복호화된 DLC입니다.')
            keys=self.ctr_key_dialog(path,mode,'DLC')
            if keys is None:return
        except Exception as e:return self.error(e)
        self.set_slot_tab(id,'dlc');self.run(lambda s:s.decrypt_dlc(id,b['id'],keys),'DLC 복호화 및 검증 중…')
    def patch_3ds(self,id):
        sources=[p for b in self.store.patch_sources(id) for p in self.store.bundle_files(b) if p.suffix.lower()=='.cia']
        if not sources:return self.error('내부 파일 교체는 CIA 수동 분해만 지원합니다. IPS/BPS/Xdelta는 전체 ROM 패치 방식을 이용하세요.')
        d,f=form_dialog(self,'3DS 수동 한글판 생성');a=QComboBox()
        for p in sources:a.addItem(p.name,str(p))
        f.addRow('원본 CIA',a)
        note=QLabel('RomFS/ExeFS 교체는 직접 진행합니다. 등록된 패치 파일은 자동 병합하지 않습니다.');note.setWordWrap(True);f.addRow(note)
        fields={}
        for key,length in HASH_LENGTHS.items():
            field=QLineEdit();field.setPlaceholderText(f'선택 · {length}자리 16진수');fields[key]=field;f.addRow('결과 '+key.upper(),field)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        try:expected=expected_hashes({key:field.text() for key,field in fields.items()})
        except ValueError as e:return self.error(e)
        self.manual_cia(id,Path(a.currentData()),expected)
    def analyze_patch(self,b):
        try:types,names=self.store.patch_analysis(b)
        except Exception as e:return self.error(e)
        d=QDialog(self);d.setWindowTitle('한글패치 분석');d.resize(580,420);layout=QVBoxLayout(d)
        note=QLabel('\n'.join(types)+'\n대상 버전과 실제 적용 가능 여부는 패치 설명을 확인하세요. 파일은 변경하지 않습니다.');note.setWordWrap(True);layout.addWidget(note)
        files=QPlainTextEdit();files.setReadOnly(True);files.setPlainText('\n'.join(names));layout.addWidget(files)
        layout.addWidget(button('닫기',d.accept));d.exec()
    def patch_wua(self,id):
        if self.manual_session:return self.show_manual_cia()
        sources=self.store.wua_sources(id)
        if not sources:return self.error('원본 보관함에 WUA 파일을 등록하세요.')
        if self.store.binary_patches(id):
            mode=pick(self,'Wii U 한글판 생성','패치 방식 선택',['WUA 분해 / 수동 적용','IPS/BPS/Xdelta (전체 WUA)'])
            if not mode:return
            if mode.startswith('IPS'):return self.patch(id,wua_binary=True)
        d,f=form_dialog(self,'Wii U 한글판 생성');d.resize(590,240)
        combo=QComboBox()
        for b in sources:combo.addItem(self.store.bundle_files(b)[0].name,b['id'])
        f.addRow('원본 WUA',combo)
        hint=QLabel('WUA를 분해한 뒤 직접 파일을 교체하거나 패처를 실행합니다. 업데이트/DLC 폴더도 유지합니다. Graphic Pack 런타임 패치는 통합하지 않습니다.');hint.setWordWrap(True);f.addRow(hint)
        if d.exec()!=QDialog.DialogCode.Accepted:return
        self.manual_wua(id,combo.currentData())
    def manual_wua(self,id,bid):
        if self.manual_session:return self.show_manual_cia()
        # Use a private temporary directory; the original file is never edited.
        temp=tempfile.TemporaryDirectory(prefix='GameArchiveManualWUA-',dir=self.store.root);work=Path(temp.name);session={}
        state={'temp':temp,'work':work,'session':session,'id':id,'name':self.store.get(id)['name'],'format':'WUA'}
        self.manual_session=state
        def extract(s):session.update(s.prepare_wua(id,bid,work))
        def extracted(ok):
            if not ok:self.finish_manual_cia();return
            self.show_manual_editor(state)
        self.run(extract,'WUA 분해 중…',extracted)
    def show_manual_cia(self):
        if self.manual_session:
            dialog=self.manual_session.get('dialog')
            if dialog and not self.job:dialog.show();dialog.raise_();dialog.activateWindow()
    def finish_manual_cia(self):
        state=self.manual_session
        if not state:return
        self.manual_session=None
        dialog=state.get('dialog')
        if dialog:dialog.hide();dialog.deleteLater()
        panel=state.get('panel')
        if panel:self.statusBar().removeWidget(panel);panel.deleteLater()
        try:state['temp'].cleanup()
        except OSError as e:self.error('임시 작업 폴더 정리 실패: '+str(e))
    def manual_cia(self,id,src,expected):
        if self.manual_session:return self.show_manual_cia()
        try:
            keys=self.ctr_key_dialog(src,ctr_base_mode(src),'본편')
            if keys is None:return
        except Exception as e:return self.error(e)
        temp=tempfile.TemporaryDirectory(prefix='GameArchiveManualCIA-',dir=self.store.root);work=Path(temp.name);session={}
        state={'temp':temp,'work':work,'session':session,'id':id,'name':self.store.get(id)['name'],'expected':expected}
        self.manual_session=state
        def extract(s):
            with ctr_prepared_base(src,keys,work,getattr(s,'progress',None),True) as prepared:
                session.update(ctr_manual_extract(prepared,work,getattr(s,'progress',None)))
        def extracted(ok):
            if not ok:self.finish_manual_cia();return
            self.show_manual_editor(state)
        self.run(extract,'CIA 분해 중…',extracted)
    def show_manual_editor(self,state):
        # Modeless dialog: archive stays usable while the user copies/edits patch files.
        if self.manual_session is not state:return
        edit=state['session']['edit'];fmt=state.get('format','CIA')
        dialog=QDialog(self);dialog.setWindowTitle(fmt+' 수동 한글패치');dialog.setWindowModality(Qt.WindowModality.NonModal);dialog.setModal(False);dialog.resize(600,260)
        state['dialog']=dialog;layout=QVBoxLayout(dialog)
        title=QLabel(state['name']);title.setWordWrap(True);layout.addWidget(title)
        label=QLabel('본편(00050000), 업데이트(0005000e), DLC(0005000c) 타이틀 폴더 안의 code/content/meta를 패치하세요. 업데이트가 같은 파일을 덮어쓸 수 있으므로 패치 설명을 확인하세요. 타이틀 폴더 이름은 변경하지 마세요. 메인 화면 한글패치 탭도 이용할 수 있습니다.' if fmt=='WUA' else '메인 화면의 한글패치 탭을 자유롭게 이용할 수 있습니다. 분해된 폴더에서 패치한 뒤 확인을 누르세요. ExtractedRomFS, ExtractedExeFS, DecryptedExHeader.bin을 수정할 수 있습니다.');label.setWordWrap(True);layout.addWidget(label)
        duplicates=state['session'].get('original',{}).get('duplicates',{})
        if fmt=='WUA' and duplicates:
            warning=QLabel(f'중복 파일 {len(duplicates)}개는 ~wua-duplicate- 이름으로 별도 분해했습니다. 삭제하거나 이름을 변경하지 마세요. 재조립 시 원래 이름 및 순서를 유지합니다.');warning.setWordWrap(True);layout.addWidget(warning)
        field=QLineEdit(str(edit));field.setReadOnly(True);layout.addWidget(field)
        def open_folder():QDesktopServices.openUrl(QUrl.fromLocalFile(str(edit)))
        layout.addWidget(button('작업 폴더 열기',open_folder))
        box=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel)
        box.button(QDialogButtonBox.StandardButton.Ok).setText('확인 · '+fmt+' 재조립')
        box.button(QDialogButtonBox.StandardButton.Cancel).setText('작업 취소')
        def cancel():
            if self.job:return
            if QMessageBox.question(dialog,'작업 취소','분해된 임시 폴더와 수동 수정 내용을 삭제할까요? 등록된 원본과 한글패치 파일은 보존됩니다.')==QMessageBox.StandardButton.Yes:self.finish_manual_cia()
            else:dialog.show()
        def rebuild():
            if self.job:return
            if self.manual_session is not state:return
            if not self.store.get(state['id']):return self.error('작업 대상 게임이 없습니다.')
            dialog.hide()
            def task(s):
                if not s.get(state['id']):raise ValueError('작업 대상 게임이 없습니다.')
                if fmt=='WUA':s.finish_wua(state['id'],state['session'],state['work'])
                else:
                    out=state['work']/'output.cia';out.unlink(missing_ok=True)
                    ctr_manual_rebuild(state['session'],out,state['expected'],getattr(s,'progress',None));s.import_bundle(state['id'],'korean',[out])
            def rebuilt(ok):
                if ok:
                    self.finish_manual_cia();self.set_slot_tab(state['id'],'korean');self.refresh(state['id'])
                else:self.show_manual_cia()
            self.run(task,fmt+' 재조립 중…',rebuilt)
        box.accepted.connect(rebuild);box.rejected.connect(cancel);dialog.rejected.connect(cancel);layout.addWidget(box)
        # Persistent status bar controls restore the dialog even after switching games.
        panel=QWidget();row=QHBoxLayout(panel);row.setContentsMargins(4,2,4,2);row.addWidget(QLabel(fmt+' 수동 편집 중'))
        row.addWidget(button('작업 창 열기',self.show_manual_cia));row.addWidget(button('작업 폴더',open_folder))
        state['panel']=panel;self.statusBar().addPermanentWidget(panel)
        self.set_slot_tab(state['id'],'patch' if 'patch' in self.store.roles(state['id']) else 'original');self.refresh(state['id'])
        dialog.show();open_folder()
    def patch(self,id,wua_binary=False):
        if self.manual_session:return self.show_manual_cia()
        if self.store.get(id)['platform']=='WIIU' and not wua_binary:return self.patch_wua(id)
        if self.store.get(id)['platform']=='3DS':
            if any(p.suffix.lower()=='.cia' for b in self.store.patch_sources(id) for p in self.store.bundle_files(b)):
                files=[p for bundle in self.store.active_patches(id) for p in self.store.bundle_files(bundle)]
                binary_files=self.store.binary_patches(id)
                if not binary_files:return self.patch_3ds(id)
                mode=pick(self,'3DS 패치 방식','패치 방식 선택',['CIA 분해 / 내부 파일 교체','IPS/BPS/Xdelta (전체 ROM)'])
                if not mode:return
                if mode.startswith('CIA'):return self.patch_3ds(id)
            files=[p for bundle in self.store.active_patches(id) for p in self.store.bundle_files(bundle)]
            binary_files=self.store.binary_patches(id)
            binary=bool(binary_files)
            overlay=any(p not in binary_files for p in files)
            if overlay and binary:
                mode=pick(self,'3DS 패치 방식','패치 방식 선택',['내부 파일 교체 (RomFS/ExeFS)','IPS/BPS/Xdelta (전체 ROM)'])
                if not mode:return
                if mode.startswith('내부'):return self.patch_3ds(id)
            elif overlay:return self.patch_3ds(id)
        sources=[p for b in (self.store.wua_sources(id) if wua_binary else self.store.patch_sources(id)) for p in self.store.bundle_files(b) if p.suffix.lower() not in ('.cue','.m3u','.m3u8','.gdi','.ccd','.sub','.zip','.7z','.rar')];patches=self.store.binary_patches(id)
        if not sources or not patches:return self.error('단일 파일 원본 및 IPS/BPS/Xdelta 패치가 필요합니다. 다중 파일 게임 패치는 지원하지 않습니다.')
        d,f=form_dialog(self,'한글판 생성');a=QComboBox();b=QComboBox()
        for p in sources:a.addItem(p.name,str(p))
        for p in patches:b.addItem(p.name,str(p))
        note=QLabel('BPS는 패치에 기록된 원본 크기 및 원본·결과·패치 CRC32를 자동 검증합니다.');note.setWordWrap(True);f.addRow(note)
        d.resize(680,410);f.addRow('원본',a);source_fields={};result_fields={}
        for key in HASH_LENGTHS:
            source_fields[key]=QLineEdit();source_fields[key].setReadOnly(True);f.addRow('원본 '+key.upper(),source_fields[key])
        def refresh_hashes():
            QApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
            try:
                hashes=file_hashes(Path(a.currentData()))
                for key,field in source_fields.items():field.setText(hashes[key])
            finally:QApplication.restoreOverrideCursor()
        a.currentIndexChanged.connect(refresh_hashes);refresh_hashes();f.addRow('패치',b)
        for key,length in HASH_LENGTHS.items():
            result_fields[key]=QLineEdit();result_fields[key].setPlaceholderText(f'선택 · {length}자리 16진수');f.addRow('결과 '+key.upper(),result_fields[key])
        if d.exec()!=QDialog.DialogCode.Accepted:return
        src=Path(a.currentData());pat=Path(b.currentData())
        try:expected=expected_hashes({key:field.text() for key,field in result_fields.items()})
        except ValueError as e:return self.error(e)
        def task(s):
            with tempfile.TemporaryDirectory(prefix='GameArchivePatch-',dir=s.root) as t:
                out=Path(t)/('output'+src.suffix);patch_file(src,pat,out,expected,getattr(s,'progress',None))
                if wua_binary:
                    result=wua_read_content(out,None,getattr(s,'progress',None));s._register_generated_wua(id,'korean',out,result)
                else:s.import_bundle(id,'korean',[out])
        self.set_slot_tab(id,'korean');self.run(task)
    def run(self,fn,message='파일 처리 중…',on_done=None):
        if self.job:return
        self.centralWidget().setEnabled(False);self.statusBar().clearMessage()
        if self.manual_session:
            for key in ('dialog','panel'):
                widget=self.manual_session.get(key)
                if widget:widget.setEnabled(False)
        self.progress_panel=QWidget();layout=QVBoxLayout(self.progress_panel);layout.setContentsMargins(12,5,12,5);layout.setSpacing(4)
        self.progress_label=QLabel(message);self.progress_label.setWordWrap(True);layout.addWidget(self.progress_label)
        self.progress_bar=QProgressBar();self.progress_bar.setRange(0,0);self.progress_bar.setTextVisible(True);layout.addWidget(self.progress_bar)
        self.progress_detail=QLabel('작업 준비 중');layout.addWidget(self.progress_detail)
        self.statusBar().addPermanentWidget(self.progress_panel,1)
        self.progress_stage=None;self.progress_started=time.monotonic()
        j=Job(self.store.root,self.store.data,fn);j.on_done=on_done;self.job=j;j.progress.connect(self.show_progress);j.failed.connect(self.job_error);j.success.connect(lambda:self.statusBar().showMessage('완료',5000));j.finished.connect(self.finished);j.start()
    def job_error(self,message):
        self.statusBar().showMessage('작업 실패',5000)
        if message.startswith('SEEDDB 필요:'):
            match=re.search(r'Title ID ([0-9A-Fa-f]{16})',message)
            d=QMessageBox(self);d.setIcon(QMessageBox.Icon.Warning);d.setWindowTitle('게임별 seed 필요');d.setText(message);d.setStandardButtons(QMessageBox.StandardButton.Ok)
            register=d.addButton('다른 seeddb 등록',QMessageBox.ButtonRole.ActionRole);d.setDefaultButton(QMessageBox.StandardButton.Ok);d.exec()
            if d.clickedButton()==register:self.seeddb_guide(int(match.group(1),16) if match else None)
            return
        self.error(message)

    def show_progress(self,stage,done,total):
        if not self.job:return
        now=time.monotonic()
        if stage!=self.progress_stage or done<getattr(self,'progress_done',0):
            self.progress_stage=stage;self.progress_started=now;self.progress_base=done
        self.progress_done=done;self.progress_label.setText(stage)
        if total>0:
            value=min(1000,max(0,done*1000//total))
            self.progress_bar.setRange(0,1000);self.progress_bar.setValue(value)
            self.progress_bar.setFormat(f'{value/10:.1f}%')
            elapsed=now-self.progress_started;rate=(done-self.progress_base)/elapsed if elapsed>0 else 0
            detail=f'{done/1024**2:,.1f} / {total/1024**2:,.1f} MiB'
            if elapsed>=2 and rate>0 and done<total:
                seconds=int((total-done)/rate)
                detail+=f'  ·  {rate/1024**2:.1f} MiB/s  ·  현재 단계 남은 시간 약 {seconds//60}분 {seconds%60:02d}초'
            self.progress_detail.setText(detail)
        else:
            self.progress_bar.setRange(0,0);self.progress_detail.setText(f'{done/1024**2:,.1f} MiB 처리' if done else '처리 중…')
    def finished(self):
        j=self.job;self.job=None
        self.statusBar().removeWidget(self.progress_panel);self.progress_panel.deleteLater()
        self.centralWidget().setEnabled(True)
        if self.manual_session:
            for key in ('dialog','panel'):
                widget=self.manual_session.get(key)
                if widget:widget.setEnabled(True)
        self.refresh(self.selected);callback=j.on_done;ok=j.ok;j.deleteLater()
        if callback:callback(ok)
    def signature(self):
        rows=[]
        for b in self.store.bundles():
            for p in self.store.bundle_files(b):
                try:
                    st=p.stat();rows.append((str(p),st.st_size,st.st_mtime_ns))
                except OSError:pass
        for code in set(BIOS)|set(BIOS_ZIP):
            for p in self.store.bios_files(code):
                try:
                    st=p.stat();rows.append((str(p),st.st_size,st.st_mtime_ns))
                except OSError:pass
        return tuple(rows)
    def sync(self):
        if self.job or QApplication.activeModalWidget():return
        sig=self.signature()
        if sig!=self.lastsig:self.refresh(self.selected)
    def verify(self):
        bad=[]
        def task(s):
            for b in s.bundles():
                if s.status(b,True)!=2:bad.append(s.get(b['node'])['name']+' / '+ROLES[b['role']])
        def done(ok):
            if ok:QMessageBox.information(self,'무결성 검사','변경 또는 누락:\n'+'\n'.join(bad) if bad else '등록 당시 SHA-256과 일치합니다. 개별 파일의 MD5 / CRC32 / SHA-256 비교는 # 버튼을 사용하세요.')
        self.run(task,'라이브러리 무결성 검사 중…',done)
    def trash_dialog(self):
        d=QDialog(self);d.setWindowTitle('휴지통');d.resize(520,350);l=QVBoxLayout(d);ls=QListWidget();l.addWidget(ls);rows=self.store.bundles(deleted=1);bios=regular_files(self.store.root/'Trash'/'BIOS')
        for b in rows:ls.addItem(self.store.get(b['node'])['name']+' · '+self.store.get(b['node'])['platform']+' · '+ROLES[b['role']]+' · '+next(iter(json.loads(b['manifest'])),''))
        for p in bios:ls.addItem('BIOS · '+p.name)
        def restore():
            i=ls.currentRow()
            if i>=0:
                try:
                    if i<len(rows):self.store.untrash(rows[i]);rows.pop(i)
                    else:self.store.restore_bios(bios[i-len(rows)]);bios.pop(i-len(rows))
                    ls.takeItem(i)
                except Exception as e:self.error(e)
        def empty():
            if self.job:return
            if self.manual_session:
                self.error('수동 편집을 완료하거나 취소한 뒤 휴지통을 비우세요.');return
            if QMessageBox.question(d,'휴지통 비우기','휴지통의 모든 게임 파일과 BIOS를 영구 삭제할까요?\n복구할 수 없습니다. 현재 보관 중인 게임 및 별도 보관된 삭제 항목은 유지됩니다.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)!=QMessageBox.StandardButton.Yes:return
            d.accept()
            self.run(lambda store:store.empty_trash(),'휴지통 비우는 중…')
        bar=QHBoxLayout();bar.addWidget(button('선택 파일 복원',restore));bar.addStretch();bar.addWidget(button('휴지통 비우기',empty));l.addLayout(bar);d.exec()
        if not self.job:self.refresh(self.selected)
    def migrate(self):
        p,_=QFileDialog.getOpenFileName(self,'v0.1 보관소의 archive.sqlite3 선택','','SQLite (*.sqlite3)')
        if p:self.run(lambda s:s.migrate_legacy(p))
    def export_db(self):
        p,_=QFileDialog.getSaveFileName(self,'DB 내보내기','GameArchive.sqlite3','SQLite (*.sqlite3)')
        if p:self.act(lambda:self.store.backup(p))
    def import_db(self):
        if self.manual_session:return self.error('수동 편집을 완료하거나 취소한 뒤 DB를 가져오세요.')
        p,_=QFileDialog.getOpenFileName(self,'DB 가져오기','','SQLite (*.sqlite3)')
        if p and QMessageBox.question(self,'가져오기','현재 등록 정보를 교체합니다. 기존 데이터는 백업합니다. 실제 게임 파일은 이동하지 않습니다.')==QMessageBox.StandardButton.Yes:self.act(lambda:(self.store.restore_db(p),self.store.migrate_rom_names()),'')
    def closeEvent(self,e):
        if self.job:e.ignore();return
        if self.manual_session:
            self.statusBar().showMessage('수동 편집 완료 또는 취소 후 종료하세요.',5000);self.show_manual_cia();e.ignore();return
        if self.update_check and self.update_check.isRunning():
            self.statusBar().showMessage('업데이트 확인 중 · 잠시 후 닫기',2000);e.ignore();return
        try:self.store.backup();self.store.db.close();e.accept()
        except Exception as ex:self.error(ex);e.ignore()

STYLE='''QWidget {background:#212121;color:#ececec;font-family:"Malgun Gothic","Segoe UI",sans-serif;font-size:13px;} QLabel#brand{font-size:21px;font-weight:700;color:#ededed;letter-spacing:1px;} QLabel#heading{font-size:29px;font-weight:700;padding:9px 0;} QLineEdit,QComboBox,QTreeWidget,QListWidget{background:#292929;border:1px solid #414141;border-radius:6px;padding:6px;selection-background-color:#505050;} QTreeWidget{background:#292929;padding:0;outline:0;} QTreeWidget::item{height:29px;border:0;background:#292929;} QTreeWidget::item:selected{background:#383838;color:#ffffff;border:0;outline:0;} QTreeWidget::item:focus{outline:0;} QTreeWidget::item:hover:!selected{background:#292929;} QTreeWidget::branch{background:#292929;border:0;border-image:none;image:none;} QTreeWidget::branch:selected{background:#292929;} QTreeWidget::branch:has-children:closed{image:url(@ASSET@/chevron-right.svg);} QTreeWidget::branch:has-children:open{image:url(@ASSET@/chevron-down.svg);} QPushButton{background:#303030;border:1px solid #454545;border-radius:7px;padding:8px 12px;} QPushButton:hover{background:#414141;} QProgressBar{background:#292929;border:1px solid #454545;border-radius:5px;text-align:center;min-height:20px;} QProgressBar::chunk{background:#656565;border-radius:4px;} QPushButton#archiveOnly:checked{background:#505050;border:1px solid #9c9c9c;} QPushButton:disabled{color:#777;background:#262626;} QPushButton::menu-indicator{image:none;width:0;} QComboBox::drop-down{border:0;width:18px;} QComboBox::down-arrow{image:url(@ASSET@/chevron-down.svg);width:12px;height:12px;} QGroupBox{border:1px solid #444;border-radius:8px;margin-top:15px;padding:12px;} QTabWidget::pane{border:1px solid #414141;border-radius:7px;padding:8px;} QTabBar::tab{background:#292929;padding:10px 15px;border-radius:5px;} QTabBar::tab:selected{background:#464646;color:#fff;} QFrame#drop{border:1px dashed #575757;border-radius:9px;} QFrame#filled{border:0;} QFrame#filecard{border:1px solid #454545;border-radius:8px;background:#292929;} QFrame#filecard QLabel{background:transparent;} QSplitter::handle{background:#383838;width:2px;} QMenu,QAbstractItemView{background:#292929;border:1px solid #444;outline:0;} QMenu::item:selected,QAbstractItemView::item:selected{background:#484848;} QScrollBar:vertical{background:#222;width:10px;} QScrollBar:horizontal{background:#222;height:10px;} QScrollBar::handle{background:#555;border-radius:4px;min-height:25px;min-width:25px;} QScrollBar::add-line,QScrollBar::sub-line{width:0;height:0;}'''.replace('@ASSET@',Path(__file__).parent.as_posix())

APP_ID = 'GameArchive.Desktop'


def taskbar_properties(root):
    launcher = root / 'Game Archive.exe'
    if not launcher.is_file():
        return {}
    # PKEY_AppUserModel_*: set relaunch metadata before the window ID.
    return {2: f'"{launcher}"', 3: f'{launcher},0', 4: 'Game Archive', 5: APP_ID}


def set_taskbar_properties(hwnd, properties):
    """Write the HWND property store. None removes a value before destruction."""
    import ctypes as c
    from uuid import UUID

    class PropertyKey(c.Structure):
        _fields_ = [('fmtid', c.c_ubyte * 16), ('pid', c.c_uint32)]

    class PropVariant(c.Structure):
        # VT_LPWSTR or VT_EMPTY. Reserve the complete PROPVARIANT union.
        _fields_ = [('vt', c.c_ushort), ('reserved', c.c_ushort * 3),
                    ('value', c.c_wchar_p), ('padding', c.c_void_p)]

    fmtid = (c.c_ubyte * 16).from_buffer_copy(UUID('9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3').bytes_le)
    iid = UUID('886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99').bytes_le
    store = c.c_void_p()
    get_store = c.OleDLL('shell32').SHGetPropertyStoreForWindow
    get_store.argtypes = [c.c_void_p, c.c_char_p, c.POINTER(c.c_void_p)]
    get_store(hwnd, iid, c.byref(store))
    table = c.cast(store, c.POINTER(c.POINTER(c.c_void_p)))[0]
    release = c.WINFUNCTYPE(c.c_ulong, c.c_void_p)(table[2])
    try:
        set_value = c.WINFUNCTYPE(c.HRESULT, c.c_void_p, c.POINTER(PropertyKey),
                                  c.POINTER(PropVariant))(table[6])
        for pid, value in properties.items():
            variant = PropVariant()
            if value is not None:
                variant.vt = 31  # VT_LPWSTR, borrowed for SetValue
                variant.value = value
            set_value(store, c.byref(PropertyKey(fmtid, pid)), c.byref(variant))
    finally:
        release(store)


def configure_taskbar(app, window):
    if sys.platform != 'win32':
        return
    props = taskbar_properties(ROOT)
    if not props:
        return
    hwnd = int(window.winId())

    def apply(values):
        try:
            set_taskbar_properties(hwnd, values)
        except OSError as error:
            from PySide6.QtCore import qWarning
            qWarning(f'Game Archive taskbar: {error}')

    apply(props)
    app.aboutToQuit.connect(lambda: apply(dict.fromkeys(reversed(props))))


def main():
    if sys.platform=='win32':
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:pass
    app=QApplication(sys.argv);app.setStyle('Fusion');app.setStyleSheet(STYLE);app.setApplicationName('Game Archive');app.setWindowIcon(QIcon(str(Path(__file__).with_name('archive.ico'))))
    try:
        w=Main()
        configure_taskbar(app, w)
        w.show()
        return app.exec()
    except Exception as e:QMessageBox.critical(None,'시작 실패',str(e));return 1
if __name__=='__main__':sys.exit(main())
