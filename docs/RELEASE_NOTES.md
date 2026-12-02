## Game Archive v0.9.24

- 복호화된 Wii U 본편 폴더를 원본/한글판 보관함에 등록하면 자동 WUA 변환. 단일 code/content/meta 폴더 또는 본편+업데이트+DLC 타이틀별 하위 폴더 묶음 지원. code/app.xml(16진수 버전), code/cos.xml, meta/meta.xml, 본편 RPX ELF 헤더, Title ID/지역, 안전 경로·파일 구조 검사. 원본 폴더 보존, 빈 폴더와 파일명 유지, 프로그램 드라이브 임시 WUA에 직접 압축하고 파일별 SHA-256 검증 후 등록, 실패 시 정리. 불명확한 추가 파일은 누락 없이 오류로 표시. 암호화 APP/H3 및 WUD/WUX 직접 변환 미지원.
- Wii U 업데이트/DLC 메타데이터: 실제 업데이트 meta.xml에 본편 ID가 들어갈 수 있어 app.xml의 실제 ID와 16진수 버전을 우선 사용. 기존 meta-only 자료 호환 유지, 본편과 관계없는 타이틀 차단. 기존 통합판 명명·수동 한글패치 흐름 유지.
