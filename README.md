# AI Stock Assistant

KOSPI 전 종목의 단기 급락 위험(5거래일 안에 종가 -10%)을 예측하고, 급락 위험을 반영해서 포트폴리오를 추천하는 프로젝트.

구조: Chronos-2 + 급락 분류기(LightGBM) + Self-evolving 하네스

1. Chronos-2가 일봉과 수급·거래량·지수(공변량)로 5거래일 가격 분포를 예측
2. 예측 분포에서 뽑은 가격 피처 + 정형 피처로 LightGBM이 종목별 급락 확률 계산
3. 하네스의 LLM 에이전트가 급락 확률을 받고 뉴스·공시를 직접 찾아본 뒤 판단, 포트폴리오 최적화 툴 호출
4. 5거래일 뒤 자동 채점, 틀린 사례로 스킬(판단 절차) 개선안 생성

화면은 전날 장 마감 데이터로 다음 거래일을 예측하는 구조다. 매일 오전 6시에 돌리면 12월 7일 종가 기준으로
"12월 8일 예측"(12월 8일부터 5거래일 안의 급락 확률)이 나온다.

뉴스는 학습에 안 쓴다. 과거 기사를 구하기 어려워서 에이전트가 그날 OpenAI 웹 검색으로 종목 뉴스를 찾고
기사마다 악재 정도를 상/중/하로 매긴다 (`ai/ingestion/web_news.py`, 결과는 `news_signal` 테이블).

## 폴더

```
db/migrations/        0001 원본 ~ 0009 테마 태그 (db_migrate.bat로 적용)
ai/common/            DB 연결, DB→pandas 로더, 거래일 계산, 테스트용 가짜 데이터
ai/ingestion/         pykrx(가격·수급·지수), OpenDART, OpenAI 웹 뉴스 검색, 한투 API
ai/labeling/          급락 라벨
ai/features/          정형 피처
ai/forecasting/       Chronos-2 입력, 실행, 가격 피처, 추가 학습
ai/classification/    학습 데이터, LightGBM 학습/비교, 평가, 운영 추론
ai/explain/           SHAP
ai/optimization/      포트폴리오 최적화
ai/harness/           에이전트, 툴, 프롬프트, 스킬, 메모리, 채점, 스킬 개선
ai/pipeline/          매일 실행, 환경 점검
scripts/              종목 목록, DB export/import/migrate, 매일 실행(run_daily.bat)
backend/              FastAPI (결과 조회 API)
frontend/             React 화면 (Vite)
```

## 설치 (Windows, repo 루트)

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r ai\requirements.txt
copy .env.example .env
```

`.env`에 KRX 계정, OpenDART·OpenAI 키를 넣는다. 네이버 키는 이제 안 써도 된다. KRX 계정은 data.krx.co.kr에서 무료로 만들 수 있다.

Chronos-2 돌릴 컴퓨터는 아래도 설치. GPU가 있으면 CUDA 버전 torch를 먼저 깔고 설치한다.

```bat
pip install -r ai\requirements-chronos.txt
```

## DB

```bat
docker compose up -d
scripts\db_migrate.bat
python scripts\fetch_kospi_codes.py
python scripts\load_stock_master.py
```

`docker compose up`을 처음 하면 migration이 자동으로 들어간다. 이미 DB가 있으면 새 migration이 생길 때마다 `db_migrate.bat`를 한 번 돌린다.
DBeaver 접속 정보: `localhost:5432`, DB `ai_stock_assistant`, user `ai_stock`, pw `ai_stock_pw`

## 실행 순서

명령은 전부 repo 루트에서 `python -m`으로 실행한다.

0) 환경 점검

```bat
python -m pytest -q
python -m ai.pipeline.check_setup --api
```

1) 수집. 약 4년치(1500일). Chronos 입력에 과거 1년 정도가 필요해서 예측은 2023년 6월부터 한다.
처음엔 10종목으로 확인하고 전체를 돌린다. 전체는 1~2시간 정도 걸린다.

```bat
python -m ai.ingestion.run_ingest --source pykrx --days 1500 --limit 10
python -m ai.ingestion.run_ingest --source pykrx --days 1500
python -m ai.labeling.build_crash_label
```

중간에 끊기면 `--resume`을 붙여서 다시 돌리면 받은 종목은 건너뛴다.

2) Chronos-2 예측. 5거래일 간격, 공변량 있는 버전과 없는 버전 둘 다. CPU면 오래 걸려서 `--limit 50` 정도로 먼저 해 보는 게 좋다.
이미 저장된 날짜는 건너뛰니까 끊겨도 다시 돌리면 된다.

```bat
python -m ai.forecasting.run_forecast --start 2023-06-01 --end 2026-10-31 --stride 5 --no-covariates
python -m ai.forecasting.run_forecast --start 2023-06-01 --end 2026-10-31 --stride 5
```

3) 분류기 학습, 비교 실험

```bat
python -m ai.classification.train
```

결과표는 `models/experiments.csv`에 저장되고, LightGBM 중 PR-AUC가 제일 좋은 모델이 `models/crash_lgbm.txt`로 저장된다.
Chronos 피처가 도움이 안 되면 정형 피처만 쓴 모델이 저장된다. 지금까지 결과는 `docs/experiments.md`.

학습 대상은 보통주만 쓰고(우선주 제외), 거래정지일과 `label_quality_flags`에 있는 라벨은 뺀다.
플래그를 확인해 보고 정상이면 `review_status`를 `keep`으로 바꾸면 다시 들어간다.
운영에 쓸 때는 `--refit-all`로 test 기간까지 넣어서 다시 학습한다.

4) 매일 실행

```bat
python -m ai.pipeline.run_daily
python -m ai.pipeline.run_daily --date 2026-12-07
python -m ai.pipeline.run_daily --date 2026-12-07 --skip-ingest --no-llm
```

`--date`는 기준일(이날 종가를 씀)이고 예측일은 그다음 거래일이다. 비우면 18시 전엔 어제, 18시 이후엔 오늘이 기준일.
`--date 2026-12-07`이면 12월 7일 종가 기준 12월 8일 예측. 수집 단계에서 기준일까지 데이터를 받아 오니까 KRX 계정이 필요하다.
LLM을 켜면 에이전트가 검토하는 종목(위험 상위 + 추천 상위)마다 OpenAI 웹 검색이 한 번씩 나간다 (하루 20번 안팎).

결과는 DB(`classification_result`, `agent_decision`, `news_signal`, `portfolio_result`)와 `data/reports/날짜.json`에 남는다.

매일 오전 6시 자동 실행 (Windows 작업 스케줄러, repo 루트 cmd에서 한 번만)

```bat
schtasks /create /tn "AI Stock Daily" /tr "%CD%\scripts\run_daily.bat" /sc daily /st 06:00
```

로그는 `logs\run_daily_날짜.log`. 컴퓨터가 켜져 있어야 돈다. 지우려면 `schtasks /delete /tn "AI Stock Daily"`.
휴장일은 `ai/common/trading_days.py`에 적어 둔 것만 빼니까 KRX 공지 나오면 추가해야 한다.

5) 스킬 개선. 채점된 판단이 30건 넘게 쌓이면

```bat
python -m ai.harness.evolve --skill crash_review
python -m ai.harness.evolve --apply 1
```

첫 줄이 `ai\harness\skills\proposed\`에 개선안을 만들고, 읽어 보고 괜찮으면 두 번째 줄로 적용한다.

6) 급락 기준 비교 (절대 -10% vs 시장 대비 -10%p)

```bat
python -m ai.labeling.build_crash_label
python -m ai.classification.train --label mkt
```

`build_crash_label`이 두 기준(abs, mkt) 라벨을 다 만든다. `--label mkt` 결과는 `models/experiments_mkt.csv`에 저장되고
운영 모델은 바뀌지 않는다.

7) 에이전트 비교 (분류기 결과만 / + 뉴스·공시 / + 스킬·메모리)

```bat
python -m ai.pipeline.run_daily --date 2026-11-20 --agent-variant all
python -m ai.harness.scoring --report
```

`all`이면 같은 종목을 세 방식으로 다 검토해서 저장하고(LLM 호출이 3배), 5거래일 뒤 채점되면 `--report`로 방식별 비교표가 나온다.
포트폴리오에는 full 방식 판단만 반영된다.

8) 포트폴리오 상담용 테마 태그. 한 달에 한 번 정도

```bat
python -m ai.ingestion.themes --show-indexes
python -m ai.ingestion.themes
```

첫 줄은 KRX 지수 이름이 어느 테마로 가는지 보여 주기만 한다. 두 번째 줄이 KRX 테마·업종 지수 구성종목으로 태그를 달고,
지수에 없는 종목은 OpenAI가 이름을 보고 정해진 테마(`ai/ingestion/themes.py`의 THEMES) 안에서 고른다.
결과는 `stock_theme` 테이블. 틀린 건 DBeaver에서 고치고 `source`를 `manual`로 바꿔 두면 다음에 돌려도 안 바뀐다.

## 화면 (FastAPI + React)

API 서버 (repo 루트, .venv 켠 상태)

```bat
pip install -r backend\requirements.txt
uvicorn backend.app.main:app --reload --port 8000
```

화면 (다른 cmd 창, Node.js 필요)

```bat
cd frontend
npm install
npm run dev
```

브라우저에서 http://localhost:5173 을 열면 된다. 화면은 두 개: 급락 위험·추천(종목을 누르면 차트, 근거, 뉴스가 나오는 상세 화면), 포트폴리오 상담.
모델 비교표는 `models/experiments*.csv`, 에이전트 채점은 `python -m ai.harness.scoring --report`로 본다 (API `/api/experiments`, `/api/agent/scores`는 남겨 둠).
맨 위에 "12월 8일(화) 예측 · 12월 7일(월) 장 마감 데이터 기준"처럼 나오고, 최신 데이터가 밀려 있으면 노란 안내가 뜬다.

포트폴리오 상담 탭은 "1000만원 내에서 에어컨 관련 안전 높게 짜줘"처럼 입력하면 그 자리에서 짜 준다 (`ai/harness/advisor.py`).
OpenAI가 문장을 조건(테마, 넣을·뺄 종목, 성향, 종목 수)으로 바꾸고, 그날 계산해 둔 급락 확률로 최적화한 뒤 설명을 붙인다.
이어서 "삼성전자 빼줘", "3개로 줄여줘"라고 하면 이전 조건에서 그 부분만 바뀐다. 모델은 다시 안 돌려서 몇 초면 끝난다.
성향은 안정형(λ 6, γ 1.0, 급락 확률 15% 넘으면 제외) / 중립(3, 0.5, 30%) / 공격형(1, 0.3, 30%).
정해 둔 테마에 없는 말(에어컨, 원전 등)은 OpenAI 웹 검색으로 관련 종목을 찾고, 그중 우리 DB에 있는 KOSPI 보통주만 후보로 쓴다.
화면에는 "웹 검색으로 찾은 종목"으로 표시된다. 같은 날 같은 말은 한 번만 검색한다.
예산을 말하면 기준일 종가로 몇 주인지 계산한다. 1주 단위로 내림하고 남은 돈으로 목표 비중에 모자란 종목을 1주씩 채우며,
예산은 넘지 않는다. 1주 가격이 배정 금액보다 비싼 종목은 빼고 다시 계산한다. 수수료·세금은 계산에 안 넣는다.
OpenAI 키가 없으면 키워드로만 알아듣고(예산, "OO 관련", 성향, 종목 수), 웹 검색은 못 하고, 설명은 정해진 문장으로 나온다.
`npm run build` 하면 `frontend/dist`가 생기고, 그 뒤로는 uvicorn 하나만 켜도 http://localhost:8000 에서 화면이 같이 뜬다.

서버에 배포하면 작업 스케줄러 대신 cron으로 `python -m ai.pipeline.run_daily`를 06시에 걸면 된다.

## 데이터 주고받기

DB는 각자 Docker 안에 있다. 코드는 깃으로 맞추고 데이터는 파일로 넘긴다.

- 보내는 사람: `scripts\db_export.bat` 실행하면 레포 폴더에 `db.dump`가 생김
- 받는 사람: `db.dump`를 레포 폴더에 넣고 `scripts\db_import.bat`
- 학습한 모델은 `models\crash_lgbm.txt`, `models\crash_lgbm.json` 두 파일을 같이 넘긴다

주고받기 전에 둘 다 `git pull` 먼저. import하면 내 DB는 통째로 덮어써진다.

## 데이터 출처

| 데이터 | 출처 | 어디에 쓰나 |
| --- | --- | --- |
| 수정주가 일봉 | pykrx (네이버) | Chronos 입력, 정형 피처, 라벨 |
| 시가총액, 거래대금, 외국인/기관 순매수, KOSPI 지수 | pykrx (KRX, 로그인 필요) | 공변량, 정형 피처 |
| 공시 | OpenDART | 에이전트 공시 검색 |
| 뉴스 | OpenAI 웹 검색 (Responses API) | 에이전트 뉴스 검색, 기사별 상/중/하 (학습에는 안 씀) |
