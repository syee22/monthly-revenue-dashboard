# 매출 보고서 (Monthly Sales Report)

월간 매출 실적(ACT)을 FC1·FC3 계획과 비교하는 Streamlit 앱입니다.

## 실행 방법

```bash
pip install -r requirements.txt
streamlit run app_sales.py
```

브라우저가 열리면 왼쪽 사이드바에서 월간 엑셀 파일을 업로드합니다.
실제 데이터 없이 먼저 확인하려면 가상 데이터를 만들어 업로드하세요.

```bash
python make_sample_data.py   # sample_data.xlsx 생성
```

## FC 비교 규칙

| 선택 월 | 비교 대상 | 달성률 열 |
|---|---|---|
| 1~7월 | FC1 | ACHI % (FC1) |
| 8~12월 | FC1, FC3 | ACHI % (FC1), ACHI % (FC3) |

- FC3의 1~7월 값은 ACT와 같습니다. 그래서 8월 이후 YTD의 FC3 대비 차이는 8월부터 쌓인 차이입니다.
- 기준 월은 `app_sales.py`의 `FC3_START_MONTH = 8`에서 바꿉니다.
- FC 이름의 연도(예: `26 FC1`)는 선택한 연도에서 자동으로 만듭니다.

## 입력 데이터 형식

- 첫 번째 시트, **5번째 행이 헤더**, 앞에서부터 26개 열을 아래 순서로 읽습니다.
  `Year, Month, Desc., Date, STP, Customer, LK No., Q'ty, Rev. ($), Rev. (€), Rev. ₩, BIZ Type, Group 1, Group 2, Project, PF, Item, Source, KOx, Memo, CPS, EUR:USD, EUR:KRW, Business Type, Curr., Con.`
- `Desc.` 값은 `ACT`, `YY FC1`, `YY FC3` 형식입니다 (예: `26 FC1`).
- 금액은 `Rev. (€)`를 사용하고, 화면에는 K€로 표시합니다.
- 두 번째 시트가 있으면 1열 프로젝트명과 4열 SOP 날짜를 SOP 정보로 사용합니다.

## 주요 기능

- **요약:** 당월과 YTD의 ACT, FC 대비 달성률과 차이, 자동 코멘트
- **공통 필터:** CPS, 사업유형, DIRECT/COMM, 고객, 법인(KOx)
- **드릴다운:** FC 대비 ACT 차트에서 CPS 막대를 누르면 프로젝트별 상세 표시
- **차이 분해 워터폴:** FC에서 ACT까지 차이를 CPS나 프로젝트별로 분해
- **누적 진도 차트:** ACT 누적과 FC1·FC3 누적 비교
- **표 옵션:** 정렬·검색 표, Others 합산 기준, 달성률 보합 기준 조정
- **내보내기:** 엑셀(요약 시트와 숫자 서식), 인쇄용 HTML(브라우저에서 PDF로 저장)

## 주의

- 실적 데이터 파일(`*.xlsx`, `*.xls`, `*.csv`)과 내려받은 보고서는 `.gitignore`로 제외되어 있습니다.
