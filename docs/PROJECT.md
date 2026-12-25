# 프로젝트 목적과 현재 요구사항

## 목적
역사가 긴 게임 시리즈의 원작, 하위 시리즈, 이식·리메이크·리마스터·합본과 실제 소장 ROM/한글패치/BIOS를 사용자 PC에서 체계적으로 관리하는 Windows 프로그램. 파일 다운로드 및 게임 실행은 목적이 아니다. 작품 정보는 사용자가 조사하여 입력한다.

## 확정된 기능
- 최상위 시리즈와 선택적 세부 시리즈는 이름만 입력. 좌측 하단 시리즈 생성은 최상위 전용, 상세 화면에서 세부 시리즈 및 게임 생성.
- 게임의 이름, 발매 연·월·일, 기종, 롬 필요 없음 옵션. 한글화는 실제 파일을 기준으로 표시. 모르는 월·일은 XX 표시, 파일 수정 시간은 생략된 값에 1을 사용. 기종 검색은 한국어/영문/약칭, 결과 한글(약칭), 목록/상세/추천은 약칭.
- 발매일순 정렬, 통합 검색, 수집 상태 작은 아이콘 및 미완료 빨강/완료 기본색/추천 녹색 우선. 시리즈/세부시리즈 굵은 글씨. 별도의 수집 열/수집률·헤더 불필요. 초기 상세 화면은 빈 화면.
- 관련작품은 여러 원작에 연결 가능한 단일 ID. 같은 최상위 시리즈 안에서만 새 연결. 모든 연결 원작 아래에 동일 작품 표시. 추천 버전은 원작 상세에서만 해당 원작 및 연결 작품 중 복수 선택.
- 상세 파일 탭 영역 약 2/3, 우측 관련작품 패널 약 1/3. 생성/연결/연결 해제 아이콘. 선택하면 연결 버튼이 해제 버튼으로 변경. 더블클릭으로 이동. 기존 관련작품 대화 버튼 제거.
- 원본 필수 탭, 한글판/한글패치/구동 관련 탭은 사용자 추가, BIOS는 해당 기종 탭. 공식 한글판은 원본에 저장. 파일 있는 탭에서 드래그 안내 숨김. 파일 추가/복사는 드래그로만.
- 지역 자동 인식 후 사용자 확인(일본·북미·유럽·세계·한국); 파일별 버전 메모. 새 원본 파일명은 게임명만, 지역은 별도 메타데이터. 한글판/한글패치는 기존 접미사 유지. 디스크 묶음과 CUE/M3U 참조 수정. 고정 이름 형식 제외. 보관된 게임 관련 파일 수정 날짜 발매일 적용, 공용 BIOS 제외.
- SHA-256 중복/무결성, 파일별 MD5/CRC32/SHA-256 표시 및 비교. IPS/Xdelta 패치, 세 종류 결과 해시 비교. Xdelta 3.2.2 공식 Windows x64 배포 ZIP 내장. PC는 정보 등록만, 기타 기종의 ROM 면제 체크 가능.
- BIOS 기종 공용, 새 게임의 필요 BIOS 안내, MD5 검증·중복 방지·삭제/휴지통 복원. 해시 미등록 BIOS를 자동 검증하지 않음.
- DB는 설치 폴더와 분리, 백업/내보내기/가져오기. 완전히 사라진 파일 묶음의 등록 정보는 백업 후 제거, 시리즈/게임 정보는 유지. 부분 누락 다중 파일 묶음은 완전한 것으로 잘못 표시하지 않도록 보존.
- 무채색 다크 테마, 트리 분기 배경 동일 색, 좁은 들여쓰기, 전용 아이콘. 설정/휴지통 우측 상단. CMD 없는 실행. 앱 전용 환경에서 불필요 Qt Addons 제거 및 최초 설치 이후 의존성 검사 생략.

## 버전 및 개발 상태
- v0.1: 초기 계층 및 파일 보관.
- v0.2: 기종 109개 및 BIOS 후보 33개, 파일 자동명/날짜, IPS, 데이터 분리, 휴지통, DB 백업.
- v0.3: 회색 UI, GUI 런처, 관련작품 다대다 DB, 발매일 월·일. 사용자가 Windows에서 검은 트리 배경, BIOS 중복/검증 실패, 합본 표시 누락, 성능 문제 등을 확인함.
- v0.4.0: 전체 앱 소스와 테스트를 GitHub에 등록했으며, Windows Actions에서 24개 자동 테스트(핵심 22개, Qt offscreen UI 2개) 통과. Windows GUI 실행기 빌드 및 [GitHub 릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.4.0) ZIP/체크섬 배포 확인. 릴리스 소스 커밋 33d64800c5bf02cb684671d1fe0b430e7b522947. [빌드 기록](https://github.com/Propeex/Game-Archive/actions/runs/46661747878).
- 실제 Windows 시작 속도, 설치 용량 감소 실측, GUI 시각 확인 및 네이티브 드래그, 자동 업데이트 재시작은 미검증. 기존 날짜의 실제 1일 입력과 생략 여부를 v0.3 DB에서 구별할 수 없어 보수적으로 추정한다.
- 개발 기준은 GitHub main 브랜치. 새 버전은 소스 변경과 버전 파일 커밋 → CI 테스트/빌드 → 실제 릴리스 자산 확인까지 수행한다.

## 후속 개발
기종/BIOS 해시 데이터의 완전성, Windows 시각적 검증과 성능 측정, 특수 멀티파일 형식과 Xdelta, 실제 업데이터 실패/재시작 검증. 소스의 테스트 결과와 최신 사용자 피드백을 바탕으로 수정한다.

## v0.5.0 추가 규칙
- 파일별 MD5, CRC32, SHA-256 조회와 사용자 입력 해시 검사. IPS/Xdelta 결과의 세 종류 해시 검증.
- 공식 Xdelta 3.2.2 Windows x64 엔진 내장. 사용자 별도 설치 불필요.
- 수동 한글화 체크 제거. 원본 한국 지역 및 실제 한글판 등록으로 자동 상태 표시. 구동 관련 파일별 메모.
- 신규 원본 파일 이름은 게임 이름만 사용하며 지역은 메타데이터에 유지. 기존 파일은 강제 일괄 변경하지 않음. 파일명 고정 포맷 예외 유지.
- 추가 탭 제거 (파일이 있으면 먼저 휴지통 이동). 복원 시 탭 복구.
- 미수집/부분수집 빨강, 완료 기본색, 추천 녹색 우선. 시리즈와 세부 시리즈 굵게.
- 원작에서만 해당 원작과 관련작품의 추천 버전 복수 선택. 기존 추천 정보 DB 마이그레이션 보존.
- 롬 필요 없음 체크 및 PC 기본 면제. 선택한 추가 탭은 수집 기준에 포함.
- 기존 v0.4 DB의 단일 추천을 복수 추천 테이블로 마이그레이션하고 기존 데이터 백업. 한국 이외 지역의 원본을 등록한 경우 공식 한글화 없음으로 표시하는 사용자 지정 규칙은 실제 발매판 언어를 완전히 판별하지는 않는다.

- v0.5.0 배포 완료: 릴리스 소스 커밋 d25b77e0544e6607e4d442e638218ae5ab3af4d6; Windows CI 33개 테스트 통과(내장 Xdelta 실제 인코드/디코드, Qt UI 포함). [빌드](https://github.com/Propeex/Game-Archive/actions/runs/46685638134) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.5.0). 네이티브 UI/업데이트 재시작 실사용 검증은 아직 필요하다.

## v0.6.0 3DS 추가 규칙
- 복호화된 .3ds/.cci/.cxi/.cia 본편의 내부 파일 교체 방식 추가.
- 한글패치 탭에 ZIP 또는 폴더를 드래그하고 한글판 생성 버튼에서 선택. RomFS/ExtractedRomFS, ExeFS/ExtractedExeFS, code.bin 및 DecryptedExHeader.bin 패치 지원.
- Luma 형식의 Title ID가 있는 경로는 원본 ID와 비교. 여러 패치 버전/중복 경로/위험한 ZIP 경로 차단. RAR/7z는 직접 풀어서 등록.
- 3DS/CCI는 3DS 또는 CIA, CXI/CIA는 CXI 또는 CIA 출력. 재구성 후 내부 패치 파일 및 콘텐츠 검증, 선택적 MD5/CRC32/SHA-256 검증, 한글판 탭 자동 등록.
- 3dstool v1.2.6 및 makerom v0.19.0 내장. 기존 전체 ROM IPS/Xdelta 기능 보존.
- 암호화된 원본, DLC/업데이트 CIA, 내부 code.ips/BPS, 전체 RomFS 이미지, 특수 다중 콘텐츠 CIA는 미지원. 재구성 파일은 정식 Nintendo 서명 파일이 아니며 실제 게임 및 기기에서의 구동은 별도 확인 필요.
- ROM, BIOS, 암호 키 및 실제 한글패치 파일은 포함하지 않음. 테스트에는 합성 데이터만 사용.

- v0.6.0 배포 완료: 릴리스 소스 커밋 7248c35d596a2e60e8c6ec191242a80f81fb90c9; Windows CI 37개 자동 테스트 통과. [빌드](https://github.com/Propeex/Game-Archive/actions/runs/46704239065) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.6.0). 3dstool 및 makerom 배포 ZIP의 SHA-256을 빌드에 고정했다. 패키지에서 별도 키 자료 제외. 실제 상용 게임 구동 및 실기 설치는 미검증.

## v0.6.1 Wii RVZ
- Wii 원본/한글판 탭에 RVZ를 삽입하면 자동으로 ISO 변환 후 등록. 원본 RVZ는 변경하거나 삭제하지 않음.
- DolphinTool 2512 공식 Windows x64 배포본을 최초 사용 시 자동 다운로드하여 SHA-256 검증 후 로컬 캐시. 별도 설치나 사용자 설정 불필요. 첫 변환에는 인터넷과 Windows 기본 tar.exe 필요. 프로그램 릴리스 용량/업데이트 허용 목록 유지.
- 스크럽 없이 변환. RVZ 헤더/ISO 크기/디스크 헤더 검사, 용량 부족 및 변환 실패 시 전체 신규 파일 묶음 롤백. ISO에는 기존 이름 및 발매일 규칙 적용.
- Wii 이외 기종과 기존 등록 RVZ에는 자동 변환하지 않음. 압축 안의 RVZ는 직접 풀어서 등록.

- v0.6.1 배포 완료: 릴리스 소스 커밋 d02d451b58cd65aed765bb68b0ae6e5f965843fd; Windows CI 40개 자동 테스트 통과. 합성 Wii 디스크 RVZ→ISO SHA-256 일치, 등록 및 롤백 테스트 성공. [빌드](https://github.com/Propeex/Game-Archive/actions/runs/46705442470) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.6.1). 실제 상용 게임과 사용자 PC 테스트는 미실시.

## v0.6.2 변경 사항
- BIOS 수집 목록의 모든 등록 해시 항목을 충족해야 완료. 남은 파일을 계속 표시하며 해시 미등록 후보는 별도로 표시(파일명만으로 검증하지 않음). 지역별 대체 BIOS도 수집 목록 기준으로 개별 표시하며 실제 구동 필수 여부와는 구분.
- 한글패치 묶음별 보관용 아이콘 토글. 보관 전용은 자동 생성 버튼과 패치 후보에서 제외. 보관용 패치만 있으면 한글판 생성은 수집 완료의 필수 조건이 아님.
- 비한국 지역 원본: 게임명 지역판. 한국 원본 및 한글판: 게임명. 원본 하단 지역 중복 표시 제거, 리비전 메모 유지.
- 기존 관리된 원본/한글판 이름을 최초 화면 로딩 시 자동 변경. DB 백업, CUE/M3U 참조 갱신, 휴지통 포함. 고정 파일명 포맷과 불완전/충돌/비정형 묶음은 안전을 위해 보존하고 안내.

실제 사용자 파일과 Windows 탐색기 드래그/자동 업데이트 실환경 테스트는 별도 필요.

- v0.6.2 릴리스 ZIP 및 체크섬 배포 확인. Windows 테스트/빌드/배포 단계 성공. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46708080037) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.6.2). 소스 커밋 14802adae2174faeeaf543dfde49ac45c797f4c9. 실제 사용자 보관 파일 마이그레이션 미검증.

## v0.6.3 진행률
- Wii RVZ 자동 ISO 변환 시 하단 실시간 진행 표시: 현재 단계, 파일명, 처리량/전체 크기, 백분율 및 측정 가능한 경우 속도/현재 단계 예상 잔여 시간.
- 원본 SHA-256, DolphinTool 다운로드/검증/압축 해제, 변환, 결과 SHA-256, 라이브러리 등록을 구분. 변환 진행률은 ISO 출력 파일 크기 기반 추정치이며 검증 완료 전 작업 완료로 표시하지 않는다.
- 해시 계산 읽기 버퍼를 4 MiB로 변경. 기존 무스크럽 변환, 검증, 중복 검사 및 원본 보존 유지. 실제 대용량 상용 게임의 속도 향상은 측정하지 않음.
- 크기를 알 수 없는 단계는 퍼센트 대신 동작 중 표시. 다른 파일 등록 작업에도 단계 표시 적용.

- v0.6.3 Windows 테스트/빌드 및 릴리스 자산 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46709485904) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.6.3). 소스 커밋 532848dbac0bfde7aa8b90106d4ef18447699902. 실제 대용량 Wii 게임 변환 속도 실측 미실시.

## v0.7.0
- 3DS 업데이트 탭 추가: 복호화된 단일 콘텐츠 본편 업데이트 CIA 등록, Title ID 대조, RomFS/ExeFS 병합 및 ExHeader 적용. 원본은 유지하며 원본 탭에 게임명 지역판 업데이트 적용 파일 등록.
- 한글판 생성 시 업데이트 적용판을 우선 사용. 여러 적용판은 선택 가능. 업데이트 및 원본을 별도 보존.
- Dolphin 7z 압축 해제에서 Windows tar의 LZMA 미지원 오류 해결: py7zr 사용. 기존 캐시 재사용, 최초 실행에 의존성 설치.
- 제한: 암호화된 CIA, DLC, 다중 콘텐츠 업데이트, 실행 코드 없는 업데이트는 미지원. 합성 데이터 CI 검증과 실제 게임 구동은 구분.

- v0.7.0 배포 완료: 릴리스 소스 커밋 9c5565b4edd812fef0863f407151289d1d9b3096. Windows CI 49개 통과, 실제 도구를 이용한 합성 3DS 업데이트 병합/한글패치 연계, LZMA 및 RVZ 왕복 변환 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46711183443) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.7.0). 실제 사용자 환경은 미검증.

## v0.7.1
- 암호화된 단일 콘텐츠 3DS 업데이트 CIA도 업데이트 탭에 등록 가능. 등록 시 TMD의 Title ID/버전 및 콘텐츠 범위를 검사하며 암호화된 상태 자체로 거부하지 않는다.
- 적용 시 사용자가 직접 보유한 해당 타이틀의 복호화된 Title Key 또는 티켓에 대응하는 Common Normal Key를 입력하면 CIA 콘텐츠 복호화 및 TMD SHA-256 확인. 내부 NCCH가 암호화된 경우 해당 콘텐츠의 Primary/Secondary Normal Key 입력 필요.
- 키는 작업 중 메모리에서만 사용, DB/로그/배포본에 저장하지 않음. 키 내장, 키 검색 또는 다운로드 없음. 원본 CIA 보존, 임시 복호화 파일은 작업 후 제거.
- NCCH ExHeader/ExeFS/ROMFS superblock 해시 검증 후 기존 업데이트 병합 및 한글패치 연계. 잘못된 키는 작업 중단.
- 기존 복호화된 본편과 단일 콘텐츠 업데이트 지원 유지. 다중 콘텐츠, DLC, 암호화된 본편, 키 자동 도출 및 실제 상용 게임 호환성은 미지원/미검증. 임시 복호화 CIA는 공식 서명된 설치 파일이 아님.

- v0.7.1 배포 완료: 릴리스 소스 커밋 b6036b1e10816595a75e41d0fb465010d7110221. Windows CI 49개 통과. 합성 CIA/NCCH 복호화 및 잘못된 키 거부 테스트 성공. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46714035351) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.7.1). 실제 상용 게임 및 Common Normal Key 입력 경로의 실사용 미검증.

## v0.8.0
- 암호화된 3DS/CCI/CXI/CIA 본편도 로컬 사용자 소유 키로 복호화 후 업데이트 및 내부 한글패치 작업 가능. 원본/업데이트 키를 별도로 입력하며 콘텐츠별 Normal Key 지정 지원.
- 다중 콘텐츠 CIA 복호화 및 검증. 일반 업데이트의 본편과 추가 비실행 콘텐츠를 구분해 병합하며 CIA는 추가 콘텐츠 보존, 3DS는 표준 설명서/Download Play 파티션에 한정. 별도 실행 콘텐츠 및 비표준 카트리지 파티션은 자동 병합하지 않음.
- DLC 전용 탭: DLC CIA 등록, 암호화된 콘텐츠를 로컬 키로 복호화한 별도 작업용 CIA 생성. 일부 콘텐츠만 있는 DLC도 지원. DLC는 별도 타이틀이므로 본편 롬에 합치지 않음. 수정된 CIA는 공식 서명 파일이 아니며 설치/실행 호환성 미검증.
- 키 내장/외부 조회/저장 없음. 각 콘텐츠의 TMD SHA-256 및 NCCH 내부 해시 검사, 원본 보존. 키 자동 도출, 모든 특수 콘텐츠/실기 호환성은 지원 또는 검증하지 않음.

- v0.8.0 배포 완료: ef9445042e28bd186f2faa62ddcfdd0bc79132f4. Windows CI 49개 통과. 합성 암호화 본편 CXI 복호화 후 재구성, 다중 CIA와 DLC 복호화 검증. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46715206567) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.8.0). 실제 추가 파티션 병합, 모든 암호화 조합 및 DLC 설치/상용 게임 구동은 미검증. 카드 본편이 평문이고 추가 파티션만 암호화된 경우 CIA 출력에서 별도 키 처리 개선이 필요할 수 있다.

## v0.9.0
- CIA 한글판 생성 창에 CIA 분해 버튼. HackingToolkit9DS V12의 ExtractedRomFS/ExtractedExeFS/DecryptedExHeader.bin 구조를 참고해 기존 내장 엔진으로 분해, 탐색기 수동 수정, 확인 후 CIA 재조립 및 한글판 자동 등록. 기존 자동 패치 유지. 원본과 추가 콘텐츠 보존, 변경 없는 파일 재등록 차단.
- PC 복호화는 PyCTR로 기존 PC의 boot9.bin/boot9_prot.bin 및 선택적 seeddb.bin 활용. 개별 16진수 키 입력, SD 카드, 본체 실행 불필요. 키 자료 자체가 없는 상태의 복호화는 지원하지 않으며 키 다운로드/배포 없음. GodMode9 자체는 PC 실행 파일이 아님.
- GC 원본/한글판 RVZ 삽입 시 Wii와 동일한 ISO 자동 변환, 기종 매직/크기 검증, 원본 보존 및 진행률.
- 수동 분해는 CIA 본편 RomFS/ExeFS 및 ExHeader 수정에 한정. 추가 콘텐츠는 보존만 함. ExeFS 파일 목록은 고정. 상용 게임 구동 및 실제 사용자 boot9 복호화는 별도 검증 필요.

- v0.9.0 배포 완료: 8bb5e19eacfa425392668ced3f890728be21fc61. Windows CI 성공, 합성 CIA 수동 분해/재조립 및 GC/Wii RVZ 왕복 변환 검증. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46719213915) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.0). 실제 boot9/seeddb 자료 복호화 및 상용 게임 구동은 별도 검증 필요. PC에 필요한 자료 자체가 없는 경우 복호화 불가.

## v0.9.1
- 최초 암호화된 3DS 파일 처리 시 Boot9 등록 안내 창 표시. GodMode9 추출 단계와 참고 링크, 로컬 파일 등록 버튼 제공.
- boot9.bin(64 KiB) 또는 boot9_prot.bin(32 KiB)의 보호 영역 SHA-256 검증 후 %LOCALAPPDATA%\GameArchive\3DSKeys에 저장. 원본 파일을 변경하지 않으며, 이름만 같은 잘못된 파일은 거부.
- 이후 자동 인식: 반복 선택 및 키 입력 불필요. 평문 파일은 안내하지 않으며, 등록 취소 시 해당 작업만 중단. Boot9/OTP 등 저작권 자료는 릴리스에 포함하거나 업로드하지 않음.
- GodMode9 본체 추출은 최초 준비에만 필요할 수 있고, 이미 추출된 자료도 등록 가능. 일부 게임은 별도의 seeddb.bin 필요.
- 참고: https://ihaveamac.github.io/dump.html 및 https://3ds.hacks.guide/ko_KR/godmode9-usage.html

- v0.9.1 배포 완료 (51개 테스트 통과): https://github.com/Propeex/Game-Archive/actions/runs/46721177862

## v0.9.2
- Boot9/seeddb 공통 복호화 오류를 seed 누락, seed 검증값 불일치, seeddb 형식 오류, NCCH 초기화 실패로 구분. 실패한 Title ID를 표시.
- 설정의 3DS seeddb 등록 및 필요한 경우 오류 후 등록 안내 창 제공. 본인 기기에서 만든 seeddb.bin만 PC 로컬 3DSKeys 폴더에 저장하고 기존 항목과 병합.
- 해당 게임의 seed 검증값을 검사하며 비-seed 암호화에는 별도 seeddb를 요구하지 않음. Boot9 재등록 불필요.
- 실제 상용 게임 복호화는 미검증. 키/seed 자료를 내장하거나 다운로드하지 않음.

- v0.9.2 배포 완료: 29e6750cb0eeba77e9b26f6930a0f1566095e796. Windows CI 52개 통과, ZIP/체크섬 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46722691350) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.2). 사용자 게임 복호화 미검증.

## v0.9.3
- 등록된 seeddb에 해당 게임의 Title ID가 없는 경우 등록 자체의 성공과 필요한 seed의 존재 여부를 구분해 안내. 확인 버튼으로 오류 창을 닫으면 자동 재등록 창을 열지 않음.
- 오류 창의 '다른 seeddb 등록' 버튼은 선택 사항. 해당 Title ID를 포함하지 않는 파일을 다시 선택하면 등록하지 않고 구체적으로 안내. 기존 로컬 DB는 유지하며 필요한 파일을 선택했을 때 병합.
- 설정의 seeddb 등록 창에서 현재 로컬 항목 수 확인. 실제 사용자 게임의 seed는 자동 생성하거나 다운로드하지 않음. 필요한 seed가 없는 경우 본인 게임의 올바른 복호화 자료 또는 복호화된 백업이 필요.

- v0.9.3 배포 완료: https://github.com/Propeex/Game-Archive/actions/runs/46723798439

## v0.9.4
- 사용자가 제공한 ihaveamac/3DS-rom-tools 공개 seeddb 스냅샷(59,568바이트, 1,861개 고유 Title ID)을 내장. 첨부본과 원본 Git blob 일치 확인. SHA-256 ccdcea5e4465194158737462436ec10ae48669dd961902282ac2861e260d03c9.
- 이전 오류의 Title ID 00040000001BFC00 포함 확인. 사용자 로컬 seed 우선, 내장 DB 보조. 실제 NCCH seed 검증값이 일치해야만 사용.
- Boot9는 포함하지 않으며 최초 사용자 기기 추출/등록 유지. 기존 등록 파일 및 게임 원본 유지. 추가 seeddb 등록 가능.
- 출처: https://github.com/ihaveamac/3DS-rom-tools/blob/master/seeddb/seeddb.bin (원본 저장소 별도 라이선스 표기 확인되지 않음. 내장 자료는 사용자가 명시적으로 제공한 공개 데이터 스냅샷에 한정.)
- 실제 사용자 CIA 복호화/구동은 미검증.

- v0.9.4 배포 완료 (Windows CI 53개 통과): https://github.com/Propeex/Game-Archive/actions/runs/46724772922

## v0.9.5
- CIA 분해 완료 후 수동 편집 창을 비모달(NonModal)로 변경. 메인 화면과 한글패치 탭에서 파일을 탐색/드래그해 외부로 꺼낼 수 있음. 분해 후 기존 한글패치 탭이 있으면 자동 이동.
- 작업 폴더와 확인/취소 버튼 유지. 상태 표시줄에서 작업 창/폴더 다시 열기 가능. 다른 게임을 보더라도 작업 대상 ID 고정. 재조립 후 해당 게임 한글판 탭으로 이동.
- 분해/재조립 및 다른 파일 처리 작업 중 동시 실행 방지. 재조립 실패 시 작업 폴더 유지. 취소 전 임시 변경 삭제 확인. 수동 편집 중 DB 가져오기/항목 삭제/종료/자동 업데이트 보류.
- v0.9.4 내장 seeddb 및 Boot9 사용자 등록 방식 유지.

- v0.9.5 배포 완료: b95f8896b2626666b02ebd60c407ed0680a7c081. Windows CI 54개 통과, ZIP/체크섬 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46725311446) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.5). 실제 Windows 탐색기 드래그 동작은 사용자 환경에서 추가 검증 필요.
- 사용자 개발 완료 기준: 매 변경마다 테스트·빌드·정식 릴리스·자산 확인까지 수행하고 문서 갱신. 별도 배포 요청을 기다리지 않는다.

## v0.9.6
- BIOS 목록 보강: 50개 기종, 129개 고유 MD5 항목(기종별 중복 포함) 및 4개 ZIP 내부 ROM 검증 세트. Libretro 공식 문서, Batocera 검사 목록 및 DuckStation 참조. 지역/버전별 보관 목록으로 실제 구동 필수 조건과 다름. 3DS/NSW/NSW2/PS3/WIIU 및 검증 항목 없는 기종의 BIOS 탭/안내 숨김. 기존 파일은 삭제하지 않음. DS/DSi 개인별 펌웨어/NAND 등 변동 덤프의 범용 검증 미지원.
- CIA 재조립: makerom이 추가 CFA의 Program ID와 서명을 변경할 때 해당 제한된 헤더 변경만 허용. 본편 및 실제 데이터, 나머지 헤더, TMD SHA-256/버전/길이 검사 유지. 오류에 콘텐츠 인덱스 및 실패 단계 표시. 실제 사용자 CIA는 미검증.

- v0.9.6 배포 완료: b8018e314365555c2017367ea31fd5395c2ffb6c. Windows CI 56개 통과, ZIP/체크섬 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46728004288) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.6). 사용자 실제 CIA의 결과 및 모든 BIOS 변형은 별도 검증 필요.

## v0.9.7
- CIA 재조립 공통 경로에서 makerom `-ver`로 전체 16비트 버전을 명시. 추가 콘텐츠 번호가 불연속일 때 makerom의 dense contentPath 접근 문제를 회피하도록 연속 임시 번호로 패키징한 후 TMD/헤더 비트맵/티켓 콘텐츠 권한 번호를 원래대로 복원. 본편/추가 콘텐츠의 실제 바이트, ID, TMD SHA-256 및 버전 재검증. 수정된 티켓/TMD는 정식 서명된 자료가 아님.
- 오류 메시지에서 콘텐츠 번호 불일치와 버전 불일치 분리, 기대값/생성값 표시. 기존 데이터 보존. 메트로이드 프라임 페더레이션 포스 일본판 실제 파일 미검증; 합성 비연속 콘텐츠/비영(非零) 메이저 버전으로 회귀 테스트.

- v0.9.7 배포 완료: 20375c5a533e292f6f381abd0194d47f06ac39bb. Windows CI 56개 통과, ZIP/체크섬 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46729754820) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.7). makerom 버전 비트 손실 재현 및 보정, 비연속 인덱스 합성 업데이트 통합 테스트 통과. 실제 사용자 CIA 결과 미검증.

## v0.9.8
- ‘롬 필요 없음’ 지정 게임은 메인 트리 및 관련 작품 목록에서 파란색(#79adff)으로 표시. 추천/수집 상태 색보다 우선하며 추천 별 및 수집 상태 아이콘은 유지. 체크 해제 시 기존 색상 복원. PC 자동 ROM 면제에도 적용.

## v0.9.9
- 휴지통 창에 '휴지통 비우기' 추가. 확인 후 게임 파일 및 BIOS 휴지통의 파일과 삭제된 번들 기록만 영구 삭제. 현재 Library/BIOS 및 별도 '_보관된_삭제파일'은 유지. 링크/접합점 보호, 활성 ID 충돌 시 중단, 일부 삭제 실패 시 남은 기록 보존. 작업은 백그라운드 Job에서 실행.
- v0.9.8의 ROM 면제 파란색 표시 유지 (추천 별과 상태 아이콘 유지).

- v0.9.8 배포 완료: https://github.com/Propeex/Game-Archive/actions/runs/46734464194
- v0.9.9 배포 완료: bc13cf392cf26f386c937e740198671fb02464dd. Windows CI 58개 통과, ZIP/체크섬 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46734751056) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.9).

## v0.9.10
- 관련 버전 없는 원작을 자동 추천. 기존 및 신규 작품에 즉시 적용, 별 표시와 추천 색상 적용, 선택 버튼 대신 자동 추천 표시. 관련판 추가 시 자동 추천 해제, 마지막 관련판 삭제/연결 해제 시 자동 추천 복원. 수동 추천 기록은 변경하지 않음. ROM 면제 파란색 우선 유지. 실제 미등록 이식작의 존재 여부는 외부 조회하지 않음.

## v0.9.11
- 3DS 선택형 탭 ‘한글 업데이트’ 추가. 업데이트 CIA 형식 검증, 독립 보관 폴더 07_한글업데이트, 메모/해시/휴지통/복원/탭 제거 지원. 수집 상태에도 반영. 본편 한글판이나 일반 업데이트 적용판으로 자동 간주하지 않으며 일반 업데이트 자동 병합 대상은 변경하지 않음.
- v0.9.10 자동 추천 기능 포함. 마지막 관련판 연결 해제 시 원작 자동 추천이 복원되는 기존 테스트 기대값 수정.

- v0.9.11 배포 완료: 5373d5abd4fad9e9dc3a1a83eb658e9623f2e8c4. Windows CI 62개 통과, ZIP/체크섬 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46815685988) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.11). v0.9.10 자동 추천 포함. 기존 업데이트 병합 동작 유지.

## v0.9.12
- 독립 원작인 게임도 같은 최상위 시리즈의 다른 원작에 관련 작품으로 연결 가능. 한 작품 ID와 파일 보관함을 공유하며 독립 원작 위치와 연결된 원작 아래에 표시. 관련 작품 별칭은 중첩하지 않음.
- 독립 원작 상세에 관련 작품과 연결된 원작 목록을 별도로 표시. 기존 관련 작품은 '원작으로도 등록'으로 같은 시리즈의 독립 원작 위치로 이동하며 ID, 파일, 추천 및 기존 연결 보존. 자기 연결과 순환 관계 차단. 추천은 원작별 독립 유지.

- v0.9.12 배포 완료: ffdfd4b04792494ab19dc33512e9bed585d208be. Windows CI 65개 통과, ZIP(1,263,326바이트) 및 SHA-256 자산 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46817956336) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.12). 합성 파일 및 Qt offscreen으로 양방향 표시, 독립 추천, 승격/연결 해제/원작 삭제 후 파일 보존 검증. 실제 사용자 DB 및 네이티브 Windows UI는 미검증.

## v0.9.13
- 닌텐도 스위치와 스위치 2의 표준 표시/저장 코드를 NSW·NSW2에서 NS·NS2로 변경. 기존 DB 및 가져온 DB의 게임/관련작품 코드는 백업 후 자동 변환. 게임 ID, 파일 경로, 해시, 추천, ROM 면제 및 기종별 파일 형식 정책 보존. 기존 NSW/NSW2 검색 및 입력 호환 유지. 미지원 BIOS 자료는 이동하거나 삭제하지 않음.

- v0.9.13 배포 확인: https://github.com/Propeex/Game-Archive/actions/runs/46818648366

## v0.9.14
- 한 작품에 여러 기종을 지정. 발매일/이름/관련 관계와 추천은 작품 공통, 기종별 원본·한글판·패치·BIOS·수집 상태·ROM 면제·휴지통은 분리. 기종은 세대순으로 정렬하고 2개 이상이면 상세 화면을 세로로 균등 분할(필요 시 스크롤). 기존 기종과 파일 경로는 보존하며 파일이 남아 있는 기종 제거는 차단.
- 자동 추천은 관련 작품이 없고 모든 활성 기종의 수집이 완료된 경우에만 표시. 기존 수동 추천 유지.

- v0.9.14 배포 완료: 67e6c8d1e60eac6835678e025c2a250ab1d59c5b. Windows CI 71개 전체 통과, ZIP(1,266,269바이트) 및 SHA-256 자산 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46821058611) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.14). 초기 실패에서 편집 창 sqlite3.Row 처리, Qt 위젯 분리 후 참조 오류 및 오래된 상세 탭 잔류를 수정. 합성 파일 및 Qt offscreen으로 기종별 보관, 수집 완료 자동 추천, 탭 분리, 기종 제거·재추가와 화면 정리 검증. 실제 사용자 DB, 네이티브 Windows UI 및 대규모 라이브러리 실측은 미검증.

## v0.9.15
- 시작 시 시리즈·세부 시리즈·관련 작품을 모두 접힌 상태로 표시. 실행 중 자동 갱신 시 사용자가 펼친 항목만 유지하며 모두 접은 상태도 보존. 명시적 작품 이동 시 대상 경로만 펼치고 검색 시 필요한 경로를 일시적으로 펼친 뒤 검색 해제 시 기존 상태를 복원.

- v0.9.15 배포 완료: Windows CI 73개 통과, ZIP(1,266,593바이트) 및 SHA-256 자산 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46822553893) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.15). 실제 사용자 DB 및 네이티브 UI는 미검증.

## v0.9.16
- 추가 기종 선택 창에서 한글·영문·약칭(기존 NSW/NSW2 포함) 실시간 검색 지원. 여러 기종을 체크하여 한 번에 추가할 수 있으며 검색어 변경 후에도 선택 유지. 이미 지정된 기종 제외, 선택 수 표시 및 세대순 추가 목록 정렬.

- v0.9.16 배포 완료: e51f2764e00963cdabde732ad8480926b44b37a0. Windows CI 74개 전체 통과, ZIP(1,267,183바이트) 및 SHA-256 자산 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46823317932) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.16). Qt offscreen에서 한글·영문·기존 약칭 검색, 검색 간 체크 유지, 중복 제외, 취소 및 세대순 정렬 검증. 실제 사용자 DB와 네이티브 Windows UI는 미검증.

## v0.9.17
- 복수 기종 게임 상세 화면의 기종별 '롬 필요 없음' 체크박스 제거. 기존 정보 수정 창의 설정과 저장된 기종별 ROM 면제 값, 수집 상태 및 읽기 전용 안내 문구 유지. DB 스키마 및 파일 변경 없음.

- v0.9.17 배포 완료: Windows CI 75개 테스트 및 정식 배포 성공; ZIP(1,267,218바이트) 및 SHA-256 자산 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46827573143) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.17).

## v0.9.18
- Wii U WUA 수동 한글판 생성: 등록 원본 WUA 선택 → 타이틀별 code/content/meta 분해 → 외부 패처 또는 파일 교체 → WUA 재조립 및 SHA-256/파일 트리 비교 → 한글판 탭에 별도 등록. 본편·업데이트·DLC 타이틀 폴더 유지, 원본 파일 변경 없음. 수정 없는 결과, 손상된 WUA, 위험 경로 및 타이틀 폴더 변경 차단. 실패 시 수동 작업 폴더 유지 및 재시도 가능. WUA 내부 ZArchive v1 호환 구현, 기존 Zstandard 의존성 사용; 별도 Wii U 키나 외부 실행 파일 불필요. Graphic Pack 런타임 패치 자동 통합, WUD/WUX 변환 및 암호화 디스크 분해는 미지원. 실제 상용 WUA 및 Cemu 구동은 미검증.
- Wii U 한글패치 단일 파일과 code/content/meta/aoc 폴더 경로 및 이름 보존.

- v0.9.18 배포 완료: df544f1eab47b4d86e52bc65c38ff01ceb6c5125. Windows CI 79개 전체 통과, ZIP(1,272,501바이트) 및 SHA-256 자산 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46829989085) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.18). 합성 WUA의 본편/업데이트/DLC 분해, 수정·재조립, 원본 SHA-256 보존, 무수정/위험 경로/손상 거부, 한글패치 폴더명 보존 및 Qt 모델리스 창 검증. 실제 상용 WUA, 독립 ZArchive/Cemu 구동 및 네이티브 Windows 조작은 미검증.

## v0.9.19
- WUA 경로 비교를 공식 ZArchive의 ASCII 바이트 대소문자 규칙으로 수정. UTF-8/CP1252 원본 바이트 보존 및 Windows 이름 충돌의 가역적 작업 경로 처리, 실제 중복 경로·위험 경로 차단과 구체적 오류 표시. 공식 ZArchive v0.1.2 고정 소스 교차 검증을 릴리즈 필수 조건으로 추가.
- 단일 WUA 원본/한글판은 표준 파일명으로 등록·이름 변경. 기존 등록된 단일 WUA는 SHA-256 확인 및 DB 백업 후 안전하게 이름 통일. WUD/WUX·폴더 기반 파일명 정책은 유지.
- 한글패치 읽기 전용 분석 기능 추가. IPS/Xdelta 전체 파일 적용만 자동 실행 지원(명시적 선택 필요), 3DS 내부 파일 교체는 CIA 수동 작업으로 제한. WUA 전체 바이너리 패치는 재조립 데이터 검증 후 등록. Graphic Pack, 전용 패처는 수동.
- 주요 기종의 권장 보관 형식을 상세 기종 제목/원본 보관함 툴팁에 표시. 기존 포맷 허용 및 GC/WII RVZ→ISO 정책 유지; 일괄 변환/삭제 없음. 작업 복구와 생성 이력은 미추가.

- v0.9.19 배포 완료: 3250fdb92deffb7744b7defaa29843ac60bbdcfc. Windows CI 83개 통과(84개 중 공식 교차 검증 1개는 Linux 전용), 독립 ZArchive v0.1.2 Linux 양방향 테스트 1개 통과, ZIP(1,274,849바이트) 및 SHA-256 자산 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46835877005) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.19). 합성 WUA의 특수문자·UTF-8 이름/경로 보존과 재조립, 기존 WUA 파일명 마이그레이션, 패치 읽기 전용 분석 및 권장 형식 툴팁 검증. 실제 사용자 오류 WUA·상용 WUA·Cemu 실행은 미검증.

## v0.9.20
- WUA 분해 오류 `0000000000000000_v0/meta/iconTex.tga` 대응: code/content/meta를 갖춘 0 ID 타이틀 허용, 원래 타이틀 ID는 변경하지 않음. 같은 이름의 중복 파일 노드는 첫 파일을 원래 위치에 추출하고 이후 파일을 고유 임시 이름으로 별도 보존. 재조립 시 원래 파일명/조회 순서 복원 및 각 노드 해시 검증. 중복 디렉터리/파일 충돌과 위험 경로는 차단. 완전히 동일한 데이터 범위 참조 및 인덱스에 포함된 후미 블록 허용. 실제 사용자 WUA는 미확보.

- v0.9.20 배포 완료: 29165fab3cdbd47659cf2917a673705f41643bca. Windows CI 84개 통과(85개 중 독립 교차 검증 1개는 Linux 전용), 공식 ZArchive v0.1.2 Linux 양방향 테스트 1개 통과, ZIP(1,276,030바이트) 및 SHA-256 자산 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46836927274) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.20). 합성 0 ID WUA의 동일 iconTex.tga 노드 분해·수정·재조립, 원본/중복 데이터 해시 보존 및 중복 파일 삭제 거부 검증. 실제 사용자 WUA 및 Cemu 구동 미검증.

## v0.9.21
- BPS1 (.bps) 한글패치 지원: 등록/읽기 전용 분석/한글판 생성의 IPS·BPS·Xdelta 선택 목록에 통합. BPS 원본 크기와 원본·결과·패치 CRC32 필수 검증, 4가지 명령 및 가변 정수 처리, 겹치는 TargetCopy를 제한된 메모리로 처리. 오류/불일치 결과는 등록하지 않고 임시 파일 삭제, 기존 원본 보존. 3DS 내부 code.bps/ RomFS·ExeFS 패치는 전체 ROM 자동 적용 후보에서 제외하고 수동 처리 유지. 별도 프로그램 설치 불필요.

- v0.9.21 배포 완료: 7b70e3f8c7fdba54288ceaeb2aa0c35973ff8fa7. Windows CI 88개 통과(89개 중 독립 교차 검증 1개는 Linux 전용), 공식 ZArchive v0.1.2 Linux 양방향 테스트 1개 통과. ZIP(1,278,354바이트) 및 SHA-256 자산 업로드 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46884825123) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.21). BPS 4가지 명령, 가변 정수 및 메타데이터, 겹치는 TargetCopy, 원본/결과/패치 CRC32 오류 거부, 결과 해시 확인, 원본 보존, 3DS 내부 code.bps 분리, Qt 패치 선택 창 검증. 실제 사용자 BPS 파일 및 네이티브 Windows 조작은 미검증.

## v0.9.22
- GC판에서 추출한 N64 ROM(Zelda 시간의 오카리나 GC 등) 예외 등록 지원. `.z64`, `.n64`, `.v64` 및 `.64`는 실제 N64 헤더(세 바이트 순서) 확인 후 GC 원본/한글판으로 보관. 선택한 GC 기종, 파일 확장자 및 원본 바이트를 유지하고 ISO로 변환하지 않음. 기존 IPS/BPS/Xdelta 패치 사용 가능. GC 디스크 이미지 또는 GC 출처를 검증하는 것은 아니며 다른 기종 확장자 규칙은 유지.

- v0.9.22 배포 완료: 7b39759e16a71d02232ff5df843c11f712f6e461. Windows CI 90개 통과(91개 중 독립 교차 검증 1개는 Linux 전용), 공식 ZArchive v0.1.2 Linux 양방향 테스트 1개 통과. ZIP(1,279,211바이트) 및 SHA-256 자산 업로드 확인, 빌드 해시 일치. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46919561823) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.22). GC 추출 N64 ROM 4종 확장자 등록, 원본 바이트 보존, GC 기종 유지, BPS 패치 및 한글판 등록, 잘못된 헤더와 타 기종 등록 거부 검증. 실제 사용자 젤다 GC 추출 파일과 에뮬레이터 구동은 미검증.

## v0.9.23
- Wii U 업데이트/DLC 탭 및 통합판 생성: 개별 WUA 또는 복호화된 타이틀 폴더(meta/meta.xml 포함) 등록, 본편 WUA와 선택한 업데이트/DLC를 독립 타이틀로 결합. Title ID/지역/버전 검증, 기존 포함 데이터 보존, 낮은 버전·동일 버전 데이터 충돌·다른 게임 거부. 모든 입력 원본 유지, 재조립 파일 트리 및 SHA-256 비교 후 별도 등록. 암호화 APP/H3, WUD/WUX 복호화는 미지원.
- 적용 상태에 따라 원본 파일명 `게임명 XX판 업데이트 적용`, `게임명 XX판 DLC 적용`, `게임명 XX판 업데이트, DLC 적용` 사용. WUA 타이틀 정보를 DB에 저장(기존 DB 백업), 통합판 우선 한글패치 선택, 선택한 추가 탭의 실제 통합 상태를 수집 완료에 반영. 기존 3DS 업데이트 병합/명명 유지 및 공통 명명 함수 정리. 3DS DLC는 별도 설치 타이틀이므로 본편에 합치거나 허위 적용 표시하지 않음. 실제 Cemu/3DS 구동은 미검증.

- v0.9.23 배포 완료: f1cc41ecb678d9db7d5fd8a056dd3a6421bf2f58. Windows CI 93개 통과(94개 중 Linux 전용 1개 제외), 공식 ZArchive 교차 테스트 1개 통과, ZIP(1,283,388바이트) 및 SHA-256 자산 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46928588311) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.23).

## v0.9.24
- 복호화된 Wii U 본편 폴더를 원본/한글판 보관함에 등록하면 자동 WUA 변환. 단일 code/content/meta 폴더 또는 본편+업데이트+DLC 타이틀별 하위 폴더 묶음 지원. code/app.xml(16진수 버전), code/cos.xml, meta/meta.xml, 본편 RPX ELF 헤더, Title ID/지역, 안전 경로·파일 구조 검사. 원본 폴더 보존, 빈 폴더와 파일명 유지, 프로그램 드라이브 임시 WUA에 직접 압축하고 파일별 SHA-256 검증 후 등록, 실패 시 정리. 불명확한 추가 파일은 누락 없이 오류로 표시. 암호화 APP/H3 및 WUD/WUX 직접 변환 미지원.
- Wii U 업데이트/DLC 메타데이터: 실제 업데이트 meta.xml에 본편 ID가 들어갈 수 있어 app.xml의 실제 ID와 16진수 버전을 우선 사용. 기존 meta-only 자료 호환 유지, 본편과 관계없는 타이틀 차단. 기존 통합판 명명·수동 한글패치 흐름 유지.

- v0.9.24 배포 완료: aecda3751d802aef2abf86312b5a44de3324c35d. Windows CI 97개 통과(98개 중 Linux 전용 1개 제외), 공식 ZArchive v0.1.2 양방향 교차 테스트 1개 통과. ZIP(1,285,427바이트) 및 SHA-256 자산 업로드 확인, 빌드 해시 일치. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46929318112) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.24). 복호화 폴더 WUA 변환, 본편/업데이트/DLC 통합, app.xml 16진수 버전 및 meta.xml 본편 ID 처리, 파일별 SHA-256과 빈 폴더/원본 보존, 잘못된 폴더 거부, Qt 등록 경로 검증. 실제 상용 Wii U 폴더 및 Cemu 구동, 네이티브 Windows DnD는 미검증.

## v0.9.25
- 복호화 Wii U 게임 폴더와 WUP/NUS 설치 패키지가 함께 있는 경우 등록 오류 개선. 정상적인 복호화 타이틀 구조/메타데이터/RPX 검증을 통과한 폴더 바로 아래의 8자리 16진수 `.app`/`.h3`, `title.tmd`/`title.tik`/`title.cert`만 변환·등록 대상에서 제외. `code/content/meta/aoc` 내부 파일과 원본 설치 패키지 전체는 보존. 여러 타이틀을 포함한 경우 각 검증된 타이틀 바로 아래에만 적용. 미확인 추가 파일, 불완전한 복호화, 암호화 패키지 단독은 계속 거부. Wii U 업데이트/DLC 폴더 등록에도 동일 규칙 적용, 혼재 폴더의 app.xml 필수 확인.

- v0.9.25 배포 완료: 6390d654e58046b6f41b41b6866afd6bd1dfc2df. Windows CI 99개 통과(100개 중 Linux 전용 1개 제외), 공식 ZArchive v0.1.2 양방향 교차 테스트 1개 통과. ZIP(1,286,114바이트) 및 SHA-256 자산 업로드 확인, 빌드 해시 일치. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46930425922) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.25). 설치 패키지 잔여 APP/H3/TMD/TIK/CERT 혼재 폴더 변환, 내부 동명 파일과 원본 보존, 업데이트/DLC 혼재 폴더 및 알 수 없는 파일/불완전한 복호화 거부 검증. 실제 사용자 게임 폴더 및 Cemu 구동은 미검증.

## v0.9.26
- Wii U 업데이트/DLC 폴더도 본편과 동일하게 원본 폴더에서 직접 단일 WUA로 압축·검증 후 등록. 개별 파일 복사 경로 제거, 타이틀 유형 검사 및 빈 디렉터리/내부 파일/설치 패키지 잔여 파일 처리 유지. 이미 등록된 다중 파일 업데이트/DLC는 파일 카드의 'WUA 변환'으로 처리(명시적 확인, 등록 해시 검사 및 DB 백업, 새 WUA 검증·등록 성공 후 기존 보관 복사본을 복구 가능한 휴지통으로 이동). 원본 소스 및 기존 통합판 유지.
- 작업 스레드 진행률 전달을 약 150ms 간격으로 제한하고 마지막 상태를 전달해 대량 파일에서 UI 이벤트 폭주를 억제. 통합 작업 임시 폴더도 프로그램 드라이브 사용. 실제 22,618개 사용자 파일 및 실환경 응답성은 미검증.

- v0.9.26 배포 완료: b6d2153ddb37d8700370bc0b378079d476316931. Windows CI 102개 통과(103개 중 Linux 전용 1개 제외), 공식 ZArchive v0.1.2 양방향 교차 테스트 1개 통과. ZIP(1,286,991바이트) 및 SHA-256 자산 업로드 확인, 빌드 해시 일치. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46933962236) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.26). 1,024개 추가 파일이 포함된 합성 업데이트 폴더를 개별 복사 없이 단일 WUA 등록, 내부 파일 해시 및 빈 폴더 보존, 기존 다중 파일 DLC 변환 및 휴지통 복구 가능 상태 확인, 변환 실패 시 기존 데이터 보존, 22,618건 진행률 이벤트 제한 테스트 통과. 실제 사용자 22,618개 게임 파일 변환 속도와 실환경 UI 응답성은 미검증.

## v0.9.27
- WUA 생성 후 검증된 임시 파일을 동일 드라이브 라이브러리에 직접 이동하여 중복 해시·복사·재검사 제거. WUA footer 내부 해시 검증 과정에서 실제 파일 SHA-256도 계산, 분해/통합 입력 등록 해시 비교에 재사용. 기존 파일별 재조립 해시·파일 트리 검사와 원본 보존 유지. 다른 볼륨은 기존 안전 복사 경로로 폴백. Zstd 무손실 압축 수준 6→3(속도 우선, 결과 크기 증가 가능). WUA/CIA 수동 작업, 3DS 업데이트/DLC 및 바이너리 패치 임시 공간은 프로그램 드라이브 사용. 동일 파일 후보의 상태 확인을 해시 비교 이후로 이동. 실제 처리 시간 개선 폭 및 상용 게임 구동은 미검증.

- v0.9.27 배포 완료: 4c011d35c4cc2539b34c6ebaa82dbb6c0cc27cd7. Windows CI 103개 통과(104개 중 Linux 전용 1개 제외), 공식 ZArchive v0.1.2 양방향 교차 테스트 1개 통과. ZIP(1,288,066바이트) 및 SHA-256 자산 업로드 확인, 빌드 해시 일치. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46935501523) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.27). 생성 WUA 직접 이동 등록, 원본 해시 검증 공유, 잘못된 등록 해시 거부, 중복 등록 거부, 수동 한글패치 결과 검증, 원본 보존 테스트 통과. 실제 사용 환경 속도 개선 폭, 압축률 및 상용 게임 구동은 미검증.

## v0.9.28
- WUA 재조립: 독립 64KiB Zstd 블록을 1MiB 배치로 병렬 압축(자동 CPU 수 기반 최대 8개 작업자, 작은 데이터는 단일/소수 작업자), 작업자별 압축 컨텍스트 재사용 및 독립 프레임 크기 지정, 순서 유지/제한된 대기 큐/묶음 쓰기. WUA 분해 및 최종 검증 시 연속 압축 블록 최대 32개 묶음 읽기. 기존 내부·등록 SHA-256, 파일별 해시, 경로/타이틀/중복 노드 검증과 원본 보존 유지. 단일/다중 작업자의 바이트 동일성 및 실패 정리 회귀 테스트, 합성 데이터 처리 시간 로그 추가. 실제 장치에서의 개선 폭은 미검증, 압축 블록 직접 통합은 별도 과제.

- v0.9.28 배포 확인: Windows CI 104개 + 독립 교차 1개 통과. ZIP(1,289,573바이트), 빌드/릴리스 SHA-256 일치. [CI](https://github.com/Propeex/Game-Archive/actions/runs/46941447774) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.28). 합성 소규모 재조립 단일 0.038초/병렬 0.036초(실사용 성능 미검증).
## v0.9.29
- 핵심 WUA 통합: 등록 WUA 입력만 사용할 때 선택 타이틀 참조 압축 블록을 직접 복사하고 인덱스 재구성. 분해 파일 생성과 재압축 없이 내부/등록 SHA-256, 각 파일 해시, 빈 파일/폴더, 타이틀/버전 검증 및 독립 결과 검증 유지. 기존 다중 파일 추가 타이틀은 안전한 기존 경로. 교체 타이틀의 경계 블록에는 참조되지 않는 기존 데이터가 남을 수 있음.
- 파일 등록: 첫 등록의 원본 SHA-256 계산을 복사와 결합, 추가 WUA 내부 해시 검증에서 등록 해시 재사용, 변경되지 않은 복사 파일은 원본/결과 SHA-256 직접 비교 및 불일치 롤백. 바이너리 WUA 패치의 검증 결과 직접 등록.
- UI: 화면 갱신 한 번 동안만 파일 목록/상태 캐시(실제 무결성 검사는 우회), stat 중복 호출 제거, 전체 무결성 검사 작업 스레드 전환. 본편 자체 수집 완료이면서 하위/관련 게임 미완료 시 노란색 표시 및 툴팁, 하위 모두 완료되면 기존 색상 복귀. 추천/수집 상태 자체는 변경하지 않음.
- 실제 사용자 환경 성능, 상용 게임 및 Cemu 구동은 미검증. 이번 범위에서 3DS 도구 자체 및 자동 업데이트 설치 엔진은 변경하지 않음.

- v0.9.29 추가 검증: 릴리스 CI 소스/도구 변경 경로 전체 포함, 공식 ZArchive 생성 본편의 압축 블록 직접 통합 후 공식 추출, 등록 입력 손상 거부/기존 결과 보존, 독립 원작 연결 미완료 및 ROM 면제 색상 회귀 검사 추가. v0.9.29 정식 릴리스 게시 및 자산 확인, 최신 main Windows CI 108개 + 독립 교차 1개 통과.

- v0.9.30: Wii U 단일 한글패치 압축파일(ZIP/7z/RAR)을 게임명 한글패치 형식으로 등록하고 기존 등록분도 DB 백업 및 해시 확인 후 안전하게 이름 정리. 내부 파일/폴더 및 사용자 원본 보존. 업데이트/DLC 선택 창은 보관 파일명과 버전 표시, Title ID는 툴팁 유지. 게임명 변경 시 단일 업데이트/DLC WUA 이름도 갱신. 배포 완료. Windows CI 109개 통과(110개 중 Linux 전용 1개 제외), 공식 ZArchive 독립 교차 1개 통과. ZIP(1,292,754바이트) 및 SHA-256 자산 업로드 확인, CI 빌드 SHA-256과 릴리스 API 기록 일치. [CI](https://github.com/Propeex/Game-Archive/actions/runs/47042715089) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.30). 실제 사용자 파일, 네이티브 Windows DnD 및 자동 업데이트 설치는 미검증.

- v0.9.31: Windows 작업 표시줄에 고정한 아이콘으로 Game Archive.exe를 다시 실행하도록 수정. 기존 Python 아이콘은 고정 해제한 뒤 Game Archive.exe를 실행하고 새로 고정하세요. Windows CI 111개 통과, 1개 제외. ZArchive 독립 교차 검사 통과. ZIP 및 SHA-256 업로드와 빌드 해시 일치 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/51652671532) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.31). 실제 Windows 탐색기에서 고정·재실행 및 자동 업데이트 설치는 미검증.

- v0.9.32: 작품 생성·정보 수정에서 기종별로 롬 필요 여부를 설정합니다. 첫 기종은 ‘이 기종 롬 필요 없음’, 추가 기종은 목록에서 면제할 기종에 체크하세요. 기존 설정과 PC 자동 면제는 유지됩니다. Windows CI 113개 통과, 1개 제외. 기종별 저장·재조회, 편집 창 및 수집 상태, ZArchive 독립 교차 검사 통과. ZIP 및 SHA-256 자산 업로드와 해시 일치 확인. [CI](https://github.com/Propeex/Game-Archive/actions/runs/51827099825) / [릴리스](https://github.com/Propeex/Game-Archive/releases/tag/v0.9.32). 실제 Windows 화면 수동 조작 및 자동 업데이트 설치 미검증.
