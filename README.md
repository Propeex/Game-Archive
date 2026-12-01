# Game Archive

Windows용 개인 게임 시리즈·수집·파일 관리 프로그램. 게임을 다운로드하거나 실행하는 런처가 아니라 사용자가 조사한 작품 정보 및 직접 보유한 파일을 관리하는 로컬 아카이브다.

## 다운로드 및 개발 상태
- [최신 릴리스](https://github.com/Propeex/Game-Archive/releases/latest) — Windows ZIP 다운로드.
- v0.6.2: BIOS 전체 수집 목록, 한글패치 보관 전용, 원본/한글판 파일명 정리.
- v0.6.1: Wii RVZ 삽입 시 ISO 자동 변환. 최초 사용 시 공식 DolphinTool 자동 다운로드.
- v0.6.0: 복호화된 3DS/CIA/CXI 내부 RomFS·ExeFS 한글패치 및 재구성, 3DS 도구 내장.
- v0.5.0: MD5/CRC32/SHA-256, Xdelta 내장, 파일 기반 한글화 상태, 추가 탭 제거, 원작별 복수 추천, ROM 면제 및 목록 색상 개편.
- Python 3.10~3.13 필요. 압축을 풀고 Game Archive.exe를 실행한다.
- v0.6.1 Windows 자동 테스트 40개 통과(실제 DolphinTool 왕복 변환 포함), 합성 3DS/CXI/CIA 재구성과 Xdelta 라운드트립 성공, 릴리스 ZIP 및 체크섬 배포 확인. 전체 소스와 Windows 테스트/빌드/배포는 GitHub Actions를 사용한다. 실제 릴리스 및 테스트 결과는 [Actions](https://github.com/Propeex/Game-Archive/actions)에서 확인한다.
- 네이티브 Windows 탐색기 드래그, 시작 시간 및 설치 용량 실측, 자동 업데이트 후 재시작은 실환경 확인이 필요하다.
- 새 대화에서 [AGENTS.md](AGENTS.md), [docs/PROJECT.md](docs/PROJECT.md), [CHANGELOG.md](CHANGELOG.md)를 읽고 이어간다.

## 데이터 보존
사용자 DB: `%LOCALAPPDATA%\GameArchive\Library.sqlite3`. 게임 파일: 실행 파일 옆 `Library`, `BIOS`, `Trash`. 프로그램 업데이트는 코드만 교체한다. 실제 게임/BIOS/패치, 사용자 DB, 가상환경, 로그는 GitHub에 올리지 않는다.

## 배포
버전은 SemVer를 사용한다. 정식 릴리스 ZIP 및 SHA-256을 함께 제공한다. 자동 업데이트는 이 공개 저장소의 최신 안정 릴리스만 사용하며, 해시 검증 및 경로 제한을 거쳐 사용자 파일을 건드리지 않는다.
