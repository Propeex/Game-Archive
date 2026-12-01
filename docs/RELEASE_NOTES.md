## Game Archive v0.9.4

- 사용자가 제공한 ihaveamac/3DS-rom-tools 공개 seeddb 스냅샷(59,568바이트, 1,861개 고유 Title ID)을 내장. 첨부본과 원본 Git blob 일치 확인. SHA-256 ccdcea5e4465194158737462436ec10ae48669dd961902282ac2861e260d03c9.
- 이전 오류의 Title ID 00040000001BFC00 포함 확인. 사용자 로컬 seed 우선, 내장 DB 보조. 실제 NCCH seed 검증값이 일치해야만 사용.
- Boot9는 포함하지 않으며 최초 사용자 기기 추출/등록 유지. 기존 등록 파일 및 게임 원본 유지. 추가 seeddb 등록 가능.
- 출처: https://github.com/ihaveamac/3DS-rom-tools/blob/master/seeddb/seeddb.bin (원본 저장소 별도 라이선스 표기 확인되지 않음. 내장 자료는 사용자가 명시적으로 제공한 공개 데이터 스냅샷에 한정.)
- 실제 사용자 CIA 복호화/구동은 미검증.
