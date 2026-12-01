## Game Archive v0.9.0

- CIA 한글판 생성 창에 CIA 분해 버튼. HackingToolkit9DS V12의 ExtractedRomFS/ExtractedExeFS/DecryptedExHeader.bin 구조를 참고해 기존 내장 엔진으로 분해, 탐색기 수동 수정, 확인 후 CIA 재조립 및 한글판 자동 등록. 기존 자동 패치 유지. 원본과 추가 콘텐츠 보존, 변경 없는 파일 재등록 차단.
- PC 복호화는 PyCTR로 기존 PC의 boot9.bin/boot9_prot.bin 및 선택적 seeddb.bin 활용. 개별 16진수 키 입력, SD 카드, 본체 실행 불필요. 키 자료 자체가 없는 상태의 복호화는 지원하지 않으며 키 다운로드/배포 없음. GodMode9 자체는 PC 실행 파일이 아님.
- GC 원본/한글판 RVZ 삽입 시 Wii와 동일한 ISO 자동 변환, 기종 매직/크기 검증, 원본 보존 및 진행률.
- 수동 분해는 CIA 본편 RomFS/ExeFS 및 ExHeader 수정에 한정. 추가 콘텐츠는 보존만 함. ExeFS 파일 목록은 고정. 상용 게임 구동 및 실제 사용자 boot9 복호화는 별도 검증 필요.
