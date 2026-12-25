"""Qt object-level UI smoke tests. Native Windows drag-and-drop still needs manual testing."""
import os,tempfile,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
try:
    from PySide6.QtWidgets import QApplication,QTreeWidgetItemIterator,QPushButton,QLabel
    from app import Main,USER,STYLE,Editor,game_color
except ModuleNotFoundError:
    QApplication=None
@unittest.skipUnless(QApplication,'PySide6 Essentials unavailable')
class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([]);cls.app.setStyle('Fusion');cls.app.setStyleSheet(STYLE)
    def setUp(self):self.t=tempfile.TemporaryDirectory();from pathlib import Path;p=Path(self.t.name);self.w=Main(p/'app',p/'data');self.s=self.w.store
    def tearDown(self):
        from PySide6.QtCore import QCoreApplication,QEvent
        self.w.lastsig=();self.w.timer.stop();self.w.close();self.w.deleteLater()
        QCoreApplication.sendPostedEvents(None,QEvent.Type.DeferredDelete);self.app.processEvents();self.t.cleanup()
    def test_bps_patch_dialog(self):
        from pathlib import Path
        from unittest.mock import patch
        from PySide6.QtWidgets import QDialog,QComboBox
        series=self.s.create('series','BPS');g=self.s.create('game','게임',series,2004,'GBA')
        root=Path(self.t.name);src=root/'test.gba';src.write_bytes(b'abc')
        pat=root/'translation.bps';pat.write_bytes(b'BPS1fixture')
        self.s.import_bundle(g,'original',[src],'일본');self.s.import_bundle(g,'patch',[pat]);self.w.refresh(g)
        self.assertTrue(any(b.text()=='한글판 생성' for b in self.w.findChildren(QPushButton)))
        def inspect(d):
            combos=d.findChildren(QComboBox)
            self.assertTrue(any(c.itemText(i).endswith('.bps') for c in combos for i in range(c.count())))
            self.assertTrue(any('CRC32를 자동 검증' in l.text() for l in d.findChildren(QLabel)))
            return QDialog.DialogCode.Rejected
        with patch.object(QDialog,'exec',inspect):self.w.patch(g)
        self.assertFalse(self.s.bundles(g,'korean'))
    def test_wua_addon_ui(self):
        from pathlib import Path
        from core import wua_pack
        series=self.s.create('series','Wii U');g=self.s.create('game','게임',series,2013,'WIIU')
        root=Path(self.t.name)/'base';base=root/'0005000012345678_v0'
        for part in ('code','content','meta'):(base/part).mkdir(parents=True)
        (base/'code'/'game.rpx').write_bytes(b'fixture');(base/'content'/'a').write_bytes(b'a');(base/'meta'/'meta.xml').write_bytes(b'<menu/>')
        src=Path(self.t.name)/'base.wua';wua_pack(root,src);self.s.import_bundle(g,'original',[src],'일본')
        d=Path(self.t.name)/'update';(d/'meta').mkdir(parents=True);(d/'content').mkdir()
        (d/'meta'/'meta.xml').write_text('<menu><title_id>0005000e12345678</title_id><title_version>32</title_version></menu>')
        (d/'content'/'a').write_bytes(b'update');self.s.import_bundle(g,'update',[d])
        self.w.refresh(g);self.app.processEvents()
        self.assertTrue(any(b.text()=='업데이트 / DLC 적용판 생성' for b in self.w.findChildren(QPushButton)))
        self.assertTrue(any(b.text()=='한글판 생성' for b in self.w.findChildren(QPushButton)))
        self.assertFalse(any(b.text()=='복호화' for b in self.w.findChildren(QPushButton)))
        from unittest.mock import patch
        from PySide6.QtWidgets import QDialog,QComboBox
        from PySide6.QtCore import Qt
        def inspect(dialog):
            combos=dialog.findChildren(QComboBox)
            self.assertEqual(combos[1].itemText(1),'게임 업데이트.wua · v32')
            self.assertEqual(combos[1].itemData(1,Qt.ItemDataRole.ToolTipRole),'0005000e12345678_v32')
            self.assertEqual(combos[1].itemData(1),self.s.bundles(g,'update')[0]['id'])
            return QDialog.DialogCode.Rejected
        with patch.object(QDialog,'exec',inspect):self.w.apply_wua_addons(g)
    def test_wua_folder_drop_routes_to_conversion(self):
        from pathlib import Path
        from unittest.mock import patch
        from PySide6.QtWidgets import QDialog,QComboBox
        series=self.s.create('series','Wii U');g=self.s.create('game','게임',series,2013,'WIIU')
        source=Path(self.t.name)/'folder'
        for part in ('code','content','meta'):(source/part).mkdir(parents=True)
        (source/'code'/'app.xml').write_text('<app><title_id>0005000012345678</title_id><title_version>0000</title_version></app>')
        (source/'code'/'cos.xml').write_text('<app/>')
        (source/'code'/'game.rpx').write_bytes(b'\x7fELF'+bytes(100))
        (source/'meta'/'meta.xml').write_text('<menu><title_id>0005000012345678</title_id><title_version>0</title_version></menu>')
        (source/'content'/'data').write_bytes(b'fixture')
        def accept(d):
            for combo in d.findChildren(QComboBox):
                if combo.findText('일본')>=0:combo.setCurrentText('일본')
            self.assertTrue(any('WUA로 변환' in l.text() for l in d.findChildren(QLabel)))
            return QDialog.DialogCode.Accepted
        def run(task,stage,*args):
            self.assertIn('WUA 변환',stage);task(self.s)
        with patch.object(QDialog,'exec',accept),patch.object(self.w,'run',run):self.w.import_files(g,'original',[str(source)])
        self.assertEqual(self.s.bundle_files(self.s.bundles(g,'original')[0])[0].name,'게임 일본판.wua')
        self.assertTrue((source/'code'/'game.rpx').exists())
    def test_job_progress_coalescing(self):
        from app import Job
        events=[]
        def task(s):
            for i in range(22618):s.progress('파일 '+str(i),i,22618)
        j=Job(self.s.root,self.s.data,task);j.progress.connect(lambda *args:events.append(args));j.run()
        self.assertTrue(j.ok);self.assertLess(len(events),100)
        self.assertEqual(events[-1],('파일 22617',22617,22618))
    def test_completed_parent_with_incomplete_children_color(self):
        from pathlib import Path
        series=self.s.create('series','시리즈');g=self.s.create('game','원작',series,2000,'GBA');v=self.s.create('version','하위',g,2001,'GBA')
        root=Path(self.t.name);p=root/'base.gba';p.write_bytes(b'base');q=root/'child.gba';q.write_bytes(b'child')
        self.s.import_bundle(g,'original',[p],'일본')
        self.s.set_recommendations(g,[g])
        def parent():
            it=QTreeWidgetItemIterator(self.w.tree)
            while it.value():
                if it.value().data(0,USER)==g:return it.value()
                it+=1
            self.fail('missing parent')
        self.w.refresh(g);self.w.tree.collapseAll()
        self.assertEqual(self.s.collect(g),2)
        self.assertEqual(parent().foreground(0).color().name(),'#e6c45c')
        self.assertFalse(parent().isExpanded());self.assertIn('하위 게임 미완료',parent().toolTip(0))
        self.s.import_bundle(v,'original',[q],'일본');self.w.refresh(g)
        self.assertEqual(parent().foreground(0).color().name(),'#77bd96')
        self.assertFalse(parent().isExpanded())
        # Linked independent games are also visible as related child rows.
        linked=self.s.create('game','관련 원작',series,2002,'GBA');self.s.link(g,linked)
        self.w.refresh(g)
        self.assertEqual(parent().foreground(0).color().name(),'#e6c45c')
        self.s.update(linked,rom_required=False);self.w.refresh(g)
        self.assertEqual(parent().foreground(0).color().name(),'#77bd96')
        self.assertFalse(parent().isExpanded())
    def test_tree_collapsed_start_and_passive_refresh(self):
        series=self.s.create('series','시리즈')
        sub=self.s.create('subseries','세부 시리즈',series)
        game=self.s.create('game','원작',sub,1990,'NES')
        related=self.s.create('version','이식',game,1995,'SNES')
        other=self.s.create('series','다른 시리즈')
        self.s.create('game','다른 작품',other,1991,'NES')
        self.w.initial_refresh()
        self.assertEqual(self.w.expanded_ids(),set())
        first=self.w.tree.topLevelItem(0)
        if first.data(0,USER)!=series:first=self.w.tree.topLevelItem(1)
        first.setExpanded(True);first.child(0).setExpanded(True)
        self.w.refresh()
        self.assertEqual(self.w.expanded_ids(),{series,sub})
        self.w.tree.collapseAll();self.w.refresh()
        self.assertEqual(self.w.expanded_ids(),set())
        self.w.refresh(related)
        self.assertEqual(self.w.expanded_ids(),{series,sub,game})
        self.w.tree.collapseAll();self.w.refresh(related)
        self.assertEqual(self.w.expanded_ids(),set())
        self.assertEqual(self.w.selected,related)
    def test_tree_search_restores_manual_expansion(self):
        series=self.s.create('series','젤다')
        sub=self.s.create('subseries','세부 시리즈',series)
        game=self.s.create('game','황혼의 공주',sub,2006,'WII')
        other=self.s.create('series','메트로이드')
        self.s.create('game','다른 게임',other,2004,'GBA')
        self.w.refresh()
        for i in range(self.w.tree.topLevelItemCount()):
            item=self.w.tree.topLevelItem(i)
            if item.data(0,USER)==other:item.setExpanded(True)
        self.assertEqual(self.w.expanded_ids(),{other})
        self.w.search.setText('황혼의 공주')
        self.assertTrue({series,sub}<=self.w.expanded_ids())
        self.w.search.clear()
        self.assertEqual(self.w.expanded_ids(),{other})
        self.w.tree.collapseAll();self.w.search.setText('황혼의 공주');self.w.search.clear()
        self.assertEqual(self.w.expanded_ids(),set())
    def test_searchable_additional_platform_picker(self):
        from app import PlatformPicker
        from PySide6.QtCore import Qt
        from unittest.mock import patch
        from PySide6.QtWidgets import QDialog
        editor=Editor(self.w,'game')
        editor.name.setText('동시 출시');editor.year.setText('2017');editor.choose_platform('WIIU')
        editor.add_platform_item('GC')
        def choose(picker):
            self.assertNotIn('WIIU',picker.codes)
            self.assertNotIn('GC',picker.codes)
            picker.query.setText('NSW')
            self.assertIn('NS',[picker.items.item(i).data(USER) for i in range(picker.items.count())])
            item=next(picker.items.item(i) for i in range(picker.items.count()) if picker.items.item(i).data(USER)=='NS')
            item.setCheckState(Qt.CheckState.Checked)
            picker.query.setText('플레이스테이션 4')
            self.assertEqual(picker.items.count(),1)
            self.assertEqual(picker.items.item(0).data(USER),'PS4')
            picker.items.item(0).setCheckState(Qt.CheckState.Checked)
            picker.query.setText('Nintendo Switch')
            self.assertTrue(any(picker.items.item(i).data(USER)=='NS' and picker.items.item(i).checkState()==Qt.CheckState.Checked for i in range(picker.items.count())))
            picker.query.setText('nonexistent-platform')
            self.assertEqual(picker.items.count(),0)
            self.assertTrue(picker.add_button.isEnabled())
            self.assertEqual(picker.selected_codes(),['PS4','NS'])
            return QDialog.DialogCode.Accepted
        with patch.object(PlatformPicker,'exec',choose):editor.add_platform()
        self.assertEqual(editor.values()['platforms'],['GC','WIIU','PS4','NS'])
        with patch.object(PlatformPicker,'exec',return_value=QDialog.DialogCode.Rejected):editor.add_platform()
        self.assertEqual(editor.values()['platforms'],['GC','WIIU','PS4','NS'])
    def test_alias_tree(self):
        series=self.s.create('series','시리즈');a=self.s.create('game','원작 1',series,1986,'NES');b=self.s.create('game','원작 2',series,1987,'NES');c=self.s.create('version','합본',a,1993,'SNES');self.s.link(b,c);self.w.refresh(c)
        it=QTreeWidgetItemIterator(self.w.tree);parents=[]
        while it.value():
            if it.value().data(0,USER)==c:parents.append(it.value().parent().data(0,USER))
            it+=1
        self.assertCountEqual(parents,[a,b]);self.s.update(c,name='합본 수정');self.w.refresh(c)
        it=QTreeWidgetItemIterator(self.w.tree);titles=[]
        while it.value():
            if it.value().data(0,USER)==c:titles.append(it.value().text(0))
            it+=1
        self.assertEqual(len(titles),2);self.assertTrue(all('합본 수정' in x for x in titles))
    def test_dual_role_tree_and_panel(self):
        series=self.s.create('series','젤다');a=self.s.create('game','신들의 트라이포스',series,1991,'SNES')
        b=self.s.create('game','신들의 트라이포스 & 4개의 검',series,2002,'GBA')
        c=self.s.create('version','4개의 검 이식',b,2011,'NDS')
        self.s.link(a,b);self.w.refresh(b);self.app.processEvents()
        it=QTreeWidgetItemIterator(self.w.tree);parents=[];child_counts=[]
        while it.value():
            node=it.value()
            if node.data(0,USER)==b:
                parents.append(node.parent().data(0,USER));child_counts.append(node.childCount())
            it+=1
        self.assertCountEqual(parents,[series,a]);self.assertCountEqual(child_counts,[0,1])
        self.assertTrue(any(x.text()=='연결된 원작' for x in self.w.findChildren(QLabel)))
        self.assertTrue(any(x.text()=='관련 작품' for x in self.w.findChildren(QLabel)))
        self.assertTrue(any('추천 버전' in x.text() and x.isVisibleTo(self.w) for x in self.w.findChildren(QPushButton)))
    def test_switch_platform_labels(self):
        series=self.s.create('series','스위치');g=self.s.create('game','게임',series,2025,'NSW2')
        self.w.refresh(g)
        self.assertIn('NS2',self.w.tree.currentItem().text(0))
        self.assertNotIn('NSW2',self.w.tree.currentItem().text(0))
        editor=Editor(self.w,'game',self.s.get(g))
        self.assertEqual(editor.platform.text(),'닌텐도 스위치 2 (NS2)')
        editor.platform.setText('NSW2');editor.validate()
        self.assertEqual(editor.values()['platform'],'NS2')
        self.assertNotIn('닌텐도 스위치 (NSW)',editor.alias_map)
    def test_date_editor(self):
        series=self.s.create('series','시리즈');g=self.s.create('game','원작',series,1991,'NES');self.s.update(g,month=11,day=1,date_precision=2);e=Editor(self.w,'game',self.s.get(g));self.assertEqual(e.month.text(),'11');self.assertEqual(e.day.text(),'');self.w.refresh(g);self.assertTrue(any('1991.11.XX' in x.text() for x in self.w.findChildren(QLabel)))
    def test_recommendations_and_editor(self):
        series=self.s.create('series','시리즈');a=self.s.create('game','원작',series,1986,'NES');b=self.s.create('version','합본',a,1993,'SNES');self.s.set_recommendations(a,[a,b]);self.w.refresh(a)
        self.assertTrue(self.w.tree.topLevelItem(0).font(0).bold())
        self.assertTrue(any('추천 버전 (2)' in x.text() for x in self.w.findChildren(QPushButton)))
        self.w.refresh(b);self.app.processEvents()
        self.assertFalse(any('추천 버전 (' in x.text() and x.isVisibleTo(self.w) for x in self.w.findChildren(QPushButton)))
        e=Editor(self.w,'game',self.s.get(a));self.assertFalse(hasattr(e,'official'));self.assertFalse(hasattr(e,'fan'));self.assertFalse(e.no_rom.isChecked());e.no_rom.setChecked(True);self.assertFalse(e.values()['rom_required'])
        self.assertEqual(game_color(2,False),'#ececec');self.assertEqual(game_color(0,False),'#e47b7b');self.assertEqual(game_color(0,True),'#77bd96')
    def test_progress_ui(self):
        from PySide6.QtWidgets import QProgressBar
        from PySide6.QtCore import QEventLoop,QTimer
        import threading
        gate=threading.Event()
        def task(store):
            store.progress('RVZ → ISO 변환',50,100)
            gate.wait(5)
        self.w.run(task)
        loop=QEventLoop();QTimer.singleShot(200,loop.quit);loop.exec()
        try:
            self.assertEqual(self.w.progress_bar.value(),500);self.assertEqual(self.w.progress_bar.format(),'50.0%')
            self.w.show_progress('등록 중',0,0);self.assertEqual(self.w.progress_bar.maximum(),0)
        finally:
            job=self.w.job;gate.set()
            if job:job.wait(5000)
            self.app.processEvents()
    def test_boot9_prompt_only_when_missing(self):
        # Test dialog routing without replacing methods on a live Qt QObject.
        from unittest.mock import patch,Mock
        from types import SimpleNamespace
        from pathlib import Path
        path=Path(self.t.name)/'boot9.bin'
        owner=SimpleNamespace(store=SimpleNamespace(data=self.s.data),boot9_guide=Mock(return_value=path))
        with patch('app.ctr_local_material',return_value=None),patch('app.ctr_local_engine'):
            self.assertEqual(Main.ctr_key_dialog(owner,Path('test.cia'),'plain','본편'),{})
            owner.boot9_guide.assert_not_called()
            self.assertEqual(Main.ctr_key_dialog(owner,Path('test.cia'),'cia','본편'),{'boot9':str(path),'seeddb':str(Path(self.s.data)/'3DSKeys'/'seeddb.bin')})
            owner.boot9_guide.assert_called_once()
        owner.boot9_guide.reset_mock()
        with patch('app.ctr_local_material',return_value=path),patch('app.ctr_local_engine'):
            self.assertEqual(Main.ctr_key_dialog(owner,Path('test.cia'),'cia','본편'),{'boot9':str(path),'seeddb':str(Path(self.s.data)/'3DSKeys'/'seeddb.bin')})
            owner.boot9_guide.assert_not_called()
        owner.boot9_guide.return_value=None
        with patch('app.ctr_local_material',return_value=None),patch('app.ctr_local_engine') as engine:
            self.assertIsNone(Main.ctr_key_dialog(owner,Path('test.cia'),'cia','본편'))
            engine.assert_not_called()
    def test_manual_cia_editor_modeless(self):
        from pathlib import Path
        from unittest.mock import patch
        from types import SimpleNamespace
        from PySide6.QtCore import Qt
        series=self.s.create('series','CIA 시리즈')
        game=self.s.create('game','수동 테스트',series,2015,'3DS')
        self.s.add_tab(game,'patch')
        tmp=tempfile.TemporaryDirectory(dir=self.t.name);work=Path(tmp.name);edit=work/'CIA_Unpacked';edit.mkdir()
        state={'temp':tmp,'work':work,'session':{'edit':edit},'id':game,'name':'수동 테스트','expected':{}}
        self.w.manual_session=state
        try:
            with patch('app.QDesktopServices.openUrl',return_value=True):
                self.w.show_manual_editor(state)
            self.assertFalse(state['dialog'].isModal())
            self.assertEqual(state['dialog'].windowModality(),Qt.WindowModality.NonModal)
            self.assertTrue(self.w.centralWidget().isEnabled())
            self.assertEqual(self.w.tab,'patch')
            self.w.refresh(game)
            self.assertIs(self.w.manual_session,state)
            self.assertTrue(work.exists())
            self.assertFalse(self.w.close())
        finally:
            self.w.finish_manual_cia()
        self.assertFalse(work.exists())
        self.assertIsNone(self.w.manual_session)
    def test_bios_tab_visibility(self):
        from PySide6.QtWidgets import QTabWidget
        series=self.s.create('series','BIOS 테스트')
        for code,visible in [('3DS',False),('NS',False),('NS2',False),('NES',False),('PS2',True),('GC',True),('CDI',True)]:
            g=self.s.create('game',code,series,2000,code);self.w.refresh(g)
            self.app.processEvents()
            tabs=self.w.findChildren(QTabWidget)
            self.assertEqual(any(t.tabText(i)=='BIOS' for t in tabs if not t.isHidden() for i in range(t.count())),visible,code)
    def test_rom_exempt_blue(self):
        from PySide6.QtWidgets import QListWidget
        series=self.s.create('series','색상 테스트')
        a=self.s.create('game','원작',series,1986,'NES')
        b=self.s.create('game','다른 원작',series,1987,'NES')
        v=self.s.create('version','관련판',a,1993,'SNES')
        self.s.link(b,v);self.s.set_recommendations(a,[a,v])
        self.s.update(a,rom_required=False);self.s.update(v,rom_required=False)
        self.w.refresh(a)
        def colors(nid):
            result=[];it=QTreeWidgetItemIterator(self.w.tree)
            while it.value():
                if it.value().data(0,USER)==nid:result.append(it.value().foreground(0).color().name())
                it+=1
            return result
        self.assertEqual(colors(a),['#79adff'])
        self.assertEqual(colors(v),['#79adff','#79adff'])
        self.assertEqual(colors(b),['#e47b7b'])
        related=[lst.item(i) for lst in self.w.findChildren(QListWidget) for i in range(lst.count()) if lst.item(i).data(USER)==v]
        self.assertTrue(related);self.assertTrue(all(i.foreground().color().name()=='#79adff' for i in related))
        self.s.update(a,rom_required=True);self.w.refresh(a)
        self.assertEqual(colors(a),['#77bd96'])
        self.assertEqual(game_color(2,False,False),'#79adff')
        self.assertEqual(game_color(0,True,False),'#79adff')
    def test_automatic_recommendation_ui(self):
        series=self.s.create('series','자동 추천 테스트');g=self.s.create('game','단독 작품',series,1990,'NES')
        self.w.refresh(g);self.app.processEvents()
        self.assertNotIn('★',self.w.tree.currentItem().text(0))
        self.s.update(g,rom_required=False);self.w.refresh(g);self.app.processEvents()
        self.assertIn('★',self.w.tree.currentItem().text(0))
        self.assertTrue(any(x.text()=='★ 자동 추천' and x.isVisibleTo(self.w) for x in self.w.findChildren(QLabel)))
        self.assertFalse(any('추천 버전' in x.text() and x.isVisibleTo(self.w) for x in self.w.findChildren(QPushButton)))
        v=self.s.create('version','이식판',g,1995,'SNES');self.w.refresh(g);self.app.processEvents()
        self.assertNotIn('★',self.w.tree.currentItem().text(0))
        self.assertTrue(any('추천 버전' in x.text() and x.isVisibleTo(self.w) for x in self.w.findChildren(QPushButton)))
        self.s.delete(v);self.w.refresh(g);self.assertIn('★',self.w.tree.currentItem().text(0))
    def test_clear_nested_widgets(self):
        from PySide6.QtWidgets import QWidget,QVBoxLayout,QHBoxLayout,QTabWidget
        from app import clear
        container=QWidget();layout=QVBoxLayout(container);row=QHBoxLayout();layout.addLayout(row)
        section=QWidget();inner=QVBoxLayout(section);tabs=QTabWidget();inner.addWidget(tabs);row.addWidget(section)
        self.assertEqual(len(container.findChildren(QTabWidget)),1)
        clear(layout)
        self.assertEqual(layout.count(),0)
        self.assertIsNone(section.parent())
        self.assertEqual(len(container.findChildren(QTabWidget)),0)
        self.app.processEvents()
    def test_patch_analysis_button_and_format_hint(self):
        from pathlib import Path
        series=self.s.create('series','Wii U');g=self.s.create('game','게임',series,2013,'WIIU')
        d=Path(self.t.name)/'content';d.mkdir();(d/'file.bin').write_bytes(b'test')
        self.s.import_bundle(g,'patch',[d]);self.w.refresh(g)
        self.assertTrue(any(b.text()=='분석' for b in self.w.findChildren(QPushButton)))
        self.assertIn('WUA',self.w.findChild(QLabel,'platformHeading').toolTip())
    def test_wua_manual_ui(self):
        from pathlib import Path
        from unittest.mock import patch
        from core import wua_pack
        series=self.s.create('series','Wii U');g=self.s.create('game','WUA 게임',series,2013,'WIIU')
        root=Path(self.t.name)/'fixture';base=root/'0005000012345678_v0'
        for part in ('code','content','meta'):(base/part).mkdir(parents=True)
        (base/'code'/'game.rpx').write_bytes(b'fixture')
        (base/'meta'/'meta.xml').write_bytes(b'<menu/>')
        (base/'content'/'text.bin').write_bytes(b'fixture')
        source=Path(self.t.name)/'base.wua';wua_pack(root,source)
        bid=self.s.import_bundle(g,'original',[source],'일본')
        self.w.refresh(g)
        self.assertTrue(any(b.text()=='한글판 생성' for b in self.w.findChildren(QPushButton)))
        tmp=tempfile.TemporaryDirectory(dir=self.t.name);work=Path(tmp.name)
        session=self.s.prepare_wua(g,bid,work)
        state={'temp':tmp,'work':work,'session':session,'id':g,'name':'WUA 게임','format':'WUA'}
        self.w.manual_session=state
        try:
            with patch('app.QDesktopServices.openUrl',return_value=True):self.w.show_manual_editor(state)
            self.assertEqual(state['dialog'].windowTitle(),'WUA 수동 한글패치')
            self.assertFalse(state['dialog'].isModal())
            self.assertTrue(any('WUA 재조립' in b.text() for b in state['dialog'].findChildren(QPushButton)))
            self.assertFalse(self.w.close())
        finally:self.w.finish_manual_cia()
        self.assertFalse(work.exists())
    def test_multiplatform_details_no_rom_checkbox(self):
        from PySide6.QtWidgets import QCheckBox,QSplitter
        series=self.s.create('series','복수 기종 테스트')
        g=self.s.create('game','동시 출시',series,2006,'WII')
        self.s.set_platforms(g,['GC','WII'])
        gc=self.s.platform_rows(g)[0]['id']
        self.s.update(gc,rom_required=False)
        self.w.refresh(g);self.app.processEvents()
        split=self.w.findChild(QSplitter,'platformSplit')
        self.assertEqual(split.count(),2)
        self.assertFalse(any('롬 필요 없음' in c.text() for c in split.findChildren(QCheckBox)))
        self.assertTrue(any(c.text()=='롬 보유 대상 아님' for c in split.widget(0).findChildren(QLabel)))
        self.assertFalse(self.s.get(gc)['rom_required'])
        self.assertTrue(self.s.get(g)['rom_required'])
        editor=Editor(self.w,'game',self.s.get(g))
        self.assertTrue(editor.no_rom.isChecked())
        self.assertIn('롬 필요 없음',editor.no_rom.text())
    def test_editor_platform_rom_flags(self):
        from PySide6.QtCore import Qt
        series=self.s.create('series','면제 테스트')
        g=self.s.create('game','기종별 설정',series,2006,'WII')
        def edit():return Editor(self.w,'game',self.s.get(g))
        def items(e):
            return {item.data(USER):item for item in
                    (e.extra_platforms.item(i) for i in range(e.extra_platforms.count()))}
        e=edit()
        for code in ('NS','GC'):e.add_platform_item(code)
        items(e)['GC'].setCheckState(Qt.CheckState.Checked)
        self.s.update_work(g,**e.values())
        e=edit()
        self.assertEqual(e.values()['platform'],'GC')
        self.assertTrue(e.no_rom.isChecked())
        self.assertEqual(e.values()['extra_rom_required'],{'WII':True,'NS':True})
        for item in items(e).values():item.setCheckState(Qt.CheckState.Checked)
        self.s.update_work(g,**e.values())
        self.assertFalse(self.s.any_rom_required(g))
        self.assertEqual(self.s.collect(g),2)
        e=edit()
        self.assertEqual(e.values()['extra_rom_required'],{'WII':False,'NS':False})
        items(e)['NS'].setCheckState(Qt.CheckState.Unchecked)
        self.s.update_work(g,**e.values())
        self.assertEqual(self.s.collect(g),1)
        self.assertEqual(edit().values()['extra_rom_required'],{'WII':False,'NS':True})

    def test_multiplatform_editor_and_split(self):
        from PySide6.QtWidgets import QSplitter,QTabWidget
        series=self.s.create('series','동시 출시')
        g=self.s.create('game','게임',series,2006,'WII')
        editor=Editor(self.w,'game',self.s.get(g));editor.add_platform_item('GC')
        self.assertEqual(editor.values()['platforms'],['GC','WII'])
        self.s.update_work(g,**editor.values())
        self.w.refresh(g);self.app.processEvents()
        self.assertIn('GC WII',self.w.tree.currentItem().text(0))
        split=self.w.findChild(QSplitter,'platformSplit')
        self.assertIsNotNone(split);self.assertEqual(split.count(),2)
        self.assertEqual([split.widget(i).findChild(QLabel,'platformHeading').text().split()[0] for i in range(2)],['GC','WII'])
        tabs=[split.widget(i).findChild(QTabWidget) for i in range(2)]
        self.assertNotEqual(tabs[0].property('slotId'),tabs[1].property('slotId'))
        self.s.add_tab(tabs[0].property('slotId'),'aux');self.w.refresh(g)
        split=self.w.findChild(QSplitter,'platformSplit')
        tabs=[split.widget(i).findChild(QTabWidget) for i in range(2)]
        self.assertIn('구동 관련 파일',[tabs[0].tabText(i) for i in range(tabs[0].count())])
        self.assertNotIn('구동 관련 파일',[tabs[1].tabText(i) for i in range(tabs[1].count())])
        # Rebuilding the details must remove stale widgets immediately, even before DeferredDelete.
        self.assertEqual(len(self.w.findChildren(QSplitter,'platformSplit')),1)
        self.assertEqual(len(self.w.findChildren(QTabWidget)),2)
        self.s.set_platforms(g,['WII']);self.w.refresh(g)
        self.assertIsNone(self.w.findChild(QSplitter,'platformSplit'))
        self.assertEqual(len(self.w.findChildren(QTabWidget)),1)
        self.assertIn('WII',self.w.tree.currentItem().text(0))
        self.assertNotIn('GC',self.w.tree.currentItem().text(0))
        self.s.set_platforms(g,['GC','WII']);self.w.refresh(g)
        self.assertEqual(self.w.findChild(QSplitter,'platformSplit').count(),2)
    def test_korean_update_tab_ui(self):
        from PySide6.QtWidgets import QTabWidget
        series=self.s.create('series','한글 업데이트 테스트');g=self.s.create('game','3DS 작품',series,2015,'3DS')
        self.s.add_tab(g,'update');self.s.add_tab(g,'korean_update')
        self.w.refresh(g);self.app.processEvents()
        tabs=[t for t in self.w.findChildren(QTabWidget) if not t.isHidden()]
        labels=[t.tabText(i) for t in tabs for i in range(t.count())]
        self.assertIn('업데이트',labels);self.assertIn('한글 업데이트',labels)
        self.s.remove_tab(g,'korean_update');self.w.refresh(g);self.app.processEvents()
        self.assertFalse(any(t.tabText(i)=='한글 업데이트' for t in self.w.findChildren(QTabWidget) if not t.isHidden() for i in range(t.count())))
class TaskbarTests(unittest.TestCase):
    def test_launcher_path(self):
        from app import taskbar_properties
        from pathlib import Path
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder) / '게임 보관함'
            root.mkdir()
            self.assertEqual(taskbar_properties(root), {})
            exe = root / 'Game Archive.exe'
            exe.touch()
            props = taskbar_properties(root)
            self.assertEqual(list(props), [2, 3, 4, 5])
            self.assertEqual(props, {2: f'"{exe}"', 3: f'{exe},0',
                                     4: 'Game Archive', 5: 'GameArchive.Desktop'})

    @unittest.skipUnless(os.name == 'nt', 'Windows shell required')
    def test_native_taskbar_store(self):
        import ctypes as c
        from app import set_taskbar_properties
        # Qt offscreen handles are not HWNDs. Use a hidden native window.
        user = c.WinDLL('user32', use_last_error=True)
        create = user.CreateWindowExW
        create.restype = c.c_void_p
        hwnd = create(0, 'STATIC', 'Archive test', 0, 0, 0, 1, 1, None, None, None, None)
        if not hwnd:
            raise c.WinError(c.get_last_error())
        try:
            props = {2: r'"C:\게임 폴더\Game Archive.exe"', 3: r'C:\게임 폴더\Game Archive.exe,0',
                     4: 'Game Archive', 5: 'GameArchive.Desktop'}
            set_taskbar_properties(hwnd, props)
            set_taskbar_properties(hwnd, dict.fromkeys(reversed(props)))
        finally:
            user.DestroyWindow(c.c_void_p(hwnd))


if __name__=='__main__':unittest.main()
