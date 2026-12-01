"""Qt object-level UI smoke tests. Native Windows drag-and-drop still needs manual testing."""
import os,tempfile,unittest
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
try:
    from PySide6.QtWidgets import QApplication,QTreeWidgetItemIterator,QPushButton,QLabel
    from app import Main,USER,STYLE,Editor
except ModuleNotFoundError:
    QApplication=None
@unittest.skipUnless(QApplication,'PySide6 Essentials unavailable')
class UITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):cls.app=QApplication.instance() or QApplication([]);cls.app.setStyle('Fusion');cls.app.setStyleSheet(STYLE)
    def setUp(self):self.t=tempfile.TemporaryDirectory();from pathlib import Path;p=Path(self.t.name);self.w=Main(p/'app',p/'data');self.s=self.w.store
    def tearDown(self):self.w.close();self.w.deleteLater();self.app.processEvents();self.t.cleanup()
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
    def test_date_editor(self):
        series=self.s.create('series','시리즈');g=self.s.create('game','원작',series,1991,'NES');self.s.update(g,month=11,day=1,date_precision=2);e=Editor(self.w,'game',self.s.get(g));self.assertEqual(e.month.text(),'11');self.assertEqual(e.day.text(),'');self.w.refresh(g);self.assertTrue(any('1991.11.XX' in x.text() for x in self.w.findChildren(QLabel)))
if __name__=='__main__':unittest.main()
