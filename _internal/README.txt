Game Archive v0.4.0 | Windows 10/11 x64 development preview
GitHub: https://github.com/Propeex/Game-Archive
Releases: https://github.com/Propeex/Game-Archive/releases

업데이트 설치:
1. 기존 프로그램을 종료합니다. 기존 설치 폴더 및 %LOCALAPPDATA%\GameArchive를 백업합니다.
2. ZIP의 Game Archive.exe와 _internal 파일을 기존 프로그램 폴더에 덮어씁니다.
   Library, BIOS, Trash, 기존 _internal/.venv 및 xdelta3.exe는 보존합니다.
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
