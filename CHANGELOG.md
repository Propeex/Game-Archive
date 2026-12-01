# Changelog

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
