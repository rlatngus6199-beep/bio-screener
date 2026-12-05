# 바이오 주식 스크리너

미국 상장 바이오·제약 532곳의 지도, 촉매 달력, 스크리너.

- `data/companies.json`: 회사 목록(티커, 이름, 시가총액, 분야 등)
- `collector/collect_trials.py`: ClinicalTrials.gov에서 회사별 1~3상 시험 종료 예정일을 모아 `data/trials.json`으로 저장
- `.github/workflows/collect.yml`: 매일 한국 시간 오전 6시에 수집을 자동 실행
- `site/`: 페이지를 만드는 파일들

투자 권유가 아니에요. 데이터는 공개 자료를 모은 것이라 틀릴 수 있어요.
