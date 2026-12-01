# Changelog

## 0.6.0 — 2026-12-02 (GitHub 배포 완료)
- Windows CI 자동 테스트 37개 통과. 합성 3DS/CXI/CIA 재구성, RomFS 및 ExeFS 변경 내용 확인, 기존 파일 및 다른 파티션 보존, 해시 불일치와 잘못된 ZIP 경로 차단 테스트 성공.
- [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.6.0) / [Windows 빌드](https://github.com/Propeex/Game-Archive/actions/runs/46704239065). ZIP 및 SHA-256 자산 등록 확인. 실제 상용 게임의 실행/한글화 결과 및 실기 설치 호환성은 미검증.
- 복호화된 .3ds/.cci/.cxi/.cia 본편의 내부 파일 교체 방식 추가.
- 한글패치 탭에 ZIP 또는 폴더를 드래그하고 한글판 생성 버튼에서 선택. RomFS/ExtractedRomFS, ExeFS/ExtractedExeFS, code.bin 및 DecryptedExHeader.bin 패치 지원.
- Luma 형식의 Title ID가 있는 경로는 원본 ID와 비교. 여러 패치 버전/중복 경로/위험한 ZIP 경로 차단. RAR/7z는 직접 풀어서 등록.
- 3DS/CCI는 3DS 또는 CIA, CXI/CIA는 CXI 또는 CIA 출력. 재구성 후 내부 패치 파일 및 콘텐츠 검증, 선택적 MD5/CRC32/SHA-256 검증, 한글판 탭 자동 등록.
- 3dstool v1.2.6 및 makerom v0.19.0 내장. 기존 전체 ROM IPS/Xdelta 기능 보존.
- 암호화된 원본, DLC/업데이트 CIA, 내부 code.ips/BPS, 전체 RomFS 이미지, 특수 다중 콘텐츠 CIA는 미지원. 재구성 파일은 정식 Nintendo 서명 파일이 아니며 실제 게임 및 기기에서의 구동은 별도 확인 필요.
- ROM, BIOS, 암호 키 및 실제 한글패치 파일은 포함하지 않음. 테스트에는 합성 데이터만 사용.

## 0.5.0 — 2026-12-02 (GitHub 배포 완료)
- Windows CI: 자동 테스트 33개 모두 통과(실제 내장 Xdelta 라운드트립 및 Qt offscreen UI 포함). 초기 UI 테스트에서 발견된 화면 잔류 위젯 수정 후 재검증.
- [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.5.0) / [성공한 빌드](https://github.com/Propeex/Game-Archive/actions/runs/46685638134). ZIP 및 SHA-256 자산 업로드 확인.
- 파일별 MD5, CRC32, SHA-256 조회와 사용자 입력 해시 검사. IPS/Xdelta 결과의 세 종류 해시 검증.
- 공식 Xdelta 3.2.2 Windows x64 엔진 내장. 사용자 별도 설치 불필요.
- 수동 한글화 체크 제거. 원본 한국 지역 및 실제 한글판 등록으로 자동 상태 표시. 구동 관련 파일별 메모.
- 신규 원본 파일 이름은 게임 이름만 사용하며 지역은 메타데이터에 유지. 기존 파일은 강제 일괄 변경하지 않음. 파일명 고정 포맷 예외 유지.
- 추가 탭 제거 (파일이 있으면 먼저 휴지통 이동). 복원 시 탭 복구.
- 미수집/부분수집 빨강, 완료 기본색, 추천 녹색 우선. 시리즈와 세부 시리즈 굵게.
- 원작에서만 해당 원작과 관련작품의 추천 버전 복수 선택. 기존 추천 정보 DB 마이그레이션 보존.
- 롬 필요 없음 체크 및 PC 기본 면제. 선택한 추가 탭은 수집 기준에 포함.

## 0.4.0 — 2026-12-01 (GitHub 배포 완료)
- Qt Essentials 전환, 앱 전용 venv의 불필요 구성요소 정리 및 시작 검사 단축.
- 트리 들여쓰기 배경 통일, 설정/휴지통 상단 이동.
- 없는 파일 묶음 등록 정보 정리, BIOS 해시 검사와 중복 방지, BIOS 휴지통.
- 날짜 정밀도, 시리즈 범위 연결, 모든 원작 아래 합본 표시, 관련작품 우측 패널.
- 안정 릴리스 확인 및 ZIP SHA-256 검증/허용 파일 목록/교체 및 재시작.
- Windows GitHub Actions에서 핵심 22개와 Qt offscreen UI 2개, 총 24개 통과. Windows GUI 실행기 빌드 및 ZIP/체크섬 배포 완료. [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.4.0) / [CI](https://github.com/Propeex/Game-Archive/actions/runs/46661747878).
- 실제 Windows 탐색기 드래그, GUI 시각적 확인, 시작 시간/용량 실측 및 업데이트 재시작은 미검증.
- 기존 v0.3의 날짜 정밀도는 완벽하게 복구할 수 없음. 알려진 BIOS 해시가 없는 기종은 자동 검증 불가.

## 0.3
회색 다크 테마, GUI 실행기, 월/일 입력, 다대다 관련작품 DB.

## 0.2
기종 카탈로그, BIOS, 파일명/날짜, 해시, 패치, 휴지통, 사용자 DB 분리.

## 0.1
기본 시리즈·게임 계층과 파일 묶음.
