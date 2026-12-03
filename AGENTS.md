# Game Archive — 개발 인수인계 지침

## 첫 단계
README.md, docs/PROJECT.md, CHANGELOG.md를 읽고 실제 저장소 소스, 테스트, 최신 릴리스를 확인한다. 문서의 구현 예정 항목을 완료로 간주하지 않는다. 한국어 사용자 UI를 유지한다. 사용자의 최신 요구가 문서보다 우선한다.

## 절대 변경 금지 원칙
- 사용자 게임/롬/한글패치/BIOS/세이브/DB를 GitHub에 업로드하지 않는다.
- 사용자 DB는 %LOCALAPPDATA%\GameArchive 아래에 별도 저장한다. 프로그램 옆 Library, BIOS, Trash의 실제 파일은 유지한다.
- 가져오기/내보내기는 복사, 삭제는 휴지통, 자동 업데이트는 프로그램 파일만 교체한다. DB 마이그레이션 및 정리 전에는 백업한다.
- 원작과 파생작의 공유 관계는 단일 작품 ID를 사용한다. 합본을 원작마다 복제하지 않는다. 추천은 원작에서만 관련작품 포함 복수 선택이며 다른 원작의 추천과 독립적이다.
- 기능은 자동화하되 UI는 무채색 다크 테마, 최소 버튼, 드래그 중심으로 유지한다.
- BIOS는 알려진 해시로 검증한다. 이름만 일치하는 임의 파일을 정식 BIOS로 받아들이지 않는다. 해시 미등록 특수 파일은 별도 관리한다.
- 파일명 고정 형식과 참조 파일(CUE, M3U 등)은 구동을 망가뜨리지 않도록 처리한다.

## 개발/검증/릴리스
현재 코드 구조는 _internal/app.py (PySide6 GUI), core.py (SQLite Store), legacy.py (하위 파일 처리), platforms.py (기종/BIOS 카탈로그), updater.py (릴리스 업데이트), launcher.c (Windows GUI 실행기)이다. 이 저장소의 main 브랜치가 개발 기준이다. v0.4.0부터 GitHub에 소스와 테스트, Windows 빌드 도구가 등록되어 있다.
- 핵심 테스트: cd _internal && python -m unittest -v test_core test_updater
- UI 테스트: python -m unittest -v test_ui (Qt Essentials 필요; offscreen은 실제 Windows DnD를 대체하지 못함)
- SemVer. 변경할 때마다 CHANGELOG.md, docs/PROJECT.md의 현재 상태, docs/RELEASE_NOTES.md, _internal/updater.py VERSION 및 version.txt를 일치시킨다. version.txt 변경 커밋을 main에 반영하면 CI 릴리스가 시작된다.
- 로컬 ZIP만 만들어 작업을 끝내지 않는다. GitHub에 직접 소스를 커밋하고 CI의 테스트/빌드/패키징 및 릴리스 생성 성공을 확인한다. Release API에서 실제 ZIP 및 SHA-256 자산이 업로드되었는지 검증한 후에만 배포 완료로 기록한다.
- Windows GUI 실행기는 tools/build_launcher.cmd로 MSVC에서 빌드하고 tools/build_icon.py가 원본 아이콘 아트워크를 ICO로 변환한다. tools/package_release.py는 허용된 앱 파일만 패키징한다.
- 실제 Windows 테스트와 CI 결과를 확인한다. 미검증 기능은 명시한다.
- 릴리스 자산 이름은 Game_Archive_Windows.zip 및 Game_Archive_Windows.zip.sha256. 최신 안정 릴리스만 자동 설치 대상으로 사용한다.
- 임시 다운로드 후 SHA-256 검증, ZIP 파일 허용 목록 검사, 프로그램 종료 후 교체, 실패 시 기존 파일 복원, 다시 시작. 사용자 파일이나 .venv를 포함하지 않는다.

- v0.5.0: `tools/embed_xdelta.py`가 고정된 공식 Xdelta Windows x64 ZIP을 SHA-256 확인 후 core.py에 내장한다. 구형 업데이트 허용 목록과 호환하기 위해 새 ZIP 경로를 추가하지 않는다. CI는 실제 Xdelta 라운드트립을 테스트한다. 사용자 PC에서 추가 다운로드를 요구하지 않는다.
- 파일 기반 한글화 상태: 공식/유저 체크박스 제거. 한국 지역 원본은 공식, 한글판 파일은 유저, 패치만 있으면 한글판 미생성. 신규 원본 파일 이름은 게임 이름만(지역은 메타데이터). 선택적 탭 삭제 전 파일을 휴지통으로 보내고 복원 시 탭 재생성. ROM 면제와 추가 탭 수집 기준 분리. 목록 완료 기본색, 미완료 빨강, 추천 녹색 우선.

- v0.6.0: 3DS 내부 파일 패치는 core.py의 ctr_* 함수 및 app.py의 patch_3ds()로 처리한다. tools/embed_3ds.py가 공식 도구 3dstool v1.2.6/makerom v0.19.0을 내장하며 기존 업데이트 ZIP 경로 규칙을 유지한다. 복호화된 본편만, 원본 보존, 패치 ZIP 경로 검증, Title ID 확인, 재추출 검증. 실제 게임/키를 CI나 저장소에 포함하지 않는다.

- v0.6.1: Wii 원본/한글판 탭 RVZ 자동 ISO 변환은 core.py import_bundle 및 rvz_* / dolphin_* 함수에서 처리. 최초 사용 시 공식 Dolphin 2512 배포본 고정 SHA-256 검증 및 로컬 캐시, Windows tar.exe로 임시 추출, DolphinTool 무스크럽 변환. 기존 파일, 다른 기종, 패치/구동 탭은 변경하지 않는다. 실패 시 신규 묶음 롤백. CI에서 합성 디스크로 실제 왕복 변환을 검증한다.

- v0.6.2: BIOS 카탈로그의 모든 항목을 수집 기준으로 표시하고 미검증 후보를 별도 표시한다. archive_only 테이블은 패치 묶음 단위 보관 전용 상태를 관리한다. 원본은 비한국 지역 접미사, 한국판과 한글판은 게임명만. 하단 지역 중복 표시 금지. migrate_rom_names()가 안전한 기존 관리 파일명과 참조를 자동 변경하며 고정명/불완전 묶음은 보존한다.

- v0.6.3: 파일 등록 진행률은 Store.progress(stage,done,total) → Job.progress Qt 신호 → Main.show_progress. Python int 바이트 값은 Qt object 신호로 전달해 2GiB 초과 오버플로 방지. RVZ는 출력 크기 기반 추정치, SHA-256은 읽은 바이트 기준. total=0은 불확정 진행률. 프로세스 종료/검증 및 DB 등록 후에만 전체 완료.

- v0.7.0: 3DS update 역할 및 applied_updates 테이블. ctr_merge_update는 복호화된 단일 콘텐츠 CIA의 본편 ID 일치 확인, RomFS/ExeFS 병합, ExHeader 보존, 재검증. 업데이트 적용판은 원본 역할에 별도 저장하고 한글패치 입력 우선. Dolphin 압축 해제는 py7zr로 변경, Setup v2 마커로 의존성 설치.

- v0.7.1: ctr_update_metadata()는 암호화 CIA 등록 허용. ctr_prepare_update()는 사용자 제공 AES 키로 임시 사본만 복호화하며 CIA TMD 콘텐츠 해시 및 NCCH 영역 해시를 검사. 키를 코드/DB/로그/릴리스에 저장하지 말 것. Setup v3 의존성 설치. 암호화 본편 및 키 자동 도출 미지원.

- v0.8.0: ctr_prepare_cia 및 ctr_prepared_base는 사용자 제공 키로 암호화 본편/다중 CIA/DLC를 처리. 키는 메모리에서만 사용. DLC 별도 탭과 작업용 CIA, 원본에 강제 병합 금지. TMD 해시 재구성은 공식 서명을 보존하지 않는다. 별도 실행 콘텐츠 자동 병합 금지.

- v0.9.0: CIA 수동 분해/재조립은 HackingToolkit9DS V12 구조 호환, 기존 내장 엔진 사용. 임시 작업 폴더와 추가 콘텐츠 보존. PC 복호화 자료는 PyCTR와 사용자 로컬 boot9/seeddb만 이용, 키를 업로드/로그/배포하지 않는다. GC와 Wii RVZ→ISO 공통 처리.

- v0.9.1: 최초 암호화 작업에서 유효한 Boot9가 없으면 Main.boot9_guide() 표시. ctr_register_boot9()는 보호 영역 해시 검증 후 로컬 3DSKeys에 원자적으로 저장. PyCTR 글로벌 키 캐시와 무관하게 파일 검증. 시스템 파일을 GitHub에 업로드하지 않는다.

- v0.9.2: ctr_seeddb_entries/ctr_register_seeddb/ctr_seed_for_header로 로컬 seeddb 등록, 병합, 타이틀별 검증. 오류에 키 값은 표시하지 않는다. Main.seeddb_guide()에서 사용자 로컬 파일 등록. 암호화 자료를 릴리스에 포함하지 않는다.

- v0.9.3: seeddb 미등록/누락/검증 불일치 구분. 오류의 확인 버튼은 종료만 수행하며 별도 등록 버튼으로만 안내 창을 연다. 필요한 Title ID가 없는 파일을 다시 등록하지 않는다.

- v0.9.4: 사용자 명시 제공 및 공개 원본 일치 확인한 seeddb 스냅샷만 core.py에 내장. 개인 기기 Boot9, 추가 seeddb 및 기타 사용자 파일 업로드 금지 유지. 로컬 seed 우선, SHA-256 및 NCCH 검증값 검사. 출처/라이선스 미표기 기록.

- v0.9.5: Main.manual_session이 수동 CIA 임시 폴더/게임 ID/비모달 창을 소유. QDialog.exec()로 메인 차단 금지. 작업 중 자동 업데이트/종료/DB 교체/삭제 방지. 재조립 실패 시 폴더 보존, 취소 시 명시 확인 후 정리.

## 필수 완료 기준 (사용자 명시 요청)
- 모든 프로그램 변경 작업은 코드 커밋만으로 완료 처리하지 않는다. 버전 증가, 테스트, Windows 빌드, 패키징, GitHub 정식 릴리스 배포, ZIP 및 SHA-256 자산의 실제 업로드 확인까지 수행한다. 실패하면 로그를 확인하고 수정하여 재검증한다. 성공이 확인되지 않은 경우 완료라고 주장하지 않는다.
- 배포 확인 후 README, CHANGELOG, docs/PROJECT.md에 버전, 테스트 결과, CI/릴리스 링크, 미검증 사항을 기록한다. 사용자가 배포를 별도로 다시 요청하지 않아도 이 절차를 기본 수행한다.

- v0.9.6: BIOS/BIOS_ZIP은 검증된 MD5 메타데이터만, bios_supported로 탭/경고 제어. ZIP 멤버 검증, 기존 자료 보존. ctr_verify_rebuilt_cia는 makerom CFA Program ID/서명 변경만 허용하며 나머지 실제 데이터 및 TMD 해시 필수.

- v0.9.7: ctr_pack_cia 공통 사용, makerom -ver 및 dense 임시 슬롯 후 원래 번호 복원. ctr_restore_cia_indexes는 검증된 로컬 생성 CIA만 대상으로 헤더/TMD/티켓 권한 재구성, 사용자 데이터 수정 금지. 실제 게임 테스트와 합성 테스트 구분.

- v0.9.8: game_color(status,recommended,rom_required)에서 ROM 면제 파란색 최우선. 메인 트리의 원작/관련판 및 관련 작품 목록에 적용.

- v0.9.9: Store.empty_trash()는 Trash만 영구 삭제, 활성 Library/BIOS 및 별도 _보관된_삭제파일 보존. 사용자 확인 필수, 실패한 기록 유지.

- v0.9.10: 자동 추천은 related 연결이 없는 원작에 대한 파생 상태이며 recommendations 테이블에 쓰지 않는다. 수동 선택 보존 및 관련판 변경 즉시 반영.

- v0.9.11: korean_update 역할은 3DS 선택형 보관함, 일반 update 및 korean과 별도. CIA 업데이트 형식 검증, 수집 상태 및 휴지통 지원. 일반 업데이트 병합 동작은 그대로 유지.

- v0.9.12: `related`의 version은 `game` 또는 `version`을 참조할 수 있다. 독립 원작은 기존 `game` 종류와 별칭을 사용하고 별칭은 하위 트리를 반복하지 않는다. `promote_version`은 기존 version의 ID와 연결을 유지하고 물리 폴더만 같은 시리즈로 이동한다. 순환 관계 금지, 원작별 추천 독립 유지.

- v0.9.13: `NS`/`NS2`가 canonical 기종 코드. `NSW`/`NSW2`는 입력 및 검색 호환 별칭만 유지. `Store.upgrade`에서 백업 후 nodes의 기존 코드를 변환. 지원하지 않는 BIOS 자료 및 파일 경로 변경 금지.

- v0.9.14: `edition`은 숨은 기종별 파일 슬롯으로 기존 작품 아래에 저장, 원작·관련 관계 대상 아님. 기존 nodes 행의 플랫폼 및 기존 파일 경로를 유지. `platform_active`로 비활성 빈 슬롯 보존, `platform_rows`로 표시 순서, `collect_slot` 및 `collect`로 개별/전체 수집. 자동 추천은 전체 수집 완료 필요.

- v0.9.15: 트리 시작 상태는 항상 전체 접힘. `refresh`에서 빈 펼침 집합은 전체 접힘으로 처리하고 같은 선택의 자동 갱신은 조상 경로도 자동 펼치지 않음. 검색 해제 시 검색 전 펼침 상태 복원.

- v0.9.16: 추가 기종 선택은 `PlatformPicker` 검색/체크 방식. 검색 변경 시 선택 유지, 취소 시 변경 없음, 중복 제외 및 세대순 정렬.

- v0.9.17: 복수 기종 상세의 ROM 면제 체크박스를 사용자 요청으로 제거. 기존 `rom_required` 값 및 정보 수정 창 설정은 보존. 상세 화면에서 ROM 면제 상태를 변경하는 컨트롤을 다시 추가하지 않음.

- v0.9.18: WUA는 `wua_read_content`/`wua_pack`, `Store.prepare_wua`/`finish_wua`로 수동 한글판 생성. 항상 원본 및 타이틀 구조 유지, 결과 전체 파일 SHA-256 검증 후 등록, 위험 경로/링크 및 변경 없는 결과 거부. WUA/3DS 공통 모델리스 작업 보호. Graphic Pack, WUD/WUX 변환, 실제 에뮬레이터 호환성은 별도 검증/요구 필요.

- v0.9.19: WUA 단일 파일 표준명, ASCII 비교·가역적 Windows 경로 매핑 및 독립 upstream CI 필수. IPS/Xdelta 외 내부 파일 한글패치는 사용자 수동 작업만 허용. 분석은 읽기 전용. 권장 포맷은 안내만, 기존 파일 무단 변환 금지.

- v0.9.20: WUA 0 ID 본편 폴더 및 중복 파일 노드 보존. 별도 임시명, 원래 순서와 원래 이름으로 재조립 및 해시 검증. 원본 변경 금지. 실제 중복 디렉터리/파일 유형 충돌은 거부.

- v0.9.21: 전체 ROM 자동 패치는 IPS/BPS/Xdelta만 허용. BPS1 원본/결과/패치 CRC32 필수 검증 및 범위 검사. 3DS 내부 코드/파일 패치는 수동 유지. 다른 패치 자동 적용 추가 금지.

- v0.9.22: GC판 추출 N64 ROM의 예외는 헤더 확인한 .z64/.n64/.v64/.64만 허용. 기종 및 데이터/확장자 유지. GC 출처는 사용자 확인, 자동 변환 금지.

- v0.9.23: WUA 업데이트/DLC는 독립 타이틀로 통합, 원본 유지, Title ID/버전과 해시 검증, wua_contents 기반 적용 파일명. CIA DLC는 별도 설치 타이틀 유지(허위 통합 금지). 암호화 Wii U 패키지는 미지원.

- v0.9.24: 복호화 Wii U 폴더 원본/한글판 등록 시 WUA 자동 변환. app.xml 실제 Title ID/hex version 우선, meta.xml 본편 ID 업데이트 예외 허용. 폴더 구조/원본 해시 보존 및 재조립 검증. 암호화된 패키지 자동 복호화 금지.

- v0.9.25: 정상 복호화 Wii U 타이틀의 루트에만 있는 알려진 설치 패키지 잔여 파일을 WUA/추가 타이틀 등록 대상에서 제외. 원본 삭제 금지. 내부 게임 데이터는 확장자에 관계없이 유지. 암호화 전용 패키지 미지원.

- v0.9.26: Wii U 업데이트/DLC도 폴더 직접 WUA 변환. 기존 등록 폴더는 사용자가 선택한 변환 성공 후에만 휴지통 이동. 진행률 이벤트 제한, 원본 보존.

- v0.9.27: 검증된 프로그램 생성 WUA만 동일 볼륨에서 직접 이동 등록; 사용자 원본은 이동 금지. 내부 및 등록 SHA-256 검증 공유, 파일별 결과 검증 유지. 무손실 속도 우선 압축 레벨 3.

- v0.9.28: WUA 독립 64KiB 블록 멀티코어 병렬 압축, 최대 8 작업자와 유한 큐, 원래 블록 순서 및 전체 검증 유지. 다중 프레임을 단일 프레임으로 합치지 않음.

- v0.9.29: 직접 WUA 블록 통합 시 선택 타이틀 파일/해시/버전/경로 검증 유지, 참조 없는 경계 블록 가능. 본편 수집 완료 및 하위 미완료는 노란색(실제 상태/추천 유지), 화면 캐시는 한 읽기 스냅샷에만 제한.

- v0.9.30: Wii U 단일 한글패치 압축파일(ZIP/7z/RAR)을 게임명 한글패치 형식으로 등록하고 기존 등록분도 DB 백업 및 해시 확인 후 안전하게 이름 정리. 내부 파일/폴더 및 사용자 원본 보존. 업데이트/DLC 선택 창은 보관 파일명과 버전 표시, Title ID는 툴팁 유지. 게임명 변경 시 단일 업데이트/DLC WUA 이름도 갱신. 배포 완료. Windows CI 109개 통과(110개 중 Linux 전용 1개 제외), 공식 ZArchive 독립 교차 1개 통과. ZIP(1,292,754바이트) 및 SHA-256 자산 업로드 확인, CI 빌드 SHA-256과 릴리스 API 기록 일치. [CI](https://github.com/Propeex/Game-Archive/actions/runs/47042715089) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.30). 실제 사용자 파일, 네이티브 Windows DnD 및 자동 업데이트 설치는 미검증.
