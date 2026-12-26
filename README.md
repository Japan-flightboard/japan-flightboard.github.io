# ✈️ 일본 최저가 출발 전광판 (GitHub Pages)

부산(PUS) → 대구(TAE) → 청주(CJJ) → 인천(ICN) 출발 일본 직항 최저가를 공항 출발 전광판(split-flap) 스타일로 보여 주는 정적 웹앱입니다.
오키나와권(OKA·ISG·MMY·SHI 등)은 제외했고, **수하물 포함 / 기본 최저가 / 여행사 땡처리** 세 가지 기준을 탭으로 전환할 수 있습니다.

- 라이브: https://japan-flightboard.github.io/ (조직 사이트 — 저장소 이름이 `japan-flightboard.github.io` 라서 도메인 루트로 서빙)
- 저장소: https://github.com/Japan-flightboard/japan-flightboard.github.io
- 미니앱(원본): `pickle://mini-app?id=5655bf0b-5085-4c39-a9dd-45500eb4b2ee`

## 왜 GitHub Pages 버전인가?

Pickle 미니앱은 보안 샌드박스 때문에 JS로 바꾼 `<a href>` 클릭과 `target="_blank"` 새 탭 열기가 막혀 있었습니다.
GitHub Pages는 별도 샌드박스가 없어 상세 시트의 **날짜별 예약 링크(네이버 항공권·뜨자고 땡처리·카약)가 한 번에 새 탭으로 열립니다.**

## 구조

```
japan-flight-board-web/
├── index.html                  # 전광판 UI (정적 JSON fetch, 프레임워크 없음)
├── data/
│   ├── board.json              # 공항·노선별 최저가 요약 + TOP3 + 월별 최저가
│   ├── months.json             # 출발월 필터용 {월: {공항: {목적지: 최저가}}}
│   └── weekend.json            # 주말 끼임(토·일) 최저가용 {공항: {목적지: 최저가}}
├── icons/
│   ├── icon-512.png            # 홈 화면 아이콘 (앰버 LED 비행기 · 스플릿플랩 타일)
│   ├── icon-192.png
│   └── apple-touch-icon.png    # 180×180 (삼성 인터넷·iOS 바로가기)
├── favicon.svg                 # 탭용 벡터 파비콘
├── favicon.png                 # 64×64 파비콘
├── manifest.json               # PWA 매니페스트 (short_name: 일본 항공권)
├── scripts/
│   ├── build_data.py           # 데이터 수집·가공 (표준 라이브러리만 사용)
│   └── make_icons.py           # 아이콘 생성기 (Pillow, 4× 슈퍼샘플)
├── .github/workflows/
│   └── update-data.yml         # 매일 08:30 KST 자동 갱신 + 수동 실행
├── .nojekyll                   # Jekyll 처리 생략
└── README.md
```

## 데이터 수집 (`scripts/build_data.py`)

Flask·SQLite 없이 Python 표준 라이브러리만으로 동작합니다. 기존 미니앱 `app.py` 의 수집·오키나와 제외·수하물 포함가 추정 로직을 그대로 옮겼습니다.

- **출처**: airmoa.kr (일본 지역 월별 최저가 JSON), tteujago.co.kr (여행사 땡처리)
- **제외**: OKA / ISG / MMY / SHI / UEO / KTD / MMD / OGN / TRA 및 오키나와·이시가키·미야코지마·나하·요나구니
- **출발 공항 고정 순서**: `PUS → TAE → CJJ → ICN`
- **수하물 포함가(`tp`)**: 여행사 공동구매/FSC/진에어는 +0원, LCC 특가는 왕복 15kg 추정(에어부산 +4만, 일반 LCC +5만, 피치 20kg +7만)을 더한 비교용 예상가
- **예약 링크**: 네이버 항공권은 프론트에서 날짜로 조립, 카약·뜨자고 링크는 `lk` 로 보존

```bash
# 로컬에서 데이터 다시 만들기 (data/*.json 덮어씀)
python3 scripts/build_data.py

# 로컬 미리보기
python3 -m http.server 8080
# → http://localhost:8080/
```

수집 결과가 0건이면 기존 `data/*.json` 을 유지하고 종료 코드 1로 끝납니다(워크플로 실패 표시).

## 자동 갱신

`.github/workflows/update-data.yml`

- **schedule**: `cron: '30 23 * * *'` (UTC) = 매일 **08:30 KST**
- **workflow_dispatch**: Actions 탭에서 수동 실행 가능
- 실행 단계: checkout → Python 3.12 → `python3 scripts/build_data.py` → `data/*.json` 에 변경이 있을 때만 커밋·푸시
- 푸시되면 GitHub Pages(`main` 브랜치 `/` 루트)가 자동으로 다시 배포합니다.

## GitHub Pages 활성화 (저장소 관리자 1회)

```bash
gh repo create Japan-flightboard/japan-flightboard.github.io --public --source . --remote origin --push
gh api -X POST repos/Japan-flightboard/japan-flightboard.github.io/pages -f 'source[branch]=main' -f 'source[path]=/'
```

또는 저장소 **Settings → Pages → Build and deployment → Source: Deploy from a branch → `main` / `/ (root)`**.

## 화면 기능 체크리스트

- [x] 공항 순서 부산 → 대구 → 청주 → 인천 (상단 요약 플랩 클릭 시 바로 점프)
- [x] 오키나와권 제외
- [x] `수하물 포함 / 기본 최저가 / 여행사 땡처리` 탭
- [x] 출발월 필터 (`data/months.json`)
- [x] `주말 끼임` 토글 (`data/weekend.json`, 토·일 포함 최저가)
- [x] `최저가순 / 할인율순 / 출발일순` 정렬
- [x] 행 탭 → 상세 시트 → `<a id="detailBookLink" target="_blank" rel="noopener noreferrer">` 예약 페이지 1탭 오픈
- [x] `📋 링크 복사` (navigator.clipboard + textarea fallback 토스트)
- [x] Google Fonts `Barlow Condensed`, `JetBrains Mono`, Pretendard CDN 로드
