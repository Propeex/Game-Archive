Game Archive v0.6.1 | Windows 10/11 x64 development preview
GitHub: https://github.com/Propeex/Game-Archive
Releases: https://github.com/Propeex/Game-Archive/releases

업데이트 설치:
1. 기존 프로그램을 종료합니다. 기존 설치 폴더 및 %LOCALAPPDATA%\GameArchive를 백업합니다.
2. ZIP의 Game Archive.exe와 _internal 파일을 기존 프로그램 폴더에 덮어씁니다.
   Library, BIOS, Trash, 기존 _internal/.venv는 보존합니다. Xdelta는 v0.5.0부터 내장합니다.
3. Game Archive.exe를 실행합니다. Python 3.10~3.13이 필요합니다.
   첫 설치 또는 v0.3에서 처음 이동할 때 Qt Essentials 설치/정리로 시간이 걸릴 수 있습니다.
   이후 전용 venv의 검사 마커를 사용합니다. 문제 발생 시 _internal/startup.log를 확인하세요.
   GUI 실행기는 CMD 없이 실행되며, Python을 포함한 독립 실행형 EXE는 아닙니다.

v0.4.0:
- Qt Essentials 전환, 앱 전용 가상환경의 PySide6 Addons 제거 및 설치 검사 단축.
- 트리 분기와 행 배경색 통일, 설정과 휴지통 우측 상단.
- 실제 파일이 모두 없어진 묶음의 등록 기록 제거(직전 DB 백업). 게임 정보는 보존.
  다중 파일의 부분 누락은 잘못된 완료 표시를 피하려고 기존 목록을 보존합니다.
- BIOS MD5가 알려진 값과 맞지 않으면 등록 거부. 동일 파일 중복 방지.
  기존 불일치 BIOS는 파일별 삭제 가능. 휴지통에서 복구 가능.
  해시 없는 BIOS 후보는 자동 확인하지 않으므로 구동 관련 파일로 보관해야 합니다.
- 날짜 미입력 월/일은 XX. 실제 파일 수정일에는 1을 사용.
  기존 v0.3 날짜는 1이 실제 입력인지 생략인지 구별 불가능하여 추정합니다.
- 같은 최상위 시리즈에서만 새 관련작품 연결, 하나의 합본 ID를 원작별 트리 아래 표시.
- 파일 탭 2/3, 관련작품 패널 1/3. 생성/연결/해제 아이콘, 더블클릭 이동.
  연결을 해제하려면 관련작품 선택, 새 연결은 리스트의 빈 공간을 클릭해 선택 해제.
- 시작 후 GitHub 안정 릴리스 확인, SHA-256 검증, 허용된 코드 파일만 교체 및 재시작.
  네트워크 실패 시 기존 프로그램을 계속 사용합니다.
  자동 업데이트는 v0.4.0부터 작동하도록 작성되었고, v0.3은 수동으로 처음 이동해야 합니다.

개발: GitHub 저장소의 소스와 CI를 사용합니다. 게임, BIOS, 사용자 DB는 저장소에 올리지 않습니다.
검증: 자동 테스트와 빌드 결과는 GitHub Actions에서 확인하세요. 실제 Windows GUI, 드래그 앤 드롭, 설치 속도/크기 감소 실측, 업데이트 재시작은 별도 실환경 테스트가 필요합니다.

## Game Archive v0.5.0

- 파일별 MD5, CRC32, SHA-256 조회와 사용자 입력 해시 검사. IPS/Xdelta 결과의 세 종류 해시 검증.
- 공식 Xdelta 3.2.2 Windows x64 엔진 내장. 사용자 별도 설치 불필요.
- 수동 한글화 체크 제거. 원본 한국 지역 및 실제 한글판 등록으로 자동 상태 표시. 구동 관련 파일별 메모.
- 신규 원본 파일 이름은 게임 이름만 사용하며 지역은 메타데이터에 유지. 기존 파일은 강제 일괄 변경하지 않음. 파일명 고정 포맷 예외 유지.
- 추가 탭 제거 (파일이 있으면 먼저 휴지통 이동). 복원 시 탭 복구.
- 미수집/부분수집 빨강, 완료 기본색, 추천 녹색 우선. 시리즈와 세부 시리즈 굵게.
- 원작에서만 해당 원작과 관련작품의 추천 버전 복수 선택. 기존 추천 정보 DB 마이그레이션 보존.
- 롬 필요 없음 체크 및 PC 기본 면제. 선택한 추가 탭은 수집 기준에 포함.

기존 v0.4.0 자동 업데이트 허용 목록 호환을 위해 Xdelta 공식 ZIP은 core.py에 빌드 시 포함하고 패치 실행 시 임시 폴더에 추출한다. 업스트림 SHA-256 고정 검증. Windows x64 전용. Python 3.10–3.13 필요. 기존 사용자 DB와 Library/BIOS/Trash 보존. 실제 Windows 탐색기 드래그, GUI 표시, 자동 업데이트 재시작은 별도 실환경 확인 필요.

Xdelta: https://github.com/jmacd/xdelta/releases/tag/v3.2.2 (Apache-2.0 및 업스트림 배포본의 제3자 고지).

## Game Archive v0.6.0 — 3DS 한글패치

- 복호화된 .3ds/.cci/.cxi/.cia 본편의 내부 파일 교체 방식 추가.
- 한글패치 탭에 ZIP 또는 폴더를 드래그하고 한글판 생성 버튼에서 선택. RomFS/ExtractedRomFS, ExeFS/ExtractedExeFS, code.bin 및 DecryptedExHeader.bin 패치 지원.
- Luma 형식의 Title ID가 있는 경로는 원본 ID와 비교. 여러 패치 버전/중복 경로/위험한 ZIP 경로 차단. RAR/7z는 직접 풀어서 등록.
- 3DS/CCI는 3DS 또는 CIA, CXI/CIA는 CXI 또는 CIA 출력. 재구성 후 내부 패치 파일 및 콘텐츠 검증, 선택적 MD5/CRC32/SHA-256 검증, 한글판 탭 자동 등록.
- 3dstool v1.2.6 및 makerom v0.19.0 내장. 기존 전체 ROM IPS/Xdelta 기능 보존.
- 암호화된 원본, DLC/업데이트 CIA, 내부 code.ips/BPS, 전체 RomFS 이미지, 특수 다중 콘텐츠 CIA는 미지원. 재구성 파일은 정식 Nintendo 서명 파일이 아니며 실제 게임 및 기기에서의 구동은 별도 확인 필요.
- ROM, BIOS, 암호 키 및 실제 한글패치 파일은 포함하지 않음. 테스트에는 합성 데이터만 사용.

참고: 사용자가 제공한 네이버 원문은 접근 제한으로 직접 읽지 못했으며, 원문을 인용한 자료와 공식 도구 도움말 및 공개 형식 문서를 활용했다. [3dstool](https://github.com/dnasdw/3dstool) / [Project_CTR](https://github.com/3DSGuy/Project_CTR).

## Game Archive v0.6.1

- Wii 원본/한글판 탭에 RVZ를 삽입하면 자동으로 ISO 변환 후 등록. 원본 RVZ는 변경하거나 삭제하지 않음.
- DolphinTool 2512 공식 Windows x64 배포본을 최초 사용 시 자동 다운로드하여 SHA-256 검증 후 로컬 캐시. 별도 설치나 사용자 설정 불필요. 첫 변환에는 인터넷과 Windows 기본 tar.exe 필요. 프로그램 릴리스 용량/업데이트 허용 목록 유지.
- 스크럽 없이 변환. RVZ 헤더/ISO 크기/디스크 헤더 검사, 용량 부족 및 변환 실패 시 전체 신규 파일 묶음 롤백. ISO에는 기존 이름 및 발매일 규칙 적용.
- Wii 이외 기종과 기존 등록 RVZ에는 자동 변환하지 않음. 압축 안의 RVZ는 직접 풀어서 등록.
