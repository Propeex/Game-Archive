## Game Archive v0.9.2

- Boot9/seeddb 공통 복호화 오류를 seed 누락, seed 검증값 불일치, seeddb 형식 오류, NCCH 초기화 실패로 구분. 실패한 Title ID를 표시.
- 설정의 3DS seeddb 등록 및 필요한 경우 오류 후 등록 안내 창 제공. 본인 기기에서 만든 seeddb.bin만 PC 로컬 3DSKeys 폴더에 저장하고 기존 항목과 병합.
- 해당 게임의 seed 검증값을 검사하며 비-seed 암호화에는 별도 seeddb를 요구하지 않음. Boot9 재등록 불필요.
- 실제 상용 게임 복호화는 미검증. 키/seed 자료를 내장하거나 다운로드하지 않음.
