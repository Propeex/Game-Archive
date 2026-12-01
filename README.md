# Game Archive

Windows용 개인 게임 시리즈·수집·파일 관리 프로그램. 게임을 다운로드하거나 실행하는 런처가 아니라 사용자가 조사한 작품 정보 및 직접 보유한 파일을 관리하는 로컬 아카이브다.

## 다운로드 및 개발 상태
- [최신 릴리스 v0.4.0](https://github.com/Propeex/Game-Archive/releases/tag/v0.4.0) — [Windows ZIP 다운로드](https://github.com/Propeex/Game-Archive/releases/download/v0.4.0/Game_Archive_Windows.zip)
- Python 3.10~3.13 필요. 압축을 풀고 Game Archive.exe를 실행한다.
- Windows CI에서 핵심 및 Qt offscreen UI 자동 테스트 24개 통과, GUI 실행기 빌드, ZIP 패키징 및 SHA-256 자산 업로드 확인.
- 전체 프로그램 소스, 테스트, 기종 데이터 및 Windows 빌드 스크립트가 저장소에 등록되어 있다. GitHub Actions로 버전별 릴리스를 배포한다.
- 실제 Windows 탐색기 드래그 앤 드롭, 시작 시간 및 설치 용량 실측, 자동 업데이트 후 재시작은 아직 실환경 검증이 필요하다.
- 새 대화에서 [AGENTS.md](AGENTS.md), [docs/PROJECT.md](docs/PROJECT.md), [CHANGELOG.md](CHANGELOG.md), [Actions](https://github.com/Propeex/Game-Archive/actions)를 읽고 개발을 이어간다.

## 데이터 보존
사용자 DB: `%LOCALAPPDATA%\GameArchive\Library.sqlite3`. 게임 파일: 실행 파일 옆 `Library`, `BIOS`, `Trash`. 프로그램 업데이트는 코드만 교체한다. 실제 게임/BIOS/패치, 사용자 DB, 가상환경, 로그는 GitHub에 올리지 않는다.

## 배포
버전은 SemVer를 사용한다. 정식 릴리스 ZIP 및 SHA-256을 함께 제공한다. 자동 업데이트는 이 공개 저장소의 최신 안정 릴리스만 사용하며, 해시 검증 및 경로 제한을 거쳐 사용자 파일을 건드리지 않는다.
