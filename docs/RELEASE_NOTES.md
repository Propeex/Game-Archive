## Game Archive v0.6.0 — 3DS 한글패치

- 복호화된 .3ds/.cci/.cxi/.cia 본편의 내부 파일 교체 방식 추가.
- 한글패치 탭에 ZIP 또는 폴더를 드래그하고 한글판 생성 버튼에서 선택. RomFS/ExtractedRomFS, ExeFS/ExtractedExeFS, code.bin 및 DecryptedExHeader.bin 패치 지원.
- Luma 형식의 Title ID가 있는 경로는 원본 ID와 비교. 여러 패치 버전/중복 경로/위험한 ZIP 경로 차단. RAR/7z는 직접 풀어서 등록.
- 3DS/CCI는 3DS 또는 CIA, CXI/CIA는 CXI 또는 CIA 출력. 재구성 후 내부 패치 파일 및 콘텐츠 검증, 선택적 MD5/CRC32/SHA-256 검증, 한글판 탭 자동 등록.
- 3dstool v1.2.6 및 makerom v0.19.0 내장. 기존 전체 ROM IPS/Xdelta 기능 보존.
- 암호화된 원본, DLC/업데이트 CIA, 내부 code.ips/BPS, 전체 RomFS 이미지, 특수 다중 콘텐츠 CIA는 미지원. 재구성 파일은 정식 Nintendo 서명 파일이 아니며 실제 게임 및 기기에서의 구동은 별도 확인 필요.
- ROM, BIOS, 암호 키 및 실제 한글패치 파일은 포함하지 않음. 테스트에는 합성 데이터만 사용.

참고: 사용자가 제공한 네이버 원문은 접근 제한으로 직접 읽지 못했으며, 원문을 인용한 자료와 공식 도구 도움말 및 공개 형식 문서를 활용했다. [3dstool](https://github.com/dnasdw/3dstool) / [Project_CTR](https://github.com/3DSGuy/Project_CTR).
