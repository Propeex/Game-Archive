# Changelog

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
