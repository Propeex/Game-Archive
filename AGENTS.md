# Game Archive — 개발 인수인계 지침

## 첫 단계
README.md, docs/PROJECT.md, CHANGELOG.md를 읽고 실제 저장소 소스, 테스트, 최신 릴리스를 확인한다. 문서의 구현 예정 항목을 완료로 간주하지 않는다. 한국어 사용자 UI를 유지한다. 사용자의 최신 요구가 문서보다 우선한다.

## 절대 변경 금지 원칙
- 사용자 게임/롬/한글패치/BIOS/세이브/DB를 GitHub에 업로드하지 않는다.
- 사용자 DB는 %LOCALAPPDATA%\GameArchive 아래에 별도 저장한다. 프로그램 옆 Library, BIOS, Trash의 실제 파일은 유지한다.
- 가져오기/내보내기는 복사, 삭제는 휴지통, 자동 업데이트는 프로그램 파일만 교체한다. DB 마이그레이션 및 정리 전에는 백업한다.
- 원작과 파생작의 공유 관계는 단일 작품 ID를 사용한다. 합본을 원작마다 복제하지 않는다.
- 기능은 자동화하되 UI는 무채색 다크 테마, 최소 버튼, 드래그 중심으로 유지한다.
- BIOS는 알려진 해시로 검증한다. 이름만 일치하는 임의 파일을 정식 BIOS로 받아들이지 않는다. 해시 미등록 특수 파일은 별도 관리한다.
- 파일명 고정 형식과 참조 파일(CUE, M3U 등)은 구동을 망가뜨리지 않도록 처리한다.

## 개발/검증/릴리스
현재 코드 구조는 _internal/app.py (PySide6 GUI), core.py (SQLite Store), legacy.py (하위 파일 처리), platforms.py (기종/BIOS 카탈로그), updater.py (릴리스 업데이트), launcher.c (Windows GUI 실행기)이다. 소스가 업로드되지 않았다면 최신 ZIP에서 이 구조를 복원한다.
- 핵심 테스트: cd _internal && python -m unittest -v test_core test_updater
- UI 테스트: python -m unittest -v test_ui (Qt Essentials 필요; offscreen은 실제 Windows DnD를 대체하지 못함)
- SemVer. 변경할 때마다 CHANGELOG.md, docs/PROJECT.md의 현재 상태, _internal/updater.py VERSION 및 version.txt를 일치시킨다.
- 실제 Windows 테스트와 CI 결과를 확인한다. 미검증 기능은 명시한다.
- 릴리스 자산 이름은 Game_Archive_Windows.zip 및 Game_Archive_Windows.zip.sha256. 최신 안정 릴리스만 자동 설치 대상으로 사용한다.
- 임시 다운로드 후 SHA-256 검증, ZIP 파일 허용 목록 검사, 프로그램 종료 후 교체, 실패 시 기존 파일 복원, 다시 시작. 사용자 파일이나 .venv를 포함하지 않는다.
