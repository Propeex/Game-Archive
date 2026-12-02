# Game Archive

Windows용 개인 게임 시리즈·수집·파일 관리 프로그램. 게임을 다운로드하거나 실행하는 런처가 아니라 사용자가 조사한 작품 정보 및 직접 보유한 파일을 관리하는 로컬 아카이브다.

## 다운로드 및 개발 상태
- [최신 릴리스](https://github.com/Propeex/Game-Archive/releases/latest) — Windows ZIP 다운로드.
- v0.9.2: seeddb 등록 및 복호화 오류 세분화.
- v0.9.1: 최초 Boot9 추출 안내 및 검증된 로컬 자료 영구 등록.
- v0.9.0: CIA 수동 분해/재조립, 로컬 복호화 자료 자동 인식, GC RVZ→ISO.
- v0.8.0: 암호화 본편, 다중 콘텐츠 CIA, DLC 탭 및 별도 복호화 작업용 사본.
- v0.7.1: 암호화된 업데이트 CIA 등록 및 사용자 소유 AES 키를 통한 로컬 복호화.
- v0.7.0: 3DS 업데이트 적용판 생성 및 우선 한글패치, Dolphin LZMA 압축 해제 수정.
- v0.6.3: RVZ 변환 실시간 단계별 진행률·속도·예상 잔여 시간.
- v0.6.2: BIOS 전체 수집 목록, 한글패치 보관 전용, 원본/한글판 파일명 정리.
- v0.6.1: Wii RVZ 삽입 시 ISO 자동 변환. 최초 사용 시 공식 DolphinTool 자동 다운로드.
- v0.6.0: 복호화된 3DS/CIA/CXI 내부 RomFS·ExeFS 한글패치 및 재구성, 3DS 도구 내장.
- v0.5.0: MD5/CRC32/SHA-256, Xdelta 내장, 파일 기반 한글화 상태, 추가 탭 제거, 원작별 복수 추천, ROM 면제 및 목록 색상 개편.
- Python 3.10~3.13 필요. 압축을 풀고 Game Archive.exe를 실행한다.
- v0.9.2 Windows CI 52개 통과, 빌드 및 릴리스 성공. ZIP/체크섬 업로드 확인.
- 네이티브 Windows 탐색기 드래그, 시작 시간 및 설치 용량 실측, 자동 업데이트 후 재시작은 실환경 확인이 필요하다.
- 새 대화에서 [AGENTS.md](AGENTS.md), [docs/PROJECT.md](docs/PROJECT.md), [CHANGELOG.md](CHANGELOG.md)를 읽고 이어간다.

## 데이터 보존
사용자 DB: `%LOCALAPPDATA%\GameArchive\Library.sqlite3`. 게임 파일: 실행 파일 옆 `Library`, `BIOS`, `Trash`. 프로그램 업데이트는 코드만 교체한다. 실제 게임/BIOS/패치, 사용자 DB, 가상환경, 로그는 GitHub에 올리지 않는다.

## 배포
버전은 SemVer를 사용한다. 정식 릴리스 ZIP 및 SHA-256을 함께 제공한다. 자동 업데이트는 이 공개 저장소의 최신 안정 릴리스만 사용하며, 해시 검증 및 경로 제한을 거쳐 사용자 파일을 건드리지 않는다.

- v0.9.3: seeddb 중복 등록 안내 개선 및 필요한 Title ID 검사 (배포 검증 중).

- v0.9.4: 사용자 제공 공개 seeddb 스냅샷 1,861개 내장, Boot9는 사용자 등록 유지. Windows CI 53개 통과, 배포 완료.

- v0.9.5: CIA 수동 편집 창 비모달화 및 작업 중 한글패치 탭 사용. Windows CI 54개 통과 및 배포 완료.

- v0.9.6: BIOS 검증 목록 확장 및 CIA 추가 콘텐츠 재조립 검증 수정. Windows CI 56개 통과 및 배포 완료.

- v0.9.7: CIA 비연속 콘텐츠 번호 및 전체 버전 보존, 검증 메시지 개선. Windows CI 56개 통과 및 배포 완료.

- v0.9.8: 롬 필요 없음 게임 파란색 표시 (배포 완료).

- v0.9.9: 휴지통 비우기 및 ROM 면제 파란색 표시. Windows CI 58개 통과 및 배포 완료.

- v0.9.10: 관련 버전 없는 작품 자동 추천 (0.9.11에 포함).

- v0.9.11: 3DS 한글 업데이트 보관함 및 자동 추천. Windows CI 62개 통과 및 배포 완료.

- v0.9.12: 독립 원작과 관련 작품 역할 동시 지원, 기존 관련 작품 원작 등록 (Windows CI 65개 통과, 배포 완료).

- v0.9.13: Nintendo Switch 약칭 NS/NS2로 통일 및 기존 DB 자동 호환 (Windows CI 67개 통과, 배포 완료).

- v0.9.14: 복수 기종 동시 출시 및 수집 완료 자동 추천 (Windows CI 71개 통과, 배포 완료).

- v0.9.15: 시작 시 전체 카테고리 접기 및 갱신 시 펼침 상태 유지 (Windows CI 73개 통과, 배포 완료).

- v0.9.16: 추가 기종 검색 및 복수 선택 (Windows CI 74개 통과, 배포 완료).
