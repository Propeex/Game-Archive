import unittest,tempfile,datetime
from pathlib import Path
from core import *
from platforms import *
class Tests(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.base=Path(self.t.name);self.s=Store(self.base/'program',self.base/'metadata');self.series=self.s.create('series','메트로이드');self.game=self.s.create('game','제로 미션',self.series,2004,'GBA');self.src=self.base/'game (Japan) (Rev 1).gba';self.src.write_bytes(b'abcdef')
    def tearDown(self):self.s.db.close();self.t.cleanup()
    def test_platform_rom_requirements(self):
        g=self.game
        codes=['GBA','WII','NS','PC']
        def save(extra):
            self.s.update_work(g,platforms=codes,platform='WII',rom_required=False,extra_rom_required=extra)
        save({'GBA':True,'NS':False,'PC':True})
        self.assertEqual([r['platform'] for r in self.s.platform_rows(g) if r['rom_required']],['GBA'])
        self.assertEqual(self.s.collect(g),1)
        save({'GBA':False})
        self.assertEqual(self.s.collect(g),2)
        self.s.db.close()
        self.s=Store(self.base/'program',self.base/'metadata')
        self.assertFalse(self.s.any_rom_required(g))
        save({'NS':True})
        self.assertEqual([r['platform'] for r in self.s.platform_rows(g) if r['rom_required']],['NS'])

    def make_wua_fixture(self,root):
        for title in ('0005000012345678_v0','0005000e12345678_v32','0005000c12345678_v1'):
            for part in ('code','content','meta'):(root/title/part).mkdir(parents=True,exist_ok=True)
            (root/title/'meta'/'meta.xml').write_bytes(b'<menu/>')
            (root/title/'code'/'game.rpx').write_bytes(b'fake rpx')
            (root/title/'content'/'text.bin').write_bytes((title.encode()+bytes(100))*900)
        # Exercise incompressible data, empty file, empty directory and multi-block streaming.
        (root/'0005000012345678_v0'/'content'/'random.bin').write_bytes(os.urandom(WUA_BLOCK+111))
        (root/'0005000012345678_v0'/'content'/'empty.bin').touch()
        (root/'0005000012345678_v0'/'content'/'emptydir').mkdir()
    def test_wua_manual_roundtrip(self):
        game=self.s.create('game','Wii U 게임',self.series,2013,'WIIU')
        root=self.base/'fixture';self.make_wua_fixture(root);src=self.base/'base.wua'
        original=wua_pack(root,src)
        source_hash=digest(src)
        bid=self.s.import_bundle(game,'original',[src],'일본')
        managed=self.s.bundle_files(self.s.bundles(game,'original')[0])[0]
        work=self.base/'manual';work.mkdir()
        session=self.s.prepare_wua(game,bid,work)
        self.assertEqual(session['original'],original)
        self.assertEqual(len(original['titles']),3)
        with self.assertRaisesRegex(ValueError,'수정된 게임 파일이 없습니다'):self.s.finish_wua(game,session,work)
        target=session['edit']/'0005000e12345678_v32'/'content'/'text.bin';target.write_bytes(b'Korean translation')
        result=self.s.finish_wua(game,session,work)
        translated=self.s.bundles(game,'korean')[0]
        self.assertEqual(translated['id'],result)
        result_archive=self.s.bundle_files(translated)[0];self.assertEqual(result_archive.suffix,'.wua')
        self.assertEqual(result_archive.name,'Wii U 게임.wua')
        output=wua_read_content(result_archive,self.base/'result')
        self.assertEqual(output['titles'],original['titles'])
        self.assertEqual(output['dirs'],original['dirs'])
        changed=('0005000e12345678_v32','content','text.bin')
        self.assertEqual(output['manifest'][changed],hashlib.sha256(b'Korean translation').hexdigest())
        self.assertEqual({k:v for k,v in output['manifest'].items() if k!=changed},{k:v for k,v in original['manifest'].items() if k!=changed})
        self.assertEqual(digest(src),source_hash);self.assertEqual(digest(managed),source_hash)
        self.assertEqual(self.s.status(translated,True),2)
        (session['edit']/'0005000c12345678_v1').rename(session['edit']/'0005000c12345678_v2')
        with self.assertRaisesRegex(ValueError,'타이틀 폴더'):self.s.finish_wua(game,session,work)
        self.assertEqual(len(self.s.bundles(game,'korean')),1)
    def test_wua_corruption_and_path_safety(self):
        root=self.base/'fixture';self.make_wua_fixture(root);src=self.base/'base.wua';wua_pack(root,src)
        data=bytearray(src.read_bytes());data[0]^=1
        bad=self.base/'bad.wua';bad.write_bytes(data)
        with self.assertRaisesRegex(ValueError,'SHA-256'):wua_read_content(bad,self.base/'bad-extract')
        self.assertFalse((self.base/'bad-extract').exists())
        for name in ('..','../escape','C:drive','CON.txt','name.','a\\b'):
            with self.assertRaises(ValueError):wua_safe_name(name)
        # A malicious archive with valid SHA-256 but an unsafe node name must be rejected before extraction.
        import struct
        data=bytearray(src.read_bytes());values=struct.unpack('>12Q32sQII',data[-144:])
        start,length=values[4:6];pos=data.find(b'text.bin',start,start+length)
        self.assertGreaterEqual(pos,0)
        data[pos:pos+8]=b'../a.bin';data[-48:-16]=bytes(32);data[-48:-16]=hashlib.sha256(data).digest()
        bad.write_bytes(data)
        with self.assertRaisesRegex(ValueError,'안전하지 않은'):wua_read_content(bad,self.base/'bad-extract')
        self.assertFalse((self.base/'bad-extract').exists())
    def test_wua_patch_preserves_single_filename_and_folder(self):
        game=self.s.create('game','Wii U 게임',self.series,2013,'WIIU')
        content=self.base/'content';content.mkdir();(content/'text.bin').write_bytes(b'patch')
        self.s.import_bundle(game,'patch',[content])
        b=self.s.bundles(game,'patch')[0]
        self.assertEqual(list(json.loads(b['manifest'])),['content/text.bin'])
    def test_wua_patch_archive_names_and_migration(self):
        g=self.s.create('game','바람의 지휘봉 HD',self.series,2013,'WIIU')
        source=self.base/'WindWakerHD_Kor.zip'
        with zipfile.ZipFile(source,'w') as z:z.writestr('content/translation.bin',b'patch')
        bid=self.s.import_bundle(g,'patch',[source])
        b=self.s.bundles(g,'patch')[0];p=self.s.bundle_files(b)[0]
        self.assertEqual(p.name,'바람의 지휘봉 HD 한글패치.zip')
        self.assertEqual(digest(p),digest(source))
        old=p.with_name(source.name);p.rename(old)
        with self.s.db:self.s.db.execute('UPDATE bundles SET manifest=? WHERE id=?',(json.dumps({old.name:digest(source)}),bid))
        self.s.set_archive_only(self.s.bundles(g,'patch')[0],True)
        self.assertEqual(self.s.migrate_rom_names(),(1,[]))
        b=self.s.bundles(g,'patch')[0]
        self.assertEqual(b['id'],bid);self.assertTrue(self.s.is_archive_only(b))
        self.assertEqual(self.s.bundle_files(b)[0].name,p.name)
        self.assertEqual(self.s.migrate_rom_names(),(0,[]))
        loose=self.base/'text.bin';loose.write_bytes(b'loose')
        self.s.import_bundle(g,'patch',[loose])
        self.s.update(g,name='새 게임명')
        rows=self.s.bundles(g,'patch')
        self.assertEqual(self.s.bundle_files(rows[0])[0].name,'새 게임명 한글패치.zip')
        self.assertEqual(self.s.bundle_files(rows[1])[0].name,'text.bin')
        self.assertEqual(digest(source),digest(self.s.bundle_files(rows[0])[0]))
    def test_wua_zero_title_duplicate_metadata(self):
        # Model the reported layout without using commercial game data.
        import struct
        root=self.base/'zero';title=root/'0000000000000000_v0'
        for part in ('code','content','meta'):(title/part).mkdir(parents=True)
        (title/'code'/'game.rpx').write_bytes(b'fixture rpx')
        (title/'content'/'text.bin').write_bytes(b'original text')
        (title/'meta'/'meta.xml').write_bytes(b'<menu/>')
        (title/'meta'/'iconTex.tga').write_bytes(b'first icon')
        (title/'meta'/'iconTwo.tga').write_bytes(b'second icon different')
        # Build a valid archive, then rewrite the second file's name offset
        # so both metadata nodes have the exact same name, with distinct bytes.
        src=self.base/'duplicate.wua';wua_pack(root,src)
        raw=bytearray(src.read_bytes());footer=struct.unpack('>12Q32sQII',raw[-144:])
        name_off,name_size=footer[4:6];tree_off,tree_size=footer[6:8]
        names=raw[name_off:name_off+name_size]
        a=names.index(b'iconTex.tga')-1;b=names.index(b'iconTwo.tga')-1
        found=0
        for pos in range(tree_off,tree_off+tree_size,16):
            flag=struct.unpack_from('>I',raw,pos)[0]
            if flag==0x80000000|b:
                struct.pack_into('>I',raw,pos,0x80000000|a);found+=1
        self.assertEqual(found,1)
        raw[-48:-16]=bytes(32);raw[-48:-16]=hashlib.sha256(raw).digest();src.write_bytes(raw)
        initial=digest(src);dest=self.base/'unpacked'
        original=wua_read_content(src,dest)
        self.assertEqual(original['titles'],('0000000000000000_v0',))
        self.assertEqual(len(original['duplicates']),1)
        alias=next(iter(original['duplicates']))
        self.assertEqual(original['duplicates'][alias],('iconTex.tga',1))
        self.assertEqual((dest/title.name/'meta'/'iconTex.tga').read_bytes(),b'first icon')
        self.assertEqual(dest.joinpath(*alias).read_bytes(),b'second icon different')
        (dest/title.name/'content'/'text.bin').write_bytes(b'patched')
        out=self.base/'patched.wua';result=wua_pack(dest,out,original=original)
        self.assertEqual(result['duplicates'],original['duplicates'])
        self.assertEqual(result['manifest'][alias],original['manifest'][alias])
        self.assertEqual(result['manifest'][(title.name,'meta','iconTex.tga')],original['manifest'][(title.name,'meta','iconTex.tga')])
        self.assertEqual(result['manifest'][(title.name,'content','text.bin')],hashlib.sha256(b'patched').hexdigest())
        self.assertEqual(digest(src),initial)
        dest.joinpath(*alias).unlink()
        with self.assertRaisesRegex(ValueError,'임시 파일이 삭제'):wua_pack(dest,self.base/'missing.wua',original=original)
        self.assertFalse((self.base/'missing.wua').exists())
    def test_wua_filename_and_migration(self):
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        src=self.base/'arbitrary_name.wua';src.write_bytes(b'fixture')
        self.s.import_bundle(g,'original',[src],'일본')
        b=self.s.bundles(g,'original')[0];p=self.s.bundle_files(b)[0]
        self.assertEqual(p.name,'게임 일본판.wua')
        old=p.with_name('legacy.wua');p.rename(old)
        with self.s.db:self.s.db.execute('UPDATE bundles SET manifest=? WHERE id=?',(json.dumps({old.name:digest(old)}),b['id']))
        self.assertEqual(self.s.migrate_rom_names(),(1,[]))
        b=self.s.bundles(g,'original')[0];self.assertEqual(self.s.bundle_files(b)[0].name,'게임 일본판.wua')
        self.s.update(g,name='새 이름');b=self.s.bundles(g,'original')[0]
        self.assertEqual(self.s.bundle_files(b)[0].name,'새 이름 일본판.wua')
        self.assertEqual(self.s.status(b,True),2);self.assertEqual(src.read_bytes(),b'fixture')
    def test_wua_ascii_case_and_utf8_roundtrip(self):
        root=self.base/'fixture';self.make_wua_fixture(root)
        content=root/'0005000012345678_v0'/'content'
        (content/'straße.bin').write_bytes(b'sharp-s')
        (content/'strasse.bin').write_bytes(b'double-s')
        (content/'한글.bin').write_bytes(b'utf8')
        src=self.base/'names.wua';original=wua_pack(root,src)
        dest=self.base/'unpacked';extracted=wua_read_content(src,dest)
        self.assertEqual(extracted['manifest'],original['manifest'])
        self.assertIn('disk_mapping',extracted)
        paths=extracted['disk_mapping']
        self.assertEqual(len(set(paths.values())),len(paths))
        p=next(p for p,h in original['manifest'].items() if h==hashlib.sha256(b'sharp-s').hexdigest())
        dest.joinpath(*paths[p]).write_bytes(b'edited')
        out=self.base/'edited.wua';result=wua_pack(dest,out,original=extracted)
        self.assertEqual(result['manifest'][p],hashlib.sha256(b'edited').hexdigest())
        self.assertEqual({k:v for k,v in result['manifest'].items() if k!=p},{k:v for k,v in original['manifest'].items() if k!=p})
    def test_patch_analysis_read_only(self):
        g=self.s.create('game','Wii U 게임',self.series,2013,'WIIU')
        d=self.base/'content';d.mkdir();(d/'text.bin').write_bytes(b'translation')
        self.s.import_bundle(g,'patch',[d]);b=self.s.bundles(g,'patch')[0];before=self.s.bundle_files(b)[0].read_bytes()
        types,names=self.s.patch_analysis(b);self.assertTrue(any('수동 적용' in x for x in types))
        self.assertEqual(names,['content/text.bin']);self.assertEqual(self.s.bundle_files(b)[0].read_bytes(),before)
        pat=self.base/'fixture.ips';pat.write_bytes(b'PATCHEOF')
        self.s.import_bundle(g,'patch',[pat]);b=self.s.bundles(g,'patch')[-1]
        self.assertIn('IPS · 바이너리 패치 후보',self.s.patch_analysis(b)[0])
    @unittest.skipUnless(os.environ.get('GAMEARCHIVE_TEST_ZARCHIVE'),'Official ZArchive interoperability job')
    def test_wua_upstream_interop(self):
        exe=os.environ['GAMEARCHIVE_TEST_ZARCHIVE']
        root=self.base/'fixture';self.make_wua_fixture(root)
        official=self.base/'official.wua'
        subprocess.run([exe,str(root),str(official)],check=True,capture_output=True)
        extracted=self.base/'unpacked';original=wua_read_content(official,extracted)
        self.assertEqual(original['manifest'],{p.relative_to(root).parts:digest(p) for p in root.rglob('*') if p.is_file()})
        (extracted/'0005000e12345678_v32'/'content'/'text.bin').write_bytes(b'edited')
        rebuilt=self.base/'rebuilt.wua';result=wua_pack(extracted,rebuilt,original=original)
        checked=self.base/'upstream-extracted'
        subprocess.run([exe,str(rebuilt),str(checked)],check=True,capture_output=True)
        self.assertEqual(result['manifest'],{p.relative_to(checked).parts:digest(p) for p in checked.rglob('*') if p.is_file()})
        self.assertEqual(result['dirs'],{p.relative_to(checked).parts for p in checked.rglob('*') if p.is_dir()})
        self.test_wua_direct_merge_preserves_blocks_and_files()
    def bps_number(self,n):
        # Independent fixture encoder based on the BPS specification.
        data=bytearray()
        while True:
            low=n&127;n>>=7
            if not n:data.append(low|128);return bytes(data)
            data.append(low);n-=1
    def bps_fixture(self,source,target,commands,metadata=b''):
        import struct
        b=b'BPS1'+self.bps_number(len(source))+self.bps_number(len(target))+self.bps_number(len(metadata))+metadata+commands
        b+=struct.pack('<II',zlib.crc32(source),zlib.crc32(target))
        return b+struct.pack('<I',zlib.crc32(b))
    def test_bps_all_actions_and_registration(self):
        source=b'abcdef'+bytes(range(256));prefix=b'abXYZefbcXYZefbcX'
        target=prefix+(prefix*16)[:260]
        n=self.bps_number
        commands=n(4)+n(9)+b'XYZ'+n(6)+n(8)+n(6)+n(11)+n(31)+n(4)+n((259<<2)|3)+n(21)
        self.src.write_bytes(source);p=self.base/'translation.BPS'
        p.write_bytes(self.bps_fixture(source,target,commands,b'M'*130))
        self.s.import_bundle(self.game,'original',[self.src],'일본')
        self.s.import_bundle(self.game,'patch',[p]);bundle=self.s.bundles(self.game,'patch')[0]
        self.assertIn('BPS · 바이너리 패치 후보',self.s.patch_analysis(bundle)[0])
        self.assertTrue(self.s.state(self.game)['patch_ready'])
        managed=self.s.binary_patches(self.game);self.assertEqual(len(managed),1)
        out=self.base/'translated.gba'
        original=self.s.bundle_files(self.s.bundles(self.game,'original')[0])[0]
        patch_file(original,managed[0],out,{'crc32':f'{zlib.crc32(target):08x}'})
        self.assertEqual(out.read_bytes(),target);self.assertEqual(original.read_bytes(),source)
        self.s.import_bundle(self.game,'korean',[out])
        self.assertEqual(self.s.bundle_files(self.s.bundles(self.game,'korean')[0])[0].read_bytes(),target)
        self.assertEqual(self.s.collect(self.game),2)
    def test_bps_crc_and_malformed_rejected(self):
        import struct
        n=self.bps_number;source=self.src.read_bytes();target=b'abcdef'
        valid=self.bps_fixture(source,target,n((len(target)-1)<<2))
        p=self.base/'patch.bps';out=self.base/'out.gba'
        wrong=self.base/'wrong.gba';wrong.write_bytes(b'ABCDEF')
        p.write_bytes(valid)
        with self.assertRaisesRegex(ValueError,'원본 CRC32'):patch_file(wrong,p,out)
        short=self.base/'short.gba';short.write_bytes(b'x')
        with self.assertRaisesRegex(ValueError,'원본 크기'):patch_file(short,p,out)
        self.assertFalse(out.exists())
        broken=bytearray(valid);broken[-1]^=1;p.write_bytes(broken)
        with self.assertRaisesRegex(ValueError,'패치 CRC32'):patch_file(self.src,p,out)
        bad_target=bytearray(valid);bad_target[-8]^=1;bad_target[-4:]=struct.pack('<I',zlib.crc32(bad_target[:-4]));p.write_bytes(bad_target)
        with self.assertRaisesRegex(ValueError,'결과 CRC32'):patch_file(self.src,p,out)
        for commands in (n(3)+n(0),n(25)+b'a',n(26)+n(200),b'\x00'*12,n(20)+n(0)):
            p.write_bytes(self.bps_fixture(source,target,commands))
            with self.assertRaises(ValueError):patch_file(self.src,p,out)
            self.assertFalse(out.exists())
        p.write_bytes(valid)
        with self.assertRaisesRegex(ValueError,'해시 불일치'):patch_file(self.src,p,out,{'crc32':'00000000'})
        self.assertFalse(out.exists());self.assertEqual(self.src.read_bytes(),source)
        out.write_bytes(b'keep')
        with self.assertRaises(FileExistsError):patch_file(self.src,p,out)
        self.assertEqual(out.read_bytes(),b'keep')
    def test_bps_large_overlap_and_internal_3ds(self):
        n=self.bps_number;target=b'Z'*(1024*1024+123);p=self.base/'large.bps';out=self.base/'out.gba'
        p.write_bytes(self.bps_fixture(self.src.read_bytes(),target,n(1)+b'Z'+n(((len(target)-2)<<2)|3)+n(0)))
        patch_file(self.src,p,out);self.assertEqual(out.read_bytes(),target)
        g=self.s.create('game','3DS',self.series,2013,'3DS');internal=self.base/'code.bps';internal.write_bytes(p.read_bytes())
        self.s.import_bundle(g,'patch',[internal])
        self.assertEqual(self.s.binary_patches(g),[])
        self.assertEqual(self.s.bundle_files(self.s.bundles(g,'patch')[0])[0].name,'code.bps')
    def test_gc_n64_extracted_rom_import_and_patch(self):
        game=self.s.create('game','시간의 오카리나 GC',self.series,2002,'GC')
        for i,(ext,header) in enumerate(zip(('.z64','.n64','.v64','.64'),(*N64_ROM_HEADERS,N64_ROM_HEADERS[0]))):
            source=self.base/('gc_extract'+ext);data=header+bytes([i+1])*124;source.write_bytes(data)
            bid=self.s.import_bundle(game,'original',[source],'일본',str(i))
            row=next(b for b in self.s.bundles(game,'original') if b['id']==bid)
            managed=self.s.bundle_files(row)[0]
            self.assertEqual(managed.name,'시간의 오카리나 GC 일본판'+ext)
            self.assertEqual(managed.read_bytes(),data)
            self.assertEqual(source.read_bytes(),data)
            self.assertEqual(self.s.status(row,True),2)
        self.assertEqual(len(self.s.patch_sources(game)),4)
        self.assertEqual(self.s.get(game)['platform'],'GC')
        src=self.s.bundle_files(self.s.patch_sources(game)[0])[0]
        target=src.read_bytes()[:64]+b'Korean'+src.read_bytes()[70:]
        commands=self.bps_number(((len(target)-1)<<2)|1)+target
        patch=self.base/'translation.bps';patch.write_bytes(self.bps_fixture(src.read_bytes(),target,commands))
        out=self.base/'translated.z64';patch_file(src,patch,out)
        self.s.import_bundle(game,'korean',[out])
        kr=self.s.bundle_files(self.s.bundles(game,'korean')[0])[0]
        self.assertEqual(kr.name,'시간의 오카리나 GC.z64')
        self.assertEqual(kr.read_bytes(),target)
        self.assertEqual(self.s.collect(game),2)
    def test_gc_n64_extract_rejects_invalid_header(self):
        game=self.s.create('game','GC',self.series,2002,'GC')
        bad=self.base/'invalid.z64';bad.write_bytes(b'not a ROM'*20)
        with self.assertRaisesRegex(ValueError,'N64 ROM 헤더 오류'):self.s.import_bundle(game,'original',[bad],'일본')
        tiny=self.base/'tiny.64';tiny.write_bytes(N64_ROM_HEADERS[0])
        with self.assertRaisesRegex(ValueError,'N64 ROM 헤더 오류'):self.s.import_bundle(game,'korean',[tiny])
        good=self.base/'good.z64';good.write_bytes(N64_ROM_HEADERS[0]+bytes(124))
        wii=self.s.create('game','Wii',self.series,2006,'WII')
        with self.assertRaises(ValueError):self.s.import_bundle(wii,'original',[good],'일본')
        self.assertFalse(self.s.bundles(game))
    def make_addon(self,root,role,version=1,low='12345678'):
        title=('0005000e' if role=='update' else '0005000c')+low+'_v'+str(version)
        d=root/title;(d/'meta').mkdir(parents=True);(d/'content').mkdir()
        (d/'meta'/'meta.xml').write_text('<menu><title_id>'+title[:16]+'</title_id><title_version>'+str(version)+'</title_version></menu>',encoding='utf8')
        (d/'content'/'data.bin').write_bytes((title+' fixture').encode())
        return title,d
    def test_wua_update_dlc_merge_names_and_preservation(self):
        g=self.s.create('game','Wii U 게임',self.series,2013,'WIIU')
        root=self.base/'base';title=root/'0005000012345678_v0'
        for part in ('code','content','meta'):(title/part).mkdir(parents=True)
        (title/'code'/'game.rpx').write_bytes(b'fixture');(title/'content'/'text.bin').write_bytes(b'base');(title/'meta'/'meta.xml').write_bytes(b'<menu/>')
        src=self.base/'base.wua';wua_pack(root,src);base=self.s.import_bundle(g,'original',[src],'일본')
        ut,ud=self.make_addon(self.base/'update','update',32);dt,dd=self.make_addon(self.base/'dlc','dlc',1)
        upd=self.base/'update.wua';wua_pack(ud.parent,upd,require_base=False)
        self.s.add_tab(g,'update');self.s.add_tab(g,'dlc')
        u=self.s.import_bundle(g,'update',[upd]);d=self.s.import_bundle(g,'dlc',[dd])
        self.assertEqual(self.s.collect(g),1)
        def apply(base,update=None,dlc=None):
            bid=self.s.apply_wua_addons(g,base,update,dlc)
            b=next(b for b in self.s.bundles(g,'original') if b['id']==bid)
            return b,self.s.bundle_files(b)[0]
        up,up_path=apply(base,u);self.assertEqual(up_path.name,'Wii U 게임 일본판 업데이트 적용.wua')
        dl,dl_path=apply(base,None,d);self.assertEqual(dl_path.name,'Wii U 게임 일본판 DLC 적용.wua')
        self.assertEqual(self.s.collect(g),1)
        combined,path=apply(up['id'],None,d);self.assertEqual(path.name,'Wii U 게임 일본판 업데이트, DLC 적용.wua')
        self.assertEqual(self.s.applied_flags(combined),(True,True));self.assertEqual(self.s.collect(g),2)
        self.assertEqual(self.s.wua_sources(g)[0]['id'],combined['id'])
        result=wua_read_content(path,self.base/'combined')
        self.assertEqual(set(result['titles']),{title.name,ut,dt})
        self.assertEqual((self.base/'combined'/ut/'content'/'data.bin').read_bytes(),(ud/'content'/'data.bin').read_bytes())
        self.assertEqual((self.base/'combined'/dt/'content'/'data.bin').read_bytes(),(dd/'content'/'data.bin').read_bytes())
        self.assertEqual((self.base/'combined'/title.name/'content'/'text.bin').read_bytes(),b'base')
        with self.assertRaisesRegex(ValueError,'이미 포함'):self.s.apply_wua_addons(g,combined['id'],u,d)
        self.assertEqual(len(self.s.bundles(g,'original')),4)
        self.assertEqual(digest(src),digest(self.s.bundle_files(self.s.bundles(g,'original')[0])[0]))
        self.s.update(g,name='새 이름');b=next(b for b in self.s.bundles(g,'original') if b['id']==combined['id'])
        self.assertEqual(self.s.bundle_files(self.s.bundles(g,'update')[0])[0].name,'새 이름 업데이트.wua')
        self.assertEqual(self.s.bundle_files(self.s.bundles(g,'dlc')[0])[0].name,'새 이름 DLC.wua')
        self.assertEqual(self.s.bundle_files(b)[0].name,'새 이름 일본판 업데이트, DLC 적용.wua')
        work=self.base/'manual';work.mkdir();session=self.s.prepare_wua(g,b['id'],work)
        (session['edit']/ut/'content'/'data.bin').write_bytes(b'Korean patch')
        kr=self.s.finish_wua(g,session,work);kb=self.s.bundles(g,'korean')[0]
        self.assertEqual(kb['id'],kr);self.assertEqual(self.s.applied_flags(kb),(True,True))
        self.assertEqual(set(wua_read_content(self.s.bundle_files(kb)[0])['titles']),{title.name,ut,dt})
    def test_wua_addon_wrong_title_downgrade_and_role(self):
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        root=self.base/'base';base=root/'0005000012345678_v0'
        for part in ('code','content','meta'):(base/part).mkdir(parents=True)
        (base/'code'/'game.rpx').write_bytes(b'rpx');(base/'meta'/'meta.xml').write_bytes(b'<menu/>');(base/'content'/'a').write_bytes(b'base')
        _,old=self.make_addon(root,'update',32)
        src=self.base/'base.wua';wua_pack(root,src);bid=self.s.import_bundle(g,'original',[src],'북미')
        self.assertEqual(self.s.bundle_files(self.s.bundles(g,'original')[0])[0].name,'게임 북미판 업데이트 적용.wua')
        _,wrong=self.make_addon(self.base/'wrong','update',40,'87654321')
        u=self.s.import_bundle(g,'update',[wrong])
        with self.assertRaisesRegex(ValueError,'Title ID/지역'):self.s.apply_wua_addons(g,bid,u)
        _,lower=self.make_addon(self.base/'lower','update',16)
        u=self.s.import_bundle(g,'update',[lower])
        with self.assertRaisesRegex(ValueError,'낮은'):self.s.apply_wua_addons(g,bid,u)
        _,dlc=self.make_addon(self.base/'dlc','dlc',1)
        with self.assertRaisesRegex(ValueError,'전용 타이틀'):self.s.import_bundle(g,'update',[dlc])
        self.assertEqual(len(self.s.bundles(g,'original')),1)
        self.assertEqual(canonical_name('게임','original','일본',True),'게임 일본판 업데이트 적용')
    def make_wua_decrypted_folder(self,root,title,version,meta_id=None):
        for part in ('code','content','meta'):(root/part).mkdir(parents=True)
        (root/'code'/'app.xml').write_text('<app><title_id>'+title+'</title_id><title_version>'+f'{version:04x}'+'</title_version></app>')
        (root/'code'/'cos.xml').write_text('<app><argstr>game.rpx</argstr></app>')
        (root/'meta'/'meta.xml').write_text('<menu><title_id>'+(meta_id or title)+'</title_id><title_version>'+str(version)+'</title_version></menu>')
        (root/'code'/'game.rpx').write_bytes(b'\x7fELF'+bytes(100))
        (root/'content'/'data.bin').write_bytes((title+str(version)).encode())
        (root/'content'/'empty').mkdir()
        return root
    def test_wua_decrypted_folder_import(self):
        g=self.s.create('game','Wii U 폴더',self.series,2013,'WIIU')
        source=self.make_wua_decrypted_folder(self.base/'downloaded game','0005000012345678',10)
        (source/'content'/'한글.bin').write_bytes(b'Korean filename')
        before={p.relative_to(source).as_posix():digest(p) for p in source.rglob('*') if p.is_file()}
        bid=self.s.import_bundle(g,'original',[source],'일본')
        b=self.s.bundles(g,'original')[0];self.assertEqual(b['id'],bid)
        managed=self.s.bundle_files(b);self.assertEqual(len(managed),1)
        self.assertEqual(managed[0].name,'Wii U 폴더 일본판.wua')
        self.assertEqual(self.s.wua_titles(b),('0005000012345678_v10',))
        unpack=self.base/'unpack';result=wua_read_content(managed[0],unpack)
        self.assertEqual(before,{p.relative_to(unpack/'0005000012345678_v10').as_posix():digest(p) for p in (unpack/'0005000012345678_v10').rglob('*') if p.is_file()})
        self.assertTrue((unpack/'0005000012345678_v10'/'content'/'empty').is_dir())
        self.assertEqual(before,{p.relative_to(source).as_posix():digest(p) for p in source.rglob('*') if p.is_file()})
        self.assertEqual(self.s.status(b,True),2)
        with self.assertRaisesRegex(ValueError,'이미 등록'):self.s.import_bundle(g,'original',[source],'일본')
        (source/'content'/'data.bin').write_bytes(b'Korean patch')
        self.s.import_bundle(g,'korean',[source])
        self.assertEqual(self.s.bundle_files(self.s.bundles(g,'korean')[0])[0].name,'Wii U 폴더.wua')
        self.assertFalse(list(self.s.root.glob('GameArchiveWUAImport-*')))
    def test_wua_folder_combined_and_real_update_metadata(self):
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        root=self.base/'all'
        self.make_wua_decrypted_folder(root/'game','0005000012345678',0)
        self.make_wua_decrypted_folder(root/'update','0005000e12345678',32,'0005000012345678')
        self.make_wua_decrypted_folder(root/'dlc','0005000c12345678',1,'0005000012345678')
        bid=self.s.import_bundle(g,'original',[root],'북미')
        b=self.s.bundles(g,'original')[0];self.assertEqual(b['id'],bid)
        self.assertEqual(self.s.bundle_files(b)[0].name,'게임 북미판 업데이트, DLC 적용.wua')
        self.assertEqual(set(self.s.wua_titles(b)),{'0005000012345678_v0','0005000e12345678_v32','0005000c12345678_v1'})
        upd=self.make_wua_decrypted_folder(self.base/'new update','0005000e12345678',48,'0005000012345678')
        uid=self.s.import_bundle(g,'update',[upd]);self.assertEqual(self.s.wua_titles(self.s.bundles(g,'update')[0]),('0005000e12345678_v48',))
        result=self.s.apply_wua_addons(g,bid,uid)
        newer=next(x for x in self.s.bundles(g,'original') if x['id']==result)
        self.assertEqual(set(self.s.wua_titles(newer)),{'0005000012345678_v0','0005000e12345678_v48','0005000c12345678_v1'})
    def test_wua_folder_rejects_invalid_and_mixed(self):
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        source=self.make_wua_decrypted_folder(self.base/'game','0005000012345678',0)
        (source/'code'/'game.rpx').write_bytes(b'wrong')
        with self.assertRaisesRegex(ValueError,'RPX 실행 파일 헤더'):self.s.import_bundle(g,'original',[source],'일본')
        (source/'code'/'game.rpx').write_bytes(b'\x7fELF'+bytes(100))
        (source/'unexpected.txt').write_text('not part of title')
        with self.assertRaisesRegex(ValueError,'예상하지 않은'):self.s.import_bundle(g,'original',[source],'일본')
        (source/'unexpected.txt').unlink()
        (source/'code'/'app.xml').unlink()
        with self.assertRaisesRegex(ValueError,'app.xml'):self.s.import_bundle(g,'original',[source],'일본')
        nus=self.base/'encrypted';nus.mkdir();(nus/'00000000.app').write_bytes(b'encrypted');(nus/'00000000.h3').write_bytes(b'hash')
        with self.assertRaisesRegex(ValueError,'APP/H3'):self.s.import_bundle(g,'original',[nus],'일본')
        multi=self.base/'mixed';self.make_wua_decrypted_folder(multi/'base','0005000012345678',0);self.make_wua_decrypted_folder(multi/'foreign','0005000e87654321',32,'0005000087654321')
        with self.assertRaisesRegex(ValueError,'Title ID/지역'):self.s.import_bundle(g,'original',[multi],'일본')
        self.assertFalse(self.s.bundles(g));self.assertFalse(list(self.s.root.glob('GameArchiveWUAImport-*')))
    def test_wua_folder_with_install_package_leftovers(self):
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        source=self.make_wua_decrypted_folder(self.base/'mixed game','0005000012345678',0)
        leftovers={'00000000.app':b'encrypted install data','00000001.H3':b'install hash','title.tmd':b'tmd','title.tik':b'ticket','title.cert':b'cert'}
        for name,data in leftovers.items():(source/name).write_bytes(data)
        # Same extension inside a game payload is real data and must survive.
        (source/'content'/'00000000.app').write_bytes(b'internal game asset')
        (source/'content'/'title.tik').write_bytes(b'internal asset')
        before={p.relative_to(source).as_posix():digest(p) for p in source.rglob('*') if p.is_file()}
        bid=self.s.import_bundle(g,'original',[source],'일본')
        b=self.s.bundles(g,'original')[0];self.assertEqual(b['id'],bid)
        result=wua_read_content(self.s.bundle_files(b)[0])
        title='0005000012345678_v0'
        self.assertEqual({p[1:]:h for p,h in result['manifest'].items()},{tuple(Path(p).parts):h for p,h in before.items() if p not in leftovers})
        self.assertEqual(before,{p.relative_to(source).as_posix():digest(p) for p in source.rglob('*') if p.is_file()})
        (source/'unknown.app').write_bytes(b'not a known install package name')
        with self.assertRaisesRegex(ValueError,'예상하지 않은'):self.s.import_bundle(g,'korean',[source])
        (source/'unknown.app').unlink()
        (source/'code'/'game.rpx').unlink()
        with self.assertRaisesRegex(ValueError,'RPX'):self.s.import_bundle(g,'korean',[source])
        self.assertFalse(self.s.bundles(g,'korean'))
    def test_wua_addon_with_install_package_leftovers(self):
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        root=self.base/'group'
        source=self.make_wua_decrypted_folder(root/'base','0005000012345678',0)
        update=self.make_wua_decrypted_folder(root/'update','0005000e12345678',32,'0005000012345678')
        for d in (source,update):
            (d/'00000000.app').write_bytes(b'encrypted')
            (d/'title.tmd').write_bytes(b'metadata')
        bid=self.s.import_bundle(g,'original',[root],'일본')
        b=self.s.bundles(g,'original')[0];self.assertEqual(b['id'],bid)
        self.assertEqual(self.s.applied_flags(b),(True,False))
        result=wua_read_content(self.s.bundle_files(b)[0])
        self.assertFalse(any(len(p)==2 and wua_install_sidecar(p[-1]) for p in result['manifest']))
        uid=self.s.import_bundle(g,'update',[update]);u=self.s.bundles(g,'update')[0]
        self.assertEqual(u['id'],uid)
        self.assertFalse(any(wua_install_sidecar(p.name) for p in self.s.bundle_files(u)))
        self.assertTrue((update/'00000000.app').exists())
        (root/'00000000.app').write_bytes(b'unassociated root package')
        with self.assertRaisesRegex(ValueError,'외부의 파일'):self.s.import_bundle(g,'korean',[root])
        (update/'code'/'app.xml').unlink()
        with self.assertRaises(ValueError):self.s.import_bundle(g,'update',[update])
    def test_wua_addon_folder_direct_pack_and_legacy_conversion(self):
        from unittest.mock import patch
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        source=self.make_wua_decrypted_folder(self.base/'update','0005000e12345678',32,'0005000012345678')
        for i in range(1024):(source/'content'/f'file{i:04d}.bin').write_bytes(str(i).encode())
        before={p.relative_to(source).parts:digest(p) for p in source.rglob('*') if p.is_file()}
        real_copy=shutil.copy2;copied=[]
        def track(src,dst,*args,**kwargs):
            copied.append(Path(src));return real_copy(src,dst,*args,**kwargs)
        with patch('core.shutil.copy2',side_effect=track):
            bid=self.s.import_bundle(g,'update',[source])
        b=self.s.bundles(g,'update')[0];self.assertEqual(b['id'],bid)
        managed=self.s.bundle_files(b);self.assertEqual(len(managed),1)
        self.assertEqual(managed[0].name,'게임 업데이트.wua')
        self.assertEqual(copied,[]) # verified output is moved, not copied
        read=wua_read_content(managed[0],require_base=False)
        self.assertEqual({p[1:]:h for p,h in read['manifest'].items()},before)
        self.assertIn(('0005000e12345678_v32','content','empty'),read['dirs'])
        self.assertEqual(before,{p.relative_to(source).parts:digest(p) for p in source.rglob('*') if p.is_file()})
        # Simulate the pre-v0.9.26 multi-file registration without losing data.
        dlc=self.make_wua_decrypted_folder(self.base/'dlc','0005000c12345678',1,'0005000012345678')
        oldid='1'*32;oldroot=self.s.role_path(g,'dlc')/oldid;oldroot.mkdir(parents=True)
        title='0005000c12345678_v1';shutil.copytree(dlc,oldroot/title)
        manifest={p.relative_to(oldroot).as_posix():digest(p) for p in oldroot.rglob('*') if p.is_file()}
        with self.s.db:
            self.s.db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?,0)',(oldid,g,'dlc','','legacy',json.dumps(manifest)))
            self.s.db.execute('INSERT INTO wua_contents VALUES(?,?)',(oldid,json.dumps([title])))
        old=self.s.bundles(g,'dlc')[0];self.assertTrue(self.s.legacy_wua_addon(old))
        new=self.s.convert_wua_addon(g,oldid);b=self.s.bundles(g,'dlc')[0]
        self.assertEqual(b['id'],new);self.assertEqual(self.s.bundle_files(b)[0].name,'게임 DLC.wua')
        self.assertEqual(wua_read_content(self.s.bundle_files(b)[0],require_base=False)['manifest'],{tuple(Path(p).parts):h for p,h in manifest.items()})
        trashed=self.s.bundles(g,'dlc',deleted=1)[0];self.assertEqual(trashed['id'],oldid)
        self.assertEqual({p.relative_to(self.s.bundle_root(trashed)).as_posix():digest(p) for p in self.s.bundle_files(trashed)},manifest)
        self.assertTrue(dlc.is_dir())
    def test_wua_addon_folder_conversion_failure_preserves_old(self):
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        source=self.make_wua_decrypted_folder(self.base/'update','0005000e12345678',32,'0005000012345678')
        with self.assertRaisesRegex(ValueError,'전용 타이틀'):self.s.import_bundle(g,'dlc',[source])
        oldid='2'*32;root=self.s.role_path(g,'update')/oldid;root.mkdir(parents=True)
        shutil.copytree(source,root/'0005000e12345678_v32')
        manifest={p.relative_to(root).as_posix():digest(p) for p in root.rglob('*') if p.is_file()}
        with self.s.db:self.s.db.execute('INSERT INTO bundles VALUES(?,?,?,?,?,?,0)',(oldid,g,'update','','',json.dumps(manifest)))
        (root/'0005000e12345678_v32'/'content'/'data.bin').write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'SHA-256 불일치'):self.s.convert_wua_addon(g,oldid)
        self.assertTrue(root.is_dir());self.assertEqual(self.s.bundles(g,'update')[0]['id'],oldid)
        self.assertFalse(self.s.bundles(g,'update',deleted=1));self.assertFalse(list(self.s.root.glob('GameArchiveWUAImport-*')))
    def test_wua_verified_hash_and_no_copy_registration(self):
        from unittest.mock import patch
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        src=self.make_wua_decrypted_folder(self.base/'game','0005000012345678',0)
        # Input data is never moved; only verified generated archive is moved.
        with patch('core.shutil.copy2',side_effect=AssertionError('unexpected copy')):
            bid=self.s.import_bundle(g,'original',[src],'일본')
        b=self.s.bundles(g,'original')[0];self.assertEqual(b['id'],bid)
        p=self.s.bundle_files(b)[0];original_sha=digest(p)
        result=wua_read_content(p,expected_sha256=original_sha)
        self.assertEqual(result['archive_sha256'],original_sha)
        self.assertEqual(json.loads(b['manifest']),{p.name:original_sha})
        self.assertTrue((src/'code'/'game.rpx').exists())
        with self.assertRaisesRegex(ValueError,'SHA-256 불일치'):wua_read_content(p,self.base/'wrong',expected_sha256='0'*64)
        self.assertFalse((self.base/'wrong').exists())
        with self.assertRaisesRegex(ValueError,'이미 등록'):self.s.import_bundle(g,'original',[src],'일본')
        work=self.base/'work';work.mkdir()
        with patch('core.digest',side_effect=AssertionError('redundant source hash')):
            session=self.s.prepare_wua(g,bid,work)
        self.assertEqual(session['hash'],original_sha)
        (session['edit']/'0005000012345678_v0'/'content'/'data.bin').write_bytes(b'patched')
        with patch('core.shutil.copy2',side_effect=AssertionError('unexpected copy')):
            kr=self.s.finish_wua(g,session,work)
        kb=self.s.bundles(g,'korean')[0];self.assertEqual(kb['id'],kr)
        self.assertEqual(self.s.status(kb,True),2);self.assertEqual(digest(p),original_sha)
    def test_wua_parallel_reassembly_order_and_readback(self):
        import random
        from unittest.mock import patch
        root=self.base/'parallel';title=root/'0005000012345678_v0'
        for part in ('code','content','meta'):(title/part).mkdir(parents=True)
        (title/'code'/'game.rpx').write_bytes(b'\x7fELF'+bytes(100))
        (title/'meta'/'meta.xml').write_bytes(b'<menu/>')
        rng=random.Random(2468);data=rng.randbytes(2*1024*1024+137)
        # Mix compressible and incompressible blocks, and unaligned file boundaries.
        (title/'content'/'a.bin').write_bytes(data)
        (title/'content'/'b.bin').write_bytes(b'WUA test block'*300000)
        (title/'content'/'c.bin').write_bytes(data[:200003])
        (title/'content'/'empty.bin').write_bytes(b'')
        (title/'content'/'emptydir').mkdir()
        single=self.base/'single.wua';parallel=self.base/'parallel.wua'
        expected={p.relative_to(root).parts:digest(p) for p in root.rglob('*') if p.is_file()}
        begin=time.perf_counter();one=wua_pack(root,single,workers=1);single_time=time.perf_counter()-begin
        progress=[]
        begin=time.perf_counter();many=wua_pack(root,parallel,lambda stage,done,total:progress.append((stage,done,total)),workers=4);parallel_time=time.perf_counter()-begin
        print(f'WUA synthetic reassembly: single={single_time:.3f}s parallel={parallel_time:.3f}s size={parallel.stat().st_size}',flush=True)
        self.assertEqual(one['manifest'],expected);self.assertEqual(many['manifest'],expected)
        self.assertEqual(one,many);self.assertEqual(digest(single),digest(parallel))
        self.assertTrue(any('압축 작업자 4개' in stage for stage,_,_ in progress))
        self.assertEqual(many['archive_sha256'],digest(parallel))
        # Grouped reads must restore precisely the original byte ranges.
        unpack=self.base/'unpacked';got=wua_read_content(parallel,unpack)
        self.assertEqual(got['manifest'],expected)
        self.assertEqual({p.relative_to(unpack).parts:digest(p) for p in unpack.rglob('*') if p.is_file()},expected)
        self.assertTrue((unpack/title.name/'content'/'emptydir').is_dir())
        broken=self.base/'broken.wua'
        with patch('core.wua_read_content',side_effect=ValueError('test readback failure')):
            with self.assertRaisesRegex(ValueError,'test readback'):wua_pack(root,broken,workers=4)
        self.assertFalse(broken.exists())
    def test_wua_direct_merge_preserves_blocks_and_files(self):
        from unittest.mock import patch
        g=self.s.create('game','게임',self.series,2013,'WIIU')
        root=self.base/'base';base=self.make_wua_decrypted_folder(root/'0005000012345678_v0','0005000012345678',0)
        (base/'content'/'big').write_bytes(os.urandom(WUA_BLOCK*3+111))
        (base/'content'/'zero').touch()
        old=self.make_wua_decrypted_folder(root/'0005000e12345678_v16','0005000e12345678',16,'0005000012345678')
        (old/'content'/'old-only').write_bytes(b'old'*WUA_BLOCK)
        src=self.base/'base.wua'
        if os.environ.get('GAMEARCHIVE_TEST_ZARCHIVE'):
            subprocess.run([os.environ['GAMEARCHIVE_TEST_ZARCHIVE'],str(root),str(src)],check=True,capture_output=True)
        else:wua_pack(root,src)
        up=self.make_wua_decrypted_folder(self.base/'update','0005000e12345678',32,'0005000012345678')
        dl=self.make_wua_decrypted_folder(self.base/'dlc','0005000c12345678',1,'0005000012345678')
        bid=self.s.import_bundle(g,'original',[src],'일본');uid=self.s.import_bundle(g,'update',[up]);did=self.s.import_bundle(g,'dlc',[dl])
        paths=[self.s.bundle_files(self.s.bundles(g,role)[0])[0] for role in ('original','update','dlc')]
        before=[digest(p) for p in paths]
        read_archive=wua_read_content;reads=[]
        def verify_without_extraction(source,destination=None,*args,**kwargs):
            self.assertIsNone(destination,'direct merge must not extract files to disk')
            reads.append(Path(source))
            return read_archive(source,destination,*args,**kwargs)
        with patch('core.wua_pack',side_effect=AssertionError('recompression forbidden')),patch('core.wua_read_content',side_effect=verify_without_extraction):
            rid=self.s.apply_wua_addons(g,bid,uid,did)
        self.assertTrue(set(paths)<=set(reads))
        self.assertGreaterEqual(len(reads),4)
        b=next(b for b in self.s.bundles(g,'original') if b['id']==rid);out=self.s.bundle_files(b)[0]
        result=wua_read_content(out)
        expected={}
        for title,folder in ((base.name,base),('0005000e12345678_v32',up),('0005000c12345678_v1',dl)):
            expected.update({(title,*p.relative_to(folder).parts):digest(p) for p in folder.rglob('*') if p.is_file()})
        self.assertEqual(result['manifest'],expected);self.assertEqual([digest(p) for p in paths],before)
        # Actual source compressed frames must be reused, including raw frames.
        def frames(path):
            with path.open('rb') as f:
                _,_,blocks,_,_,_=wua_index(f,require_base=False)
                return {wua_read_exact(f,*block) for block in blocks}
        self.assertTrue(frames(out)<=set.union(*(frames(p) for p in paths)))
        self.assertEqual(self.s.status(b,True),2)
        # A changed registered input must fail without registering another result.
        with paths[1].open('r+b') as stream:
            first=stream.read(1);stream.seek(0);stream.write(bytes([first[0]^1]))
        count=len(self.s.bundles(g,'original'))
        with self.assertRaisesRegex(ValueError,'SHA-256'):self.s.apply_wua_addons(g,bid,uid,did)
        self.assertEqual(len(self.s.bundles(g,'original')),count)
        self.assertEqual(digest(out),result['archive_sha256'])
        if os.environ.get('GAMEARCHIVE_TEST_ZARCHIVE'):
            extracted=self.base/'official-direct'
            subprocess.run([os.environ['GAMEARCHIVE_TEST_ZARCHIVE'],str(out),str(extracted)],check=True,capture_output=True)
            self.assertEqual({p.relative_to(extracted).parts:digest(p) for p in extracted.rglob('*') if p.is_file()},expected)
    def test_read_snapshot_does_not_cache_integrity(self):
        from unittest.mock import patch
        self.s.import_bundle(self.game,'original',[self.src],'일본')
        b=self.s.bundles(self.game,'original')[0];p=self.s.bundle_files(b)[0]
        with patch.object(self.s,'_status_uncached',wraps=self.s._status_uncached) as count:
            with self.s.read_snapshot():
                self.assertEqual(self.s.status(b),2);self.assertEqual(self.s.status(b),2)
                self.assertEqual(count.call_count,1)
                p.write_bytes(b'changed')
                self.assertNotEqual(self.s.status(b,True),2)
            p.unlink();self.assertEqual(self.s.status(b),0)
    def test_import_copy_mismatch_rolls_back(self):
        from unittest.mock import patch
        real=copy_with_sha256
        def corrupt(src,dst,*args):
            h=real(src,dst,*args);dst.write_bytes(b'corrupted');return h
        with patch('core.copy_with_sha256',side_effect=corrupt):
            with self.assertRaisesRegex(ValueError,'복사 결과 SHA-256 불일치'):self.s.import_bundle(self.game,'original',[self.src],'일본')
        self.assertFalse(self.s.bundles(self.game));self.assertFalse(regular_files(self.s.role_path(self.game,'original')))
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
    def test_empty_trash(self):
        self.s.import_bundle(self.game,'original',[self.src],'일본')
        first=self.s.bundles(self.game)[0];self.s.trash(first)
        self.s.import_bundle(self.game,'original',[self.src],'일본')
        active=self.s.bundles(self.game)[0];active_path=self.s.bundle_files(active)[0]
        bios=self.s.root/'Trash'/'BIOS'/'GBA'/'fixture';bios.mkdir(parents=True);(bios/'bios.bin').write_bytes(b'test')
        protected=self.s.root/'_보관된_삭제파일';protected.mkdir(exist_ok=True);(protected/'keep.bin').write_bytes(b'keep')
        self.s.empty_trash()
        self.assertFalse(self.s.bundles(deleted=1))
        self.assertEqual(list((self.s.root/'Trash').iterdir()),[])
        self.assertTrue(active_path.is_file());self.assertTrue((protected/'keep.bin').is_file())
        self.assertEqual(self.s.bundles(self.game)[0]['id'],active['id'])
        self.s.empty_trash()
        conflict=self.s.root/'Trash'/active['id'];conflict.mkdir()
        with self.assertRaises(ValueError):self.s.empty_trash()
        self.assertTrue(active_path.is_file());self.assertTrue(conflict.exists())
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
    def test_switch_platform_alias_migration(self):
        old=self.s.create('game','스위치',self.series,2017,'NS')
        new=self.s.create('version','스위치 2',old,2025,'NS2')
        rom=self.base/'switch.nsp';rom.write_bytes(b'fixture')
        bid=self.s.import_bundle(old,'original',[rom],'일본')
        second=self.s.import_bundle(new,'original',[rom],'일본')
        path=self.s.bundle_files(self.s.bundles(old)[0])[0]
        path2=self.s.bundle_files(self.s.bundles(new)[0])[0]
        self.s.set_recommendations(old,[new])
        self.s.update(new,rom_required=False)
        with self.s.db:
            self.s.db.execute("UPDATE nodes SET platform='NSW' WHERE id=?",(old,))
            self.s.db.execute("UPDATE nodes SET platform='NSW2' WHERE id=?",(new,))
        backup=self.base/'old.sqlite3';self.s.backup(backup)
        self.s.db.close();self.s=Store(self.base/'program',self.base/'metadata')
        self.assertEqual(self.s.get(old)['platform'],'NS')
        self.assertEqual(self.s.get(new)['platform'],'NS2')
        self.assertFalse(self.s.get(new)['rom_required'])
        self.assertEqual(self.s.recommendations(old),{new})
        self.assertEqual(self.s.bundles(old)[0]['id'],bid)
        self.assertEqual(self.s.bundles(new)[0]['id'],second)
        self.assertEqual(self.s.bundle_files(self.s.bundles(old)[0])[0],path)
        self.assertEqual(self.s.bundle_files(self.s.bundles(new)[0])[0],path2)
        self.assertEqual(self.s.status(self.s.bundles(old)[0],True),2)
        self.assertEqual(self.s.status(self.s.bundles(new)[0],True),2)
        self.s.restore_db(backup)
        self.assertEqual(self.s.get(new)['platform'],'NS2')
        self.assertEqual(self.s.get(old)['platform'],'NS')
        self.assertEqual(self.s.status(self.s.bundles(old)[0],True),2)
        self.assertNotIn('NSW',PLATFORMS);self.assertNotIn('NSW2',PLATFORMS)
        self.assertIn('nsw',search('NS'));self.assertIn('nsw2',search('NS2'))
        self.assertEqual(label('NSW2'),'닌텐도 스위치 2 (NS2)')
        self.assertTrue(PLATFORMS['NS2']['keep'])
        self.assertFalse(bios_supported('NS'));self.assertFalse(bios_supported('NS2'))
        self.assertTrue(list((self.s.data/'Backups').glob('*.sqlite3')))
        self.s.update(old,platform='NSW')
        self.assertEqual(self.s.get(old)['platform'],'NS')
        alias=self.s.create('game','구형 약칭',self.series,2017,'NSW')
        self.assertEqual(self.s.get(alias)['platform'],'NS')
    def test_multiplatform_slots(self):
        g=self.s.create('game','동시 출시',self.series,2006,'WII')
        rom=self.base/'test.iso';rom.write_bytes(b'original')
        bid=self.s.import_bundle(g,'original',[rom],'일본')
        original=self.s.bundle_files(self.s.bundles(g)[0])[0]
        self.assertTrue(self.s.automatic_recommendation(g))
        self.s.set_platforms(g,['WII','GC'])
        self.assertEqual(self.s.platform_codes(g),['GC','WII'])
        self.assertEqual(self.s.collect(g),1)
        self.assertFalse(self.s.automatic_recommendation(g))
        gc=self.s.platform_rows(g)[0]['id']
        self.assertEqual(self.s.owner(gc),g)
        self.assertEqual(self.s.children(g),[])
        self.assertEqual(self.s.bundles(gc),[])
        self.assertEqual(self.s.bundle_files(self.s.bundles(g)[0])[0],original)
        self.assertEqual(self.s.bundles(g)[0]['id'],bid)
        self.s.import_bundle(gc,'original',[rom],'일본')
        self.assertEqual(self.s.collect(g),2)
        self.assertTrue(self.s.automatic_recommendation(g))
        self.s.add_tab(gc,'aux')
        self.assertNotIn('aux',self.s.roles(g))
        self.assertFalse(self.s.automatic_recommendation(g))
        self.s.remove_tab(gc,'aux')
        self.s.update(g,name='수정',year=2007)
        self.assertEqual(self.s.get(gc)['name'],'수정')
        self.assertEqual(self.s.get(gc)['year'],2007)
        self.assertEqual(self.s.status(self.s.bundles(gc)[0],True),2)
        with self.assertRaises(ValueError):self.s.set_platforms(g,['GC'])
        b=self.s.bundles(gc)[0];self.s.trash(b)
        self.assertFalse(self.s.automatic_recommendation(g))
        with self.assertRaises(ValueError):self.s.set_platforms(g,['WII'])
        self.s.untrash(self.s.bundles(gc,deleted=1)[0])
        self.s.db.close();self.s=Store(self.base/'program',self.base/'metadata')
        self.assertEqual(self.s.platform_codes(g),['GC','WII'])
        self.assertEqual(self.s.collect(g),2)
        self.s.delete(g)
        self.assertFalse(self.s.db.execute('SELECT 1 FROM nodes WHERE id=?',(gc,)).fetchone())
    def test_multiplatform_empty_slot_and_manual_recommend(self):
        g=self.s.create('game','동시 출시',self.series,2017,'NS')
        self.s.set_platforms(g,['NS','WIIU','NS2'])
        self.assertEqual(self.s.platform_codes(g),['WIIU','NS','NS2'])
        self.assertEqual(self.s.collect(g),0)
        self.s.set_recommendations(g,[g]);self.assertEqual(self.s.recommendations(g),{g})
        self.assertFalse(self.s.automatic_recommendation(g))
        self.s.set_platforms(g,['NS2'])
        self.assertEqual(self.s.platform_codes(g),['NS2'])
        self.assertEqual(self.s.platform_rows(g)[0]['platform'],'NS2')
        self.s.set_platforms(g,['NS','NS2'])
        self.assertEqual(self.s.platform_codes(g),['NS','NS2'])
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
    def test_dual_role_game(self):
        dual=self.s.create('game','합본 겸 원작',self.series,2005,'GBA')
        self.assertIn(dual,[x['id'] for x in self.s.link_candidates(self.game)])
        self.assertIn(self.game,[x['id'] for x in self.s.link_candidates(dual,as_base=False)])
        self.s.link(self.game,dual)
        self.assertEqual(self.s.recommendations(dual),set())
        child=self.s.create('version','후속 이식',dual,2010,'GBA')
        self.s.set_recommendations(self.game,[dual]);self.s.set_recommendations(dual,[child])
        self.s.import_bundle(dual,'original',[self.src],'일본')
        p=self.s.bundle_files(self.s.bundles(dual)[0])[0]
        self.assertEqual(self.s.recommendations(self.game),{dual})
        self.assertEqual(self.s.recommendations(dual),{child})
        self.assertEqual([r['id'] for r in self.s.bases(dual)],[self.game])
        with self.assertRaises(ValueError):self.s.link(dual,self.game)
        with self.assertRaises(ValueError):self.s.link(dual,dual)
        self.s.unlink(self.game,dual)
        self.assertEqual(self.s.get(dual)['parent'],self.series);self.assertTrue(p.is_file())
        self.assertEqual(self.s.recommendations(dual),{child})
        self.s.link(self.game,dual);self.s.delete(self.game)
        self.assertTrue(p.is_file());self.assertEqual(self.s.get(child)['parent'],dual)
        self.assertEqual(self.s.status(self.s.bundles(dual)[0],True),2)
    def test_promote_version_preserves_id_and_files(self):
        v=self.s.create('version','합본',self.game,2005,'GBA')
        other=self.s.create('game','다른 원작',self.series,2006,'GBA')
        self.s.link(other,v);self.s.set_recommendations(self.game,[v])
        bid=self.s.import_bundle(v,'original',[self.src],'일본')
        self.s.promote_version(v)
        self.assertEqual(self.s.get(v)['kind'],'game');self.assertEqual(self.s.get(v)['parent'],self.series)
        self.assertEqual({x['id'] for x in self.s.bases(v)},{self.game,other})
        self.assertEqual(self.s.bundles(v)[0]['id'],bid);self.assertEqual(self.s.status(self.s.bundles(v)[0],True),2)
        self.assertEqual(self.s.recommendations(self.game),{v})
        self.assertEqual(self.s.recommendations(v),{v})
        self.s.db.close();self.s=Store(self.base/'program',self.base/'metadata')
        self.assertEqual(self.s.get(v)['kind'],'game')
        self.s.unlink(self.game,v);self.s.unlink(other,v)
        self.assertEqual(self.s.status(self.s.bundles(v)[0],True),2)
        self.assertEqual(self.s.recommendations(self.game),set())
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
    def test_all_hashes(self):
        p=self.base/'hash.bin';p.write_bytes(b'123456789')
        h=file_hashes(p);self.assertEqual(h['crc32'],'cbf43926');self.assertEqual(h['md5'],'25f9e794323b453885f5181f1b624d0b');self.assertEqual(h['sha256'],hashlib.sha256(b'123456789').hexdigest())
        check_hashes(h,expected_hashes({'crc32':'CBF43926','sha256':h['sha256']}))
        with self.assertRaises(ValueError):check_hashes(h,{'crc32':'00000000'})
        with self.assertRaises(ValueError):expected_hashes({'sha256':'123'})
    def test_patch_hashes(self):
        p=self.base/'p.ips';p.write_bytes(b'PATCH'+b'\x00\x00\x01\x00\x02ZZ'+b'EOF');expected=self.base/'expected.gba';expected.write_bytes(b'aZZdef')
        result=self.base/'output.gba';patch_file(self.src,p,result,file_hashes(expected));self.assertEqual(file_hashes(result),file_hashes(expected))
        bad=self.base/'bad.gba'
        with self.assertRaises(ValueError):patch_file(self.src,p,bad,{'crc32':'00000000'})
        self.assertFalse(bad.exists())
    def test_automatic_recommendation(self):
        base=self.game
        self.assertFalse(self.s.automatic_recommendation(base))
        self.assertEqual(self.s.recommendations(base),set())
        self.s.import_bundle(base,'original',[self.src],'일본')
        self.assertTrue(self.s.automatic_recommendation(base))
        self.assertEqual(self.s.recommendations(base),{base})
        self.assertTrue(self.s.is_recommended(base))
        self.assertFalse(self.s.db.execute('SELECT 1 FROM recommendations WHERE base=?',(base,)).fetchone())
        v=self.s.create('version','이식판',base,2010,'GBA')
        self.assertFalse(self.s.automatic_recommendation(base))
        self.assertEqual(self.s.recommendations(base),set())
        self.s.set_recommendations(base,[v]);self.assertEqual(self.s.recommendations(base),{v})
        self.s.delete(v);self.assertEqual(self.s.recommendations(base),{base})
        v=self.s.create('version','리메이크',base,2011,'GBA')
        self.assertEqual(self.s.recommendations(base),set())
        self.s.set_recommendations(base,[base]);self.s.delete(v)
        v=self.s.create('version','합본',base,2012,'GBA')
        self.assertEqual(self.s.recommendations(base),{base})
    def test_multi_recommendations(self):
        b=self.s.create('game','원작2',self.series,2005,'GBA');v=self.s.create('version','합본',self.game,2010,'GBA');w=self.s.create('version','리마스터',self.game,2011,'GBA');self.s.link(b,v)
        self.s.set_recommendations(self.game,[self.game,v,w]);self.s.set_recommendations(b,[v]);self.assertEqual(self.s.recommendations(self.game),{self.game,v,w});self.assertEqual(self.s.recommendations(b),{v})
        with self.assertRaises(ValueError):self.s.set_recommendations(b,[w])
        with self.assertRaises(ValueError):self.s.set_recommendations(v,[v])
        self.s.unlink(b,v);self.assertEqual(self.s.recommendations(b),set());self.assertEqual(self.s.recommendations(self.game),{self.game,v,w})
    def test_recommendation_migration(self):
        v=self.s.create('version','합본',self.game,2010,'GBA')
        with self.s.db:
            self.s.db.execute('DROP TABLE recommendations');self.s.db.execute('CREATE TABLE recommendations(base TEXT PRIMARY KEY REFERENCES nodes(id) ON DELETE CASCADE,version TEXT REFERENCES nodes(id) ON DELETE CASCADE)');self.s.db.execute('INSERT INTO recommendations VALUES(?,?)',(self.game,v))
        self.s.db.close();self.s=Store(self.base/'program',self.base/'metadata')
        self.assertEqual(self.s.recommendations(self.game),{v});self.s.set_recommendations(self.game,[v,self.game]);self.assertEqual(self.s.recommendations(self.game),{v,self.game})
        self.assertTrue(list((self.s.data/'Backups').glob('*.sqlite3')))
    def test_localization_and_tabs(self):
        self.s.import_bundle(self.game,'original',[self.src],'일본');self.assertEqual(self.s.localization(self.game),(False,False));self.assertEqual(self.s.collect(self.game),2)
        self.s.add_tab(self.game,'patch');self.assertNotEqual(self.s.collect(self.game),2);self.s.remove_tab(self.game,'patch');self.assertNotIn('patch',self.s.roles(self.game))
        pat=self.base/'patch.ips';pat.write_bytes(b'PATCH'+b'EOF');self.s.import_bundle(self.game,'patch',[pat]);self.assertNotEqual(self.s.collect(self.game),2)
        k=self.base/'k.gba';k.write_bytes(b'korean test');self.s.import_bundle(self.game,'korean',[k]);self.assertEqual(self.s.localization(self.game),(False,True));self.assertEqual(self.s.collect(self.game),2)
        aux=self.base/'custom.bin';aux.write_bytes(b'aux');self.s.import_bundle(self.game,'aux',[aux],memo='별도 BIOS 필요');self.assertEqual(self.s.auxiliary_memos(self.game),['별도 BIOS 필요'])
        with self.assertRaises(ValueError):self.s.remove_tab(self.game,'aux')
        row=self.s.bundles(self.game,'aux')[0];self.s.trash(row);self.s.remove_tab(self.game,'aux');self.assertNotIn('aux',self.s.roles(self.game));self.s.untrash(self.s.bundles(deleted=1)[0]);self.assertIn('aux',self.s.roles(self.game))
    def test_korean_region_and_rom_exemption(self):
        self.s.import_bundle(self.game,'original',[self.src],'한국');self.assertEqual(self.s.localization(self.game),(True,False));self.assertEqual(self.s.bundle_files(self.s.bundles(self.game)[0])[0].name,'제로 미션.gba')
        g=self.s.create('game','스위치 게임',self.series,2020,'NSW');self.assertEqual(self.s.collect(g),0);self.s.update(g,rom_required=False);self.assertEqual(self.s.collect(g),2);self.assertNotIn('original',self.s.roles(g));self.s.update(g,rom_required=True);self.assertIn('original',self.s.roles(g));self.assertEqual(self.s.collect(g),0)
        pc=self.s.create('game','PC',self.series,2020,'PC');self.assertEqual(self.s.get(pc)['rom_required'],0);self.assertEqual(self.s.collect(pc),2)
    def test_legacy_filename_rename(self):
        self.s.import_bundle(self.game,'original',[self.src],'일본');b=self.s.bundles(self.game)[0];p=self.s.bundle_files(b)[0];old=p.with_name('제로 미션 일본판.gba');p.rename(old)
        with self.s.db:self.s.db.execute('UPDATE bundles SET manifest=? WHERE id=?',(json.dumps({old.name:digest(old)}),b['id']))
        self.s.update(self.game,name='새 게임');self.assertEqual(self.s.bundle_files(self.s.bundles(self.game)[0])[0].name,'새 게임 일본판.gba')
    @unittest.skipUnless(__import__('core').XDELTA_PAYLOAD,'release-only embedded Xdelta')
    def test_embedded_xdelta(self):
        target=self.base/'target.gba';target.write_bytes(b'abc XYZ new data'*128);patch=self.base/'real.xdelta';out=self.base/'result.gba'
        with xdelta_engine() as exe:
            subprocess.run([exe,'-e','-D','-s',str(self.src),str(target),str(patch)],check=True,capture_output=True)
        patch_file(self.src,patch,out,file_hashes(target));self.assertEqual(out.read_bytes(),target.read_bytes())
    def test_ctr_overlay_plan(self):
        from pathlib import PurePosixPath
        title=0x0004000001234500
        p=self.base/'a';p.write_bytes(b'new')
        plan=ctr_overlay_plan([(PurePosixPath('wrapper/luma/titles/0004000001234500/romfs/text/a.bin'),p),(PurePosixPath('wrapper/luma/titles/0004000001234500/code.bin'),p)],title)
        self.assertEqual(set(plan),{('romfs',('text','a.bin')),('exefs',('code.bin',))})
        with self.assertRaises(ValueError):ctr_overlay_plan([(PurePosixPath('luma/titles/0004000001234400/romfs/a.bin'),p)],title)
        with self.assertRaises(ValueError):ctr_overlay_plan([(PurePosixPath('code.ips'),p)],title)
        with self.assertRaises(ValueError):ctr_patch_path('../bad')
        with self.assertRaises(ValueError):ctr_patch_path('C:/bad')
        with self.assertRaises(ValueError):ctr_patch_path('romfs/CON.bin')
    def test_ctr_patch_import(self):
        g=self.s.create('game','3DS 테스트',self.series,2015,'3DS')
        patch=self.base/'ExtractedRomFS';patch.mkdir();(patch/'a.bin').write_bytes(b'new')
        self.s.import_bundle(g,'patch',[patch])
        b=self.s.bundles(g,'patch')[0];self.assertEqual(list(json.loads(b['manifest'])),['ExtractedRomFS/a.bin'])
        code=self.base/'code.bin';code.write_bytes(b'code')
        self.s.import_bundle(g,'patch',[code]);self.assertIn('code.bin',json.loads(self.s.bundles(g,'patch')[-1]['manifest']))
    def test_ctr_reject_encrypted_and_unsafe_zip(self):
        h=bytearray(512);h[0x100:0x104]=b'NCCH';h[0x104:0x108]=(1).to_bytes(4,'little')
        p=self.base/'encrypted.cxi';p.write_bytes(h)
        with self.assertRaisesRegex(ValueError,'복호화'):ctr_ncch_header(p)
        z=self.base/'unsafe.zip'
        with zipfile.ZipFile(z,'w') as a:a.writestr('../escape.bin',b'x')
        with self.assertRaises(ValueError):ctr_unpack_patch([z],self.base,self.base/'unpack')
        self.assertFalse((self.base/'escape.bin').exists())
    @unittest.skipUnless(__import__('core').CTR_TOOL_PAYLOADS,'release-only embedded 3DS tools')
    def test_ctr_native_roundtrip(self):
        # All contents are synthetic fixtures. No copyrighted ROM or firmware.
        import struct
        w=self.base/'ctr';w.mkdir();title=0x0004000001234500
        with ctr_tools() as engines:
            tool=engines['3dstool']
            (w/'romfs').mkdir();(w/'romfs'/'story.txt').write_bytes(b'old story');(w/'romfs'/'keep.txt').write_bytes(b'keep unchanged')
            ctr_run(tool,['-cvtf','romfs','romfs.bin','--romfs-dir','romfs'],w,[w/'romfs.bin'])
            (w/'exefs').mkdir();(w/'exefs'/'code.bin').write_bytes(b'original dummy code'*100)
            header=bytearray(0x200);header[:5]=b'.code'
            (w/'exefsh.bin').write_bytes(header)
            ctr_run(tool,['-cvtf','exefs','exefs.bin','--header','exefsh.bin','--exefs-dir','exefs'],w,[w/'exefs.bin'])
            h=bytearray(0x200);h[0x100:0x104]=b'NCCH';struct.pack_into('<Q',h,0x108,title);struct.pack_into('<Q',h,0x118,title);h[0x112]=2;h[0x18c]=1;h[0x18d]=3;h[0x18f]=4;h[0x150:0x15a]=b'CTR-P-TEST'
            (w/'header.bin').write_bytes(h)
            ex=bytearray(0x800);ex[:8]=b'TESTGAME';struct.pack_into('<Q',ex,0x200,title);struct.pack_into('<Q',ex,0x600,title);(w/'exh.bin').write_bytes(ex)
            source=w/'source.cxi'
            ctr_run(tool,['-cvtf','cxi',source.name,'--header','header.bin','--exh','exh.bin','--exefs','exefs.bin','--romfs','romfs.bin','--not-encrypt'],w,[source])
            # Construct a trimmed synthetic card image, including a second untouched partition.
            card=bytearray(0x4000);card[0x100:0x104]=b'NCSD';struct.pack_into('<Q',card,0x108,title);card[0x18d]=1
            (w/'cardhdr.bin').write_bytes(card)
            cci=w/'source.3ds';ctr_run(tool,['-cvt01f','cci',source.name,source.name,cci.name,'--header','cardhdr.bin','--not-pad'],w,[cci])
            self.assertEqual(set(ctr_ncsd_parts(cci)),{0,1})
        patch=w/'patch.zip'
        with zipfile.ZipFile(patch,'w') as z:
            z.writestr('patch/ExtractedRomFS/story.txt',b'new translated story')
            z.writestr('patch/ExtractedRomFS/new.txt',b'new asset')
            z.writestr('patch/ExtractedExeFS/code.bin',b'new dummy code'*100)
        old=digest(cci);out=w/'patched.3ds';ctr_rebuild(cci,[patch],w,out,output_kind='3ds');self.assertEqual(digest(cci),old)
        new_parts=ctr_ncsd_parts(out);self.assertEqual(set(new_parts),{0,1})
        orig=ctr_ncsd_parts(cci);self.assertEqual(ctr_read(cci,*orig[1]),ctr_read(out,*new_parts[1]))
        with ctr_tools() as engines:
            # Confirm untouched RomFS asset survived a real rebuild.
            p=w/'patched0.cxi';ctr_copy_range(out,p,*new_parts[0]);ctr_run(engines['3dstool'],['-xvtf','cxi',p.name,'--romfs','check.bin'],w,[w/'check.bin'])
            (w/'check').mkdir();ctr_run(engines['3dstool'],['-xvtf','romfs','check.bin','--romfs-dir','check'],w,[w/'check'])
            self.assertEqual((w/'check'/'keep.txt').read_bytes(),b'keep unchanged')
            self.assertEqual((w/'check'/'story.txt').read_bytes(),b'new translated story')
        bad=w/'bad.3ds'
        with self.assertRaises(ValueError):ctr_rebuild(cci,[patch],w,bad,{'crc32':'00000000'},'3ds')
        self.assertFalse(bad.exists())
        # Separate single-content CIA fixture; no fake manual partition.
        cia=w/'patched.cia';ctr_rebuild(source,[patch],w,cia,output_kind='cia')
        self.assertEqual(set(ctr_cia_parts(cia)[0]),{0})
        out2=w/'repatched.cia';ctr_rebuild(cia,[patch],w,out2,output_kind='cia')
        self.assertEqual(set(ctr_cia_parts(out2)[0]),{0})
        manual=w/'manual';manual.mkdir();session=ctr_manual_extract(cia,manual)
        self.assertTrue((session['edit']/'ExtractedExeFS'/'code.bin').is_file())
        self.assertTrue((session['edit']/'ExtractedRomFS'/'keep.txt').is_file())
        before=digest(cia);result=w/'manual_result.cia'
        with self.assertRaises(ValueError):ctr_manual_rebuild(session,result)
        (session['edit']/'ExtractedRomFS'/'story.txt').write_bytes(b'manual translation')
        (session['edit']/'ExtractedRomFS'/'keep.txt').unlink()
        ctr_manual_rebuild(session,result)
        self.assertEqual(digest(cia),before)
        verify=w/'manual_verify';verify.mkdir();checked=ctr_manual_extract(result,verify)
        self.assertEqual((checked['edit']/'ExtractedRomFS'/'story.txt').read_bytes(),b'manual translation')
        self.assertFalse((checked['edit']/'ExtractedRomFS'/'keep.txt').exists())
        # Actual partial update RomFS, updated executable, original Program ID in ExHeader.
        with ctr_tools() as engines:
            tool=engines['3dstool'];u=w/'update_files';u.mkdir();(u/'story.txt').write_bytes(b'updated story')
            ctr_run(tool,['-cvtf','romfs','urom.bin','--romfs-dir',u.name],w,[w/'urom.bin'])
            ctr_write_exefs(w/'uexe.bin',{b'.code':b'updated executable'*100})
            uh=bytearray((w/'header.bin').read_bytes());utitle=title|(0xe<<32)
            struct.pack_into('<Q',uh,0x108,utitle);struct.pack_into('<Q',uh,0x118,utitle)
            (w/'uheader.bin').write_bytes(uh)
            update_ncch=w/'update.cxi'
            ctr_run(tool,['-cvtf','cxi',update_ncch.name,'--header','uheader.bin','--exh','exh.bin','--exefs','uexe.bin','--romfs','urom.bin','--not-encrypt'],w,[update_ncch])
        # A synthetic plaintext CIA header/TMD; no keys or authentic Nintendo signatures.
        data=update_ncch.read_bytes();h=bytearray(0x2020);struct.pack_into('<I',h,0,0x2020)
        body=0x140;tmd=bytearray(body+0x9c4+0x30)
        struct.pack_into('>I',tmd,0,0x10004);struct.pack_into('>Q',tmd,body+0x4c,utitle)
        struct.pack_into('>HH',tmd,body+0x9c,16,1)
        struct.pack_into('>Q',tmd,body+0x9c4+8,len(data));tmd[body+0x9c4+16:body+0x9c4+48]=hashlib.sha256(data).digest()
        struct.pack_into('<I',h,16,len(tmd));struct.pack_into('<Q',h,24,len(data));h[0x20]=128
        update_cia=w/'update.cia';update_cia.write_bytes(h+b'\0'*(ctr_align(len(h))-len(h))+tmd+b'\0'*(ctr_align(len(tmd))-len(tmd))+data)
        self.assertEqual(ctr_update_info(update_cia),(utitle,16))
        # Native makerom rewrites a supplementary CFA Program ID and signature.
        with ctr_tools() as engines:
            ch=bytearray((w/'uheader.bin').read_bytes());ch[0x18d]=1;ch[0x180:0x184]=bytes(4)
            (w/'cfaheader.bin').write_bytes(ch);extra=w/'extra.cfa'
            ctr_run(engines['3dstool'],['-cvtf','cfa',extra.name,'--header','cfaheader.bin','--romfs','urom.bin','--not-encrypt'],w,[extra])
            result=w/'multi_verified.cia'
            ctr_run(engines['makerom'],['-f','cia','-target','t','-ignoresign','-o',result.name,'-content',source.name+':0:0x0','-content',extra.name+':1:0x1'],w,[result])
            _,ver=ctr_cia_parts(result);ctr_verify_rebuilt_cia(result,{0:source,1:extra},ver)
            sparse=w/'sparse.cia';sparse_version=0x1234
            ctr_pack_cia(engines['makerom'],w,sparse,{0:source,2:extra,1025:extra},{0:0x1000,2:0x1002,1025:0x1003},sparse_version)
            sparse_parts,actual_ver=ctr_cia_parts(sparse)
            self.assertEqual(set(sparse_parts),{0,2,1025});self.assertEqual(actual_ver,sparse_version)
            # Explicitly confirm ticket and TMD share the complete version.
            header=ctr_read(sparse,0,0x2020);ticket_off=ctr_align(ctr_align(0x2020)+ctr_u(header,8))
            self.assertEqual(ctr_u(ctr_read(sparse,ticket_off,ctr_u(header,12)),0x1e6,2,'big'),sparse_version)
            with self.assertRaisesRegex(ValueError,'CIA 버전 검증 실패'):ctr_verify_rebuilt_cia(sparse,{0:source,2:extra,1025:extra},0)
            with self.assertRaisesRegex(ValueError,'CIA 콘텐츠 번호 검증 실패'):ctr_verify_rebuilt_cia(sparse,{0:source,2:extra},sparse_version)
            # Exercise full update-to-CIA path with a nonzero major revision.
            versioned=w/'versioned_update.cia';raw=bytearray(update_cia.read_bytes());tmd_off=ctr_align(0x2020)
            struct.pack_into('>H',raw,tmd_off+body+0x9c,sparse_version);versioned.write_bytes(raw)
            updated_cia=w/'updated_cia.cia';ctr_rebuild(sparse,[],w,updated_cia,output_kind='cia',update=versioned)
            self.assertEqual(ctr_cia_parts(updated_cia)[1],sparse_version)
            self.assertEqual(set(ctr_cia_parts(updated_cia)[0]),{0,2,1025})
            actual,_=ctr_cia_parts(result);off,n,_=actual[1]
            self.assertEqual(ctr_u(ctr_read(result,off,512),0x118,8),title)
            with result.open('r+b') as f:f.seek(off+n-1);f.write(bytes([ctr_read(result,off+n-1,1)[0]^1]))
            with self.assertRaisesRegex(ValueError,'TMD SHA-256'):ctr_verify_rebuilt_cia(result,{0:source,1:extra},ver)
        updated=w/'updated.3ds';ctr_rebuild(cci,[],w,updated,output_kind='3ds',update=update_cia)
        self.assertEqual(digest(cci),old)
        with ctr_tools() as engines:
            tool=engines['3dstool'];parts=ctr_ncsd_parts(updated);p=w/'updated0.cxi';ctr_copy_range(updated,p,*parts[0])
            ctr_run(tool,['-xvtf','cxi',p.name,'--romfs','updated_rom.bin','--exefs','updated_exe.bin'],w,[w/'updated_rom.bin',w/'updated_exe.bin'])
            (w/'merged').mkdir();ctr_run(tool,['-xvtf','romfs','updated_rom.bin','--romfs-dir','merged'],w,[w/'merged'])
            self.assertEqual((w/'merged'/'keep.txt').read_bytes(),b'keep unchanged');self.assertEqual((w/'merged'/'story.txt').read_bytes(),b'updated story')
            self.assertEqual(ctr_exefs_entries(w/'updated_exe.bin')[b'.code'],b'updated executable'*100)
        # Ensure updated output remains compatible with the existing translation pipeline.
        translated=w/'updated_translated.3ds';ctr_rebuild(updated,[patch],w,translated,output_kind='3ds')
        self.assertTrue(translated.is_file())
        # Encrypt the synthetic update's outer CIA layer with a random test-only key.
        from Crypto.Cipher import AES
        key=os.urandom(16)
        enc=w/'encrypted.cia';raw=bytearray(update_cia.read_bytes())
        _,_,records=ctr_cia_parts(update_cia,update=True,metadata_only=True)
        off,n,flags,expected,record=records[0]
        raw[off:off+n]=AES.new(key,AES.MODE_CBC,b'\0'*16).encrypt(raw[off:off+n])
        raw[record+6:record+8]=(flags|1).to_bytes(2,'big');enc.write_bytes(raw)
        self.assertEqual(ctr_update_metadata(enc),(utitle,16,'cia'))
        original_hash=digest(enc)
        game=self.s.create('game','암호화 업데이트',self.series,2015,'3DS')
        self.s.import_bundle(game,'update',[enc])
        bad=w/'badkey.cia'
        with self.assertRaises(ValueError):ctr_prepare_update(enc,bad,{'title':b'\0'*16})
        self.assertFalse(bad.exists());self.assertEqual(digest(enc),original_hash)
        plain=w/'decoded.cia';ctr_prepare_update(enc,plain,{'title':key})
        self.assertEqual(ctr_update_info(plain),(utitle,16))
        self.assertEqual(ctr_read(plain,off,n),ctr_read(update_cia,off,n))
        enc_result=w/'encrypted_updated.3ds';ctr_rebuild(cci,[],w,enc_result,output_kind='3ds',update=plain)
        self.assertTrue(enc_result.is_file());self.assertEqual(digest(enc),original_hash)
        # Test a separately encrypted NCCH with primary/secondary normal keys.
        primary=os.urandom(16);secondary=os.urandom(16)
        inner=w/'inner.cia';shutil.copy2(update_cia,inner)
        nh,_=ctr_ncch_header(inner,off,n);unit=512<<nh[0x18e]
        exoff=ctr_u(nh,0x1a0)*unit;exsize=ctr_u(nh,0x1a4)*unit;ro=ctr_u(nh,0x1b0)*unit;rs=ctr_u(nh,0x1b4)*unit
        eh=ctr_read(inner,off+exoff,512)
        with inner.open('r+b') as f:
            ctr_transform_range(f,off+0x200,0x800,primary,ctr_ncch_counter(nh,1,0x200))
            for i in range(10):
                if not eh[16*i:16*i+8].strip(b'\0'):continue
                start=512+ctr_u(eh,16*i+8);size=ctr_u(eh,16*i+12)
                ctr_transform_range(f,off+exoff+start,size,secondary,ctr_ncch_counter(nh,2,exoff),start)
            ctr_transform_range(f,off+exoff,512,primary,ctr_ncch_counter(nh,2,exoff))
            ctr_transform_range(f,off+ro,rs,secondary,ctr_ncch_counter(nh,3,ro))
            f.seek(off+0x18b);f.write(b'\x01');f.seek(off+0x18f);f.write(bytes([nh[0x18f]&~4]))
        with inner.open('r+b') as f:
            f.seek(record+16);f.write(ctr_range_hash(inner,off,n))
        self.assertEqual(ctr_update_metadata(inner),(utitle,16,'ncch'))
        decoded=w/'inner_decoded.cia';ctr_prepare_update(inner,decoded,{'primary':primary,'secondary':secondary})
        self.assertEqual(ctr_update_info(decoded),(utitle,16))
        self.assertEqual(ctr_range_hash(decoded,off+ro,rs),ctr_range_hash(update_cia,off+ro,rs))
        failed=w/'inner_wrong.cia'
        with self.assertRaises(ValueError):ctr_prepare_update(inner,failed,{'primary':primary,'secondary':b'\0'*16})
        self.assertFalse(failed.exists())
        # Test encrypted base CXI using synthetic NCCH data and independent keys.
        base_enc=w/'encrypted_base.cxi';shutil.copy2(source,base_enc)
        bh,bn=ctr_ncch_header(base_enc);unit=512<<bh[0x18e];eo=ctr_u(bh,0x1a0)*unit;ro=ctr_u(bh,0x1b0)*unit;rs=ctr_u(bh,0x1b4)*unit
        eh2=ctr_read(base_enc,eo,512)
        with base_enc.open('r+b') as f:
            ctr_transform_range(f,0x200,0x800,primary,ctr_ncch_counter(bh,1,0x200))
            for i in range(10):
                name=eh2[16*i:16*i+8].split(b'\0',1)[0]
                if not name:continue
                pos=512+ctr_u(eh2,i*16+8);size=ctr_u(eh2,i*16+12)
                ctr_transform_range(f,eo+pos,size,primary,ctr_ncch_counter(bh,2,eo),pos)
            ctr_transform_range(f,eo,512,primary,ctr_ncch_counter(bh,2,eo))
            ctr_transform_range(f,ro,rs,primary,ctr_ncch_counter(bh,3,ro))
            f.seek(0x18f);f.write(bytes([bh[0x18f]&~4]))
        self.assertEqual(ctr_base_mode(base_enc),'ncch');before=digest(base_enc)
        with ctr_prepared_base(base_enc,{'primary':primary},w) as prep:
            self.assertEqual(ctr_base_mode(prep),'plain')
            ctr_rebuild(prep,[patch],w,w/'base_translated.cxi',output_kind='cxi')
        self.assertEqual(digest(base_enc),before)
        # Synthetic two-content encrypted CIA: nonzero content index uses a distinct CBC IV.
        def multi_cia(path,tid,items):
            hh=bytearray(0x2020);struct.pack_into('<I',hh,0,0x2020)
            body=0x140;tm=bytearray(body+0x9c4+0x30*len(items))
            struct.pack_into('>I',tm,0,0x10004);struct.pack_into('>Q',tm,body+0x4c,tid);struct.pack_into('>HH',tm,body+0x9c,16,len(items))
            chunks=[]
            for i,(idx,data) in enumerate(items):
                rr=body+0x9c4+0x30*i
                struct.pack_into('>IHHQ',tm,rr,idx,idx,1,len(data));tm[rr+16:rr+48]=hashlib.sha256(data).digest()
                hh[0x20+idx//8]|=0x80>>(idx%8)
                chunks.append(AES.new(key,AES.MODE_CBC,idx.to_bytes(2,'big')+bytes(14)).encrypt(data))
            struct.pack_into('<I',hh,16,len(tm));struct.pack_into('<Q',hh,24,sum(len(x) for x in chunks))
            path.write_bytes(hh+b'\0'*(ctr_align(len(hh))-len(hh))+tm+b'\0'*(ctr_align(len(tm))-len(tm))+b''.join(x+b'\0'*(ctr_align(len(x))-len(x)) for x in chunks))
        multi=w/'multi.cia';multi_cia(multi,utitle,[(0,update_ncch.read_bytes()),(1,update_ncch.read_bytes())])
        multi_plain=w/'multi_plain.cia';ctr_prepare_update(multi,multi_plain,{'title':key})
        self.assertEqual(set(ctr_cia_parts(multi_plain,update=True)[0]),{0,1})
        dlc=w/'dlc.cia';multi_cia(dlc,0x0004008c01234500,[(2,update_ncch.read_bytes()),(9,update_ncch.read_bytes())])
        self.s.import_bundle(game,'dlc',[dlc]);dlc_plain=w/'dlc_plain.cia';ctr_prepare_cia(dlc,dlc_plain,{'title':key},dlc=True)
        self.assertEqual(set(ctr_cia_parts(dlc_plain,dlc=True)[0]),{2,9})



    def test_wii_rvz_import(self):
        from unittest.mock import patch
        w=self.s.create('game','Wii 테스트',self.series,2007,'WII')
        source=self.base/'disc.rvz';source.write_bytes(b'compressed fixture')
        def convert(tool,src,dst,info,progress=None,stage=''):
            dst.write_bytes(b'iso fixture')
        with patch('core.rvz_header',return_value=(11,b'')),patch('core.dolphin_tool',side_effect=lambda data,progress=None:no_dolphin()),patch('core.rvz_to_iso',side_effect=convert):
            self.s.import_bundle(w,'original',[source],'일본')
            b=self.s.bundles(w,'original')[0];p=self.s.bundle_files(b)[0]
            self.assertEqual(p.name,'Wii 테스트 일본판.iso');self.assertEqual(p.read_bytes(),b'iso fixture')
            self.assertEqual(source.read_bytes(),b'compressed fixture')
            self.assertEqual(datetime.datetime.fromtimestamp(p.stat().st_mtime).year,2007)
            with self.assertRaises(ValueError):self.s.import_bundle(w,'original',[source],'일본')
            self.s.import_bundle(w,'korean',[source])
            self.assertEqual(self.s.bundle_files(self.s.bundles(w,'korean')[0])[0].name,'Wii 테스트.iso')
        g=self.s.create('game','GC 테스트',self.series,2004,'GC')
        with patch('core.rvz_header',return_value=(11,b'')),patch('core.dolphin_tool',side_effect=lambda data,progress=None:no_dolphin()),patch('core.rvz_to_iso',side_effect=convert):
            self.s.import_bundle(g,'original',[source],'일본')
            self.assertEqual(self.s.bundle_files(self.s.bundles(g)[0])[0].suffix,'.iso')
    def test_wii_rvz_failure_rollback(self):
        from unittest.mock import patch
        w=self.s.create('game','Wii 테스트',self.series,2007,'WII')
        source=self.base/'disc.rvz';source.write_bytes(b'original')
        def fail(tool,src,dst,info,progress=None,stage=''):
            dst.write_bytes(b'partial')
            raise ValueError('conversion failed')
        with patch('core.rvz_header',return_value=(100,b'')),patch('core.dolphin_tool',side_effect=lambda data,progress=None:no_dolphin()),patch('core.rvz_to_iso',side_effect=fail):
            with self.assertRaises(ValueError):self.s.import_bundle(w,'original',[source],'일본')
        self.assertFalse(self.s.bundles(w));self.assertFalse(regular_files(self.s.role_path(w,'original')));self.assertEqual(source.read_bytes(),b'original')
        with self.assertRaises(ValueError):rvz_header(source)
    @unittest.skipUnless(os.name=='nt' and os.environ.get('GAMEARCHIVE_TEST_DOLPHIN')=='1','Windows native Dolphin test')
    def test_wii_native_rvz_roundtrip(self):
        # Synthetic Wii disc header and empty partition table; no commercial game content.
        iso=self.base/'fixture.iso';raw=bytearray(2*1024*1024)
        raw[:6]=b'GAWE01';raw[0x18:0x1c]=b'\x5d\x1c\x9e\xa3';raw[0x20:0x2d]=b'Archive test\x00'
        raw[0x100000:0x100010]=b'fixture payload!'
        iso.write_bytes(raw);rvz=self.base/'fixture.rvz'
        with dolphin_tool(self.s.data) as tool:
            with tempfile.TemporaryDirectory() as user:
                p=subprocess.run([str(tool),'convert','-i',str(iso),'-o',str(rvz),'-f','rvz','-b','131072','-c','zstd','-l','5','-u',user],cwd=str(tool.parent),capture_output=True,timeout=300)
            self.assertEqual(p.returncode,0,(p.stdout+p.stderr).decode(errors='replace'))
            self.assertEqual(rvz_header(rvz)[0],len(raw))
            out=self.base/'restored.iso';events=[]
            rvz_to_iso(tool,rvz,out,progress=lambda *a:events.append(a))
            self.assertEqual(digest(iso),digest(out))
            self.assertEqual(events[0][1:],(0,len(raw)));self.assertEqual(events[-1][1:],(len(raw),len(raw)))
            self.assertTrue(all(a[1]<=b[1] for a,b in zip(events,events[1:])))
            gc=self.base/'gc.iso';raw[0x18:0x1c]=bytes(4);raw[0x1c:0x20]=b'\xc2\x33\x9f\x3d';gc.write_bytes(raw);compressed=self.base/'gc.rvz'
            with tempfile.TemporaryDirectory() as user:
                p=subprocess.run([str(tool),'convert','-i',str(gc),'-o',str(compressed),'-f','rvz','-b','131072','-c','zstd','-l','5','-u',user],cwd=str(tool.parent),capture_output=True,timeout=300)
            self.assertEqual(p.returncode,0,(p.stdout+p.stderr).decode(errors='replace'))
            self.assertEqual(rvz_header(compressed,'GC')[0],len(raw))
            with self.assertRaises(ValueError):rvz_header(compressed,'WII')
            restored=self.base/'gc-restored.iso';rvz_to_iso(tool,compressed,restored,rvz_header(compressed,'GC'));self.assertEqual(digest(gc),digest(restored))
    def test_all_bios_required(self):
        from unittest.mock import patch
        p=self.base/'first.bin';p.write_bytes(b'one');q=self.base/'second.bin';q.write_bytes(b'two')
        with patch.dict(BIOS,{'PS1':[('first.bin',digest(p,'md5')),('second.bin',digest(q,'md5'))]}):
            self.s.import_bios('PS1',[p]);self.assertFalse(self.s.bios_present('PS1'));self.assertEqual(self.s.bios_requirements('PS1'),(['second.bin'],[]))
            self.s.import_bios('PS1',[q]);self.assertTrue(self.s.bios_present('PS1'))
            self.s.trash_bios('PS1',self.s.bios_root('PS1')/'first.bin');self.assertEqual(self.s.bios_requirements('PS1'),(['first.bin'],[]))
        with patch.dict(BIOS,{'PS1':[('second.bin',digest(q,'md5')),('unknown.bin','')]}):
            self.assertFalse(self.s.bios_present('PS1'));self.assertEqual(self.s.bios_requirements('PS1'),([],['unknown.bin']))
    def test_archive_only_patch(self):
        self.s.import_bundle(self.game,'original',[self.src],'일본')
        p=self.base/'a.ips';p.write_bytes(b'PATCH'+b'EOF');q=self.base/'b.ips';q.write_bytes(b'PATCH'+b'\x00\x00\x00\x00\x01AEOF')
        self.s.import_bundle(self.game,'patch',[p]);b=self.s.bundles(self.game,'patch')[0]
        self.assertTrue(self.s.state(self.game)['patch_ready']);self.s.set_archive_only(b,True)
        self.assertFalse(self.s.state(self.game)['patch_ready']);self.assertEqual(self.s.collect(self.game),2)
        self.s.import_bundle(self.game,'patch',[q]);self.assertEqual(len(self.s.active_patches(self.game)),1);self.assertTrue(self.s.state(self.game)['patch_ready'])
        self.s.trash(b);self.s.untrash(self.s.bundles(deleted=1)[0]);self.assertTrue(self.s.is_archive_only(b))
        self.s.set_archive_only(b,False);self.assertEqual(len(self.s.active_patches(self.game)),2)
    def test_rom_name_migration(self):
        self.s.import_bundle(self.game,'original',[self.src],'일본');self.s.import_bundle(self.game,'korean',[self.src])
        for role,legacy in [('original','제로 미션.gba'),('korean','제로 미션 한글판.gba')]:
            b=self.s.bundles(self.game,role)[0];p=self.s.bundle_files(b)[0];q=p.with_name(legacy);p.rename(q)
            with self.s.db:self.s.db.execute('UPDATE bundles SET manifest=? WHERE id=?',(json.dumps({legacy:digest(q)}),b['id']))
        self.s.trash(self.s.bundles(self.game,'korean')[0])
        count,issues=self.s.migrate_rom_names();self.assertEqual((count,issues),(2,[]))
        self.assertEqual(self.s.bundle_files(self.s.bundles(self.game,'original')[0])[0].name,'제로 미션 일본판.gba')
        b=self.s.bundles(deleted=1)[0];self.assertEqual(self.s.bundle_files(b)[0].name,'제로 미션.gba');self.assertEqual(self.s.status(b,True),2)
        self.s.untrash(b);self.assertEqual(self.s.migrate_rom_names(),(0,[]))
    def test_korean_cue_migration(self):
        g=self.s.create('game','디스크',self.series,1998,'PS1')
        p=self.base/'disc.bin';p.write_bytes(b'fixture');q=self.base/'disc.cue';q.write_text('FILE "disc.bin" BINARY\n  TRACK 01 MODE1/2352\n')
        self.s.import_bundle(g,'korean',[q]);b=self.s.bundles(g,'korean')[0];root=self.s.bundle_root(b)
        for f in list(self.s.bundle_files(b)):
            f.rename(f.with_name(f.name.replace('디스크','디스크 한글판',1)))
        cue=root/'디스크 한글판.cue';cue.write_text('FILE "디스크 한글판.bin" BINARY\n  TRACK 01 MODE1/2352\n',encoding='utf-8')
        with self.s.db:self.s.db.execute('UPDATE bundles SET manifest=? WHERE id=?',(json.dumps({f.name:digest(f) for f in regular_files(root)}),b['id']))
        self.assertEqual(self.s.migrate_rom_names(),(1,[]))
        b=self.s.bundles(g,'korean')[0];self.assertEqual(self.s.status(b,True),2);self.assertIn('디스크.bin',(root/'디스크.cue').read_text(encoding='utf-8'))
    def test_hash_progress(self):
        p=self.base/'data.bin';p.write_bytes(b'a'*5000000);events=[]
        self.assertEqual(digest(p,progress=lambda *args:events.append(args)),hashlib.sha256(p.read_bytes()).hexdigest())
        self.assertEqual(events[0][1:],(0,p.stat().st_size));self.assertEqual(events[-1][1:],(p.stat().st_size,p.stat().st_size))
        self.assertTrue(all(a[1]<=b[1] for a,b in zip(events,events[1:])))
    def test_korean_update_tab(self):
        from unittest.mock import patch
        g=self.s.create('game','3DS 테스트',self.series,2015,'3DS')
        self.s.add_tab(g,'korean_update');self.assertIn('korean_update',self.s.roles(g))
        self.assertFalse(self.s.state(g)['korean_update'])
        self.s.remove_tab(g,'korean_update');self.assertNotIn('korean_update',self.s.roles(g))
        p=self.base/'translated.cia';p.write_bytes(b'translated update')
        with patch('core.ctr_update_metadata',return_value=(0x0004000e01234500,16,'plain')) as validate:
            self.s.import_bundle(g,'korean_update',[p]);validate.assert_called_once_with(p.resolve())
        b=self.s.bundles(g,'korean_update')[0]
        self.assertEqual(self.s.bundle_files(b)[0].name,'3DS 테스트 한글 업데이트.cia')
        self.assertTrue(self.s.state(g)['korean_update']);self.assertFalse(self.s.state(g)['fan'])
        self.assertFalse(self.s.bundles(g,'update'))
        with self.assertRaises(ValueError):self.s.remove_tab(g,'korean_update')
        with self.assertRaises(ValueError):self.s.add_tab(self.game,'korean_update')
        with self.assertRaises(ValueError):self.s.import_bundle(g,'korean_update',[self.src])
        self.s.trash(b);self.s.untrash(self.s.bundles(g,'korean_update',deleted=1)[0])
        self.assertTrue(self.s.state(g)['korean_update'])
        self.assertEqual(p.read_bytes(),b'translated update')
    def test_update_role_and_priority(self):
        from unittest.mock import patch
        g=self.s.create('game','3DS 테스트',self.series,2015,'3DS')
        p=self.base/'base.3ds';p.write_bytes(b'base')
        u=self.base/'update.cia';u.write_bytes(b'update')
        self.s.import_bundle(g,'original',[p],'일본')
        with patch('core.ctr_update_metadata',return_value=(0x0004000e01234500,16,'plain')):
            self.s.import_bundle(g,'update',[u])
        b=self.s.bundles(g,'original')[0];up=self.s.bundles(g,'update')[0]
        def rebuild(src,patches,root,out,**kwargs):out.write_bytes(b'updated')
        with patch('core.ctr_update_info',return_value=(0x0004000e01234500,16)),patch('core.ctr_rebuild',side_effect=rebuild):
            bid=self.s.apply_ctr_update(g,b['id'],up['id'])
        selected=self.s.patch_sources(g);self.assertEqual([x['id'] for x in selected],[bid])
        self.assertEqual(self.s.bundle_files(selected[0])[0].name,'3DS 테스트 일본판 업데이트 적용.3ds')
        self.assertEqual(p.read_bytes(),b'base');self.assertEqual(u.read_bytes(),b'update')
        self.s.trash(selected[0]);self.assertEqual(self.s.patch_sources(g)[0]['id'],b['id'])
    def test_exefs_merge(self):
        p=self.base/'exefs.bin';entries={b'.code':b'newcode',b'icon':b'icon'}
        ctr_write_exefs(p,entries);self.assertEqual(ctr_exefs_entries(p),entries)
    def test_lzma_extraction(self):
        import py7zr
        p=self.base/'fixture.bin';p.write_bytes(b'fixture'*100)
        archive=self.base/'archive.7z'
        with py7zr.SevenZipFile(archive,'w',filters=[{'id':py7zr.FILTER_LZMA}]) as z:z.write(p,'fixture.bin')
        out=self.base/'extracted';out.mkdir();extract_dolphin_archive(archive,out);self.assertEqual((out/'fixture.bin').read_bytes(),p.read_bytes())
    def test_boot9_registration(self):
        from unittest.mock import patch
        protected=bytes(range(256))*128
        source=self.base/'my_dump.bin';source.write_bytes(bytes(0x8000)+protected)
        data=self.base/'boot9_metadata';data.mkdir()
        expected=hashlib.sha256(protected).hexdigest()
        with patch('pyctr.crypto.engine.BOOT9_PROT_HASH',expected),patch('pyctr.util.config_dirs',[]):
            self.assertIsNone(ctr_local_material(data))
            saved=ctr_register_boot9(source,data)
            self.assertEqual(saved,data/'3DSKeys'/'boot9.bin');self.assertEqual(saved.read_bytes(),source.read_bytes())
            source.unlink();self.assertEqual(ctr_local_material(data),saved)
            invalid=self.base/'bad.bin';invalid.write_bytes(bytes(0x8000))
            with self.assertRaises(ValueError):ctr_register_boot9(invalid,data)
            self.assertEqual(ctr_local_material(data),saved)
            saved.write_bytes(bytes(0x10000));self.assertIsNone(ctr_local_material(data))
            source.write_bytes(protected)
            self.assertEqual(ctr_register_boot9(source,data).name,'boot9_prot.bin')
            self.assertEqual(ctr_local_material(data).name,'boot9_prot.bin')
    def test_seeddb_registration_and_diagnostics(self):
        from unittest.mock import patch
        tid=0x0004000001234500;seed=bytes(range(16));data=self.base/'seed_metadata';data.mkdir()
        p=self.base/'seed_fixture.bin'
        p.write_bytes(bytes([1])+bytes(15)+tid.to_bytes(8,'little')+seed+bytes(8))
        self.assertEqual(ctr_register_seeddb(p,data),1)
        saved=data/'3DSKeys'/'seeddb.bin';self.assertEqual(ctr_seeddb_entries(saved),{tid:seed})
        with self.assertRaisesRegex(ValueError,'같은 파일'):ctr_register_seeddb(p,data,tid+1)
        self.assertEqual(ctr_seeddb_entries(saved),{tid:seed})
        second=self.base/'second_seed.bin';second.write_bytes(bytes([1])+bytes(15)+(tid+1).to_bytes(8,'little')+bytes(16)+bytes(8))
        self.assertEqual(ctr_register_seeddb(second,data,tid+1),2)
        self.assertEqual(ctr_seeddb_entries(saved),{tid:seed,tid+1:bytes(16)})
        h=bytearray(512);h[0x118:0x120]=tid.to_bytes(8,'little');h[0x18f]=0x20
        h[0x114:0x118]=hashlib.sha256(seed+h[0x118:0x120]).digest()[:4]
        keys={'boot9':str(data/'boot9.bin'),'seeddb':str(saved)}
        with patch('pyctr.util.config_dirs',[]),patch('core.ctr_builtin_seeddb',return_value={}):
            self.assertEqual(ctr_seed_for_header(h,keys),seed)
            h[0x114:0x118]=bytes(4)
            with self.assertRaisesRegex(ValueError,'검증값 불일치'):ctr_seed_for_header(h,keys)
            h[0x118:0x120]=(tid+2).to_bytes(8,'little')
            with self.assertRaisesRegex(ValueError,'seed 누락'):ctr_seed_for_header(h,keys)
            h[0x18f]=0;self.assertIsNone(ctr_seed_for_header(h,keys))
        p.write_bytes(bytes(16))
        with self.assertRaises(ValueError):ctr_register_seeddb(p,data)
        self.assertEqual(ctr_seeddb_entries(saved),{tid:seed,tid+1:bytes(16)})
    def test_builtin_seeddb_lookup(self):
        from unittest.mock import patch
        entries=ctr_builtin_seeddb();self.assertEqual(len(entries),1861)
        tid=0x00040000001BFC00;self.assertIn(tid,entries)
        h=bytearray(512);h[0x118:0x120]=tid.to_bytes(8,'little');h[0x18f]=0x20
        h[0x114:0x118]=hashlib.sha256(entries[tid]+h[0x118:0x120]).digest()[:4]
        keys={'boot9':str(self.base/'not_needed_for_seed_lookup.bin')}
        with patch('pyctr.util.config_dirs',[]):
            self.assertTrue(ctr_seed_for_header(h,keys)==entries[tid])
            bad=self.base/'seeddb.bin';bad.write_bytes(bytes([1])+bytes(15)+tid.to_bytes(8,'little')+bytes(16)+bytes(8))
            self.assertTrue(ctr_seed_for_header(h,keys)==entries[tid])
            h[0x114:0x118]=bytes(4)
            with self.assertRaisesRegex(ValueError,'검증값 불일치'):ctr_seed_for_header(h,keys)
        with patch('core.CTR_PUBLIC_SEEDDB_SHA256','0'*64):
            with self.assertRaisesRegex(ValueError,'무결성'):ctr_builtin_seeddb()
    def test_bios_catalog_and_zip(self):
        from platforms import BIOS_ZIP,bios_supported
        for code in ('3DS','NS','NS2','NSW','NSW2','PS3','WIIU','PC','NES'):
            self.assertFalse(bios_supported(code))
        for code in ('PS2','GC','64DD','MSX','INTV','CDI','FM7','TI99','BBC','PC88','FMT','A5200'):
            self.assertTrue(bios_supported(code))
        for code,entries in BIOS.items():
            self.assertTrue(all(re.fullmatch('[0-9a-f]{32}',h) for _,h in entries),code)
            self.assertEqual(len(entries),len({n.casefold() for n,_ in entries}),code)
        from unittest.mock import patch
        z=self.base/'my_cdi.zip';content=b'synthetic ROM'
        with zipfile.ZipFile(z,'w',compression=zipfile.ZIP_DEFLATED) as f:f.writestr('ROM.bin',content)
        with patch.dict(BIOS_ZIP,{'CDI':{'cdimono1.zip':{'rom.bin':hashlib.md5(content).hexdigest()}}}):
            self.s.import_bios('CDI',[z]);self.assertTrue(self.s.bios_present('CDI'))
            self.assertEqual(self.s.bios_files('CDI')[0].name,'cdimono1.zip')
            with zipfile.ZipFile(z,'w') as f:f.writestr('ROM.bin',b'bad')
            self.assertIsNone(self.s.bios_match('CDI',z))
        with self.assertRaises(ValueError):self.s.import_bios('3DS',[z])
if __name__=='__main__':unittest.main(verbosity=2)
