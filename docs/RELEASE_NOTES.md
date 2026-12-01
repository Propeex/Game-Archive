## Game Archive v0.9.1

- 최초 암호화된 3DS 파일 처리 시 Boot9 등록 안내 창 표시. GodMode9 추출 단계와 참고 링크, 로컬 파일 등록 버튼 제공.
- boot9.bin(64 KiB) 또는 boot9_prot.bin(32 KiB)의 보호 영역 SHA-256 검증 후 %LOCALAPPDATA%\GameArchive\3DSKeys에 저장. 원본 파일을 변경하지 않으며, 이름만 같은 잘못된 파일은 거부.
- 이후 자동 인식: 반복 선택 및 키 입력 불필요. 평문 파일은 안내하지 않으며, 등록 취소 시 해당 작업만 중단. Boot9/OTP 등 저작권 자료는 릴리스에 포함하거나 업로드하지 않음.
- GodMode9 본체 추출은 최초 준비에만 필요할 수 있고, 이미 추출된 자료도 등록 가능. 일부 게임은 별도의 seeddb.bin 필요.
- 참고: https://ihaveamac.github.io/dump.html 및 https://3ds.hacks.guide/ko_KR/godmode9-usage.html
