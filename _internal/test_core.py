import unittest,tempfile,datetime
from pathlib import Path
from core import *
from platforms import *
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.base=Path(self.t.name);self.s=Store(self.base/'program',self.base/'metadata');self.series=self.s.create('series','메트로이드');self.game=self.s.create('game','제로 미션',self.series,2004,'GBA');self.src=self.base/'game (Japan) (Rev 1).gba';self.src.write_bytes(b'abcdef')
    def tearDown(self):self.s.db.close();self.t.cleanup()
    def test_hierarchy(self):
        v=self.s.create('version','리메이크',self.game,2010,'NDS');self.s.update(v,recommended=1);self.s.update(self.game,recommended=1);self.assertFalse(self.s.get(v)['recommended']);sub=self.s.create('subseries','하위',self.series);self.s.move(self.game,sub);self.assertTrue(self.s.path(v).exists());self.assertEqual(self.s.get(self.game)['parent'],sub)
        with self.assertRaises(ValueError):self.s.move(sub,sub)
    def test_import_and_date(self):
        b=self.s.import_bundle(self.game,'original',[self.src],'일본','Rev 1');row=self.s.bundles(self.game)[0];p=self.s.bundle_files(row)[0];self.assertEqual(p.name,'제로 미션 일본판.gba');self.assertEqual(datetime.datetime.fromtimestamp(p.stat().st_mtime).year,2004);self.assertEqual(p.read_bytes(),self.src.read_bytes());self.assertEqual(self.s.status(row,True),2)
        with self.assertRaises(ValueError):self.s.import_bundle(self.game,'original',[self.src],'일본')
        p.write_bytes(b'changed');self.assertEqual(self.s.status(row,True),1)
    def test_rename(self):
        self.s.import_bundle(self.game,'original',[self.src],'일본');self.s.update(self.game,name='수정된 이름');p=self.s.bundle_files(self.s.bundles(self.game)[0])[0];self.assertEqual(p.name,'수정된 이름 일본판.gba')
    def test_cue(self):
        g=self.s.create('game','디스크',self.series,1997,'PS1');d=self.base/'discs';d.mkdir()
        for i in (1,2):
            (d/f'Disc{i}.bin').write_bytes(bytes([i])*20);(d/f'Disc{i}.cue').write_text(f'FILE Disc{i}.bin BINARY\n  TRACK 01 MODE1/2352\n')
        (d/'game.m3u').write_text('Disc1.cue\nDisc2.cue\n');self.s.import_bundle(g,'original',[d/'game.m3u'],'일본');b=self.s.bundles(g)[0];self.assertEqual(len(self.s.bundle_files(b)),5);self.assertEqual(self.s.status(b,True),2);self.s.update(g,name='디스크 변경');b=self.s.bundles(g)[0];self.assertEqual(self.s.status(b,True),2)
        self.s.bundle_files(b)[0].unlink();self.assertEqual(self.s.status(b),1)
    def test_trash(self):
        self.s.import_bundle(self.game,'original',[self.src],'일본');b=self.s.bundles(self.game)[0];self.s.trash(b);self.assertFalse(self.s.bundles(self.game));self.s.untrash(self.s.bundles(deleted=1)[0]);self.assertEqual(self.s.collect(self.game),2)
    def test_patch(self):
        p=self.base/'p.ips';p.write_bytes(b'PATCH'+b'\x00\x00\x01\x00\x02ZZ'+b'EOF');out=self.base/'out.gba';result=patch_file(self.src,p,out);self.assertEqual(out.read_bytes(),b'aZZdef');self.assertEqual(result,digest(out,'md5'));self.assertEqual(self.src.read_bytes(),b'abcdef')
        with self.assertRaises(ValueError):patch_file(self.src,p,self.base/'bad.gba','0'*32)
        self.assertFalse((self.base/'bad.gba').exists())
    def test_backup(self):
        p=self.base/'backup.sqlite3';self.s.backup(p);self.s.create('series','다른 시리즈');self.s.restore_db(p);self.assertEqual(len(self.s.children()),1);self.assertFalse((self.s.root/'Library.sqlite3').exists())
    def test_pc_and_platform(self):
        pc=self.s.create('game','PC 게임',self.series,2020,'PC')
        with self.assertRaises(ValueError):self.s.import_bundle(pc,'original',[self.src],'일본')
        self.assertIn('게임보이',search('GBA'));self.assertEqual(guess([self.src.name]),('일본','Rev 1'))
    def test_bios(self):
        p=self.base/'gba_bios.bin';p.write_bytes(b'not real firmware');
        with self.assertRaises(ValueError):self.s.import_bios('GBA',[p])
        self.assertFalse(self.s.bios_present('GBA'));self.assertEqual(len(self.s.bios_files('GBA')),0)
    def test_shared_remake(self):
        other=self.s.create('game','작품 2',self.series,2005,'GBA');v=self.s.create('version','1+2 합본',self.game,2010,'GBA');self.s.link(other,v);self.s.recommend(self.game,v);self.s.recommend(other,other)
        self.assertEqual(self.s.recommended(self.game),v);self.assertEqual(self.s.recommended(other),other);self.assertEqual({x['id'] for x in self.s.bases(v)},{self.game,other});self.assertEqual(self.s.family(other)[1]['id'],v)
        self.s.import_bundle(v,'original',[self.src],'일본');self.assertEqual(len(self.s.bundles(v)),1)
        self.s.delete(self.game);self.assertEqual(self.s.get(v)['parent'],other);self.assertEqual(self.s.status(self.s.bundles(v)[0],True),2);self.assertEqual(len(self.s.bases(v)),1)
    def test_unlink_shared(self):
        other=self.s.create('game','작품 2',self.series,2005,'GBA');v=self.s.create('version','합본',self.game,2010,'GBA');self.s.link(other,v);self.s.recommend(self.game,v);self.s.unlink(self.game,v);self.assertIsNone(self.s.recommended(self.game));self.assertEqual(self.s.get(v)['parent'],other);self.assertTrue(self.s.path(v).is_dir())
        with self.assertRaises(ValueError):self.s.unlink(other,v)
        self.s.delete(v);self.assertEqual(len(self.s.family(other)),1)
    def test_full_date(self):
        self.s.update(self.game,year=2004,month=2,day=29);self.s.import_bundle(self.game,'original',[self.src],'일본');p=self.s.bundle_files(self.s.bundles(self.game)[0])[0];self.assertEqual(datetime.datetime.fromtimestamp(p.stat().st_mtime).date(),datetime.date(2004,2,29));self.s.update(self.game,month=7,day=3);self.assertEqual(datetime.datetime.fromtimestamp(p.stat().st_mtime).date(),datetime.date(2004,7,3))
        with self.assertRaises(ValueError):self.s.update(self.game,month=2,day=30)
        self.assertEqual(self.s.get(self.game)['month'],7)
        self.s.update(self.game,name='새 이름');p=self.s.bundle_files(self.s.bundles(self.game)[0])[0];self.assertEqual(datetime.datetime.fromtimestamp(p.stat().st_mtime).date(),datetime.date(2004,7,3))
    def test_upgrade_v2(self):
        v=self.s.create('version','이식',self.game,2010,'GBA');self.s.import_bundle(v,'original',[self.src],'일본')
        with self.s.db:
            self.s.db.execute('DROP TABLE recommendations');self.s.db.execute('DROP TABLE related');self.s.db.execute('ALTER TABLE nodes DROP COLUMN month');self.s.db.execute('ALTER TABLE nodes DROP COLUMN day');self.s.db.execute('UPDATE nodes SET recommended=1 WHERE id=?',(v,))
        self.s.db.close();self.s=Store(self.base/'program',self.base/'metadata');self.assertEqual(self.s.recommended(self.game),v);self.assertEqual(self.s.family(self.game)[1]['id'],v);self.assertEqual(self.s.get(v)['month'],1);self.assertEqual(self.s.status(self.s.bundles(v)[0],True),2);self.assertTrue(list((self.s.data/'Backups').glob('*.sqlite3')))
    def test_date_precision(self):
        self.s.update(self.game,month=11,day=1,date_precision=2);self.assertEqual(display_date(self.s.get(self.game)),'2004.11.XX')
        self.s.update(self.game,month=1,day=1,date_precision=3);self.assertEqual(display_date(self.s.get(self.game)),'2004.01.01')
    def test_prune_missing(self):
        self.s.import_bundle(self.game,'original',[self.src],'일본');b=self.s.bundles(self.game)[0];self.s.bundle_files(b)[0].unlink();self.assertEqual(self.s.prune_missing(),1);self.assertFalse(self.s.bundles(self.game));self.assertEqual(self.s.get(self.game)['name'],'제로 미션')
    def test_same_series(self):
        other=self.s.create('series','Other');g=self.s.create('game','Other game',other,2010,'GBA');v=self.s.create('version','Shared',self.game,2012,'GBA')
        self.assertNotIn(v,[x['id'] for x in self.s.link_candidates(g)])
        with self.assertRaises(ValueError):self.s.link(g,v)
    def test_bios_hash_duplicate_trash(self):
        from unittest.mock import patch
        p=self.base/'random.bin';p.write_bytes(b'synthetic fixture only');h=digest(p,'md5')
        with patch.dict(BIOS,{'GBA':[('gba_bios.bin',h)]}):
            self.s.import_bios('GBA',[p,p]);self.s.import_bios('GBA',[p]);self.assertEqual(len(self.s.bios_files('GBA')),1);self.assertTrue(self.s.bios_present('GBA'))
            self.s.trash_bios('GBA',self.s.bios_files('GBA')[0]);self.assertFalse(self.s.bios_present('GBA'));self.s.restore_bios(regular_files(self.s.root/'Trash'/'BIOS')[0]);self.assertTrue(self.s.bios_present('GBA'))
if __name__=='__main__':unittest.main(verbosity=2)
