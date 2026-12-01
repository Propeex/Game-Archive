## Game Archive v0.9.6

- BIOS 목록 보강: 50개 기종, 129개 고유 MD5 항목(기종별 중복 포함) 및 4개 ZIP 내부 ROM 검증 세트. Libretro 공식 문서, Batocera 검사 목록 및 DuckStation 참조. 지역/버전별 보관 목록으로 실제 구동 필수 조건과 다름. 3DS/NSW/NSW2/PS3/WIIU 및 검증 항목 없는 기종의 BIOS 탭/안내 숨김. 기존 파일은 삭제하지 않음. DS/DSi 개인별 펌웨어/NAND 등 변동 덤프의 범용 검증 미지원.
- CIA 재조립: makerom이 추가 CFA의 Program ID와 서명을 변경할 때 해당 제한된 헤더 변경만 허용. 본편 및 실제 데이터, 나머지 헤더, TMD SHA-256/버전/길이 검사 유지. 오류에 콘텐츠 인덱스 및 실패 단계 표시. 실제 사용자 CIA는 미검증.
