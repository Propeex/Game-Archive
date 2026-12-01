# Game Archive

Windows용 개인 게임 시리즈·수집·파일 관리 프로그램. 게임을 다운로드하거나 실행하는 런처가 아니라 사용자가 조사한 작품 정보 및 직접 보유한 파일을 관리하는 로컬 아카이브다.

## 개발 상태
- 기존 v0.3은 Python/PySide6/SQLite 기반 ZIP으로 개발되었다.
- 다음 버전 목표: v0.4.0. GUI 문제 수정, 시작 속도/용량 개선, BIOS 검증, 합본의 다중 트리 표시, 발매일 정밀도, 관련작품 패널, 자동 업데이트 및 GitHub 릴리스.
- 이 저장소는 최초 초기화 중이며, 소스 업로드 및 Windows 검증/실제 릴리스 여부는 [CHANGELOG.md](CHANGELOG.md)와 [Releases](https://github.com/Propeex/Game-Archive/releases)에서 확인한다.
- 새 대화 또는 개발 도구에서 작업할 때 [AGENTS.md](AGENTS.md)와 [docs/PROJECT.md](docs/PROJECT.md)를 우선 읽는다.

## 데이터 보존
사용자 DB: `%LOCALAPPDATA%\GameArchive\Library.sqlite3`. 게임 파일: 실행 파일 옆 `Library`, `BIOS`, `Trash`. 프로그램 업데이트는 코드만 교체한다. 실제 게임/BIOS/패치, 사용자 DB, 가상환경, 로그는 GitHub에 올리지 않는다.

## 배포
버전은 SemVer를 사용한다. 정식 릴리스 ZIP 및 SHA-256을 함께 제공한다. 자동 업데이트는 이 공개 저장소의 최신 안정 릴리스만 사용하며, 해시 검증 및 경로 제한을 거쳐 사용자 파일을 건드리지 않는다.
