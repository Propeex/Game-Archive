## Game Archive v0.9.18

- Wii U WUA 수동 한글판 생성: 등록 원본 WUA 선택 → 타이틀별 code/content/meta 분해 → 외부 패처 또는 파일 교체 → WUA 재조립 및 SHA-256/파일 트리 비교 → 한글판 탭에 별도 등록. 본편·업데이트·DLC 타이틀 폴더 유지, 원본 파일 변경 없음. 수정 없는 결과, 손상된 WUA, 위험 경로 및 타이틀 폴더 변경 차단. 실패 시 수동 작업 폴더 유지 및 재시도 가능. WUA 내부 ZArchive v1 호환 구현, 기존 Zstandard 의존성 사용; 별도 Wii U 키나 외부 실행 파일 불필요. Graphic Pack 런타임 패치 자동 통합, WUD/WUX 변환 및 암호화 디스크 분해는 미지원. 실제 상용 WUA 및 Cemu 구동은 미검증.
- Wii U 한글패치 단일 파일과 code/content/meta/aoc 폴더 경로 및 이름 보존.
