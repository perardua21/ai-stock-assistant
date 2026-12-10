# AI Stock Assistant

**Self-evolving 금융 AI Harness 기반 KOSPI 단기 급락 위험 예측 및 포트폴리오 추천 시스템**

> 데이터분석캡스톤디자인 연구 프로젝트 · 투자 의사결정 지원용 프로토타입

![Python](https://img.shields.io/badge/Python-3776AB?logo=python&logoColor=white) ![LightGBM](https://img.shields.io/badge/LightGBM-ML-green) ![Chronos--2](https://img.shields.io/badge/Chronos--2-Forecasting-blue) ![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?logo=postgresql&logoColor=white) ![FastAPI](https://img.shields.io/badge/FastAPI-009688?logo=fastapi&logoColor=white) ![React](https://img.shields.io/badge/React-20232A?logo=react&logoColor=61DAFB)

## 1. 연구 배경 및 목표

개인 투자자는 수많은 종목의 가격, 수급, 시장 상황과 기업 뉴스를 동시에 검토하기 어렵다. 단순 상승·하락 방향 예측만으로는 큰 손실의 위험을 충분히 설명하기 어렵고, LLM의 자유로운 투자 판단은 수치의 일관성과 근거 검증에 한계가 있다.

본 프로젝트는 KOSPI 보통주를 대상으로 단기 급락 위험을 정량화하고, 최신 외부 정보를 검토하는 금융 특화 AI Harness와 제약조건 기반 최적화를 결합하여 투자 의사결정을 지원한다. 판단 결과를 저장하고 미래 실제 결과와 비교하여 판단 절차의 개선안을 생성하는 피드백 구조도 구축하였다.

## 2. 문제 정의

기준일 $t$의 종가를 $P_t$라 할 때 다음 5거래일 중 어느 하루라도 기준일 대비 종가가 10% 이상 하락하면 급락으로 정의한다.

$$y_t=\mathbf{1}\left[\min_{1\leq k\leq5}\left(\frac{P_{t+k}}{P_t}-1\right)\leq-0.10\right]$$

이는 5일째 수익률만을 평가하는 문제가 아니라 예측 기간 중 큰 하락이 발생하는지 판단하는 이진 분류 문제다. 시장 대비 10%p 이상 하락하는 상대 급락 라벨도 비교 실험에 사용하되, 실제 서비스에는 절대 급락 기준을 적용한다. 미래 가격은 라벨 생성과 사후 평가에만 사용한다.

## 3. 제안 방법과 차별점

| 접근법 | 역할 및 한계 | 본 프로젝트의 접근 |
|---|---|---|
| 변동성 규칙 | 단순하고 해석하기 쉽지만 다양한 위험 요인을 결합하기 어려움 | 비교 기준으로 활용 |
| 로지스틱 회귀 | 선형 분류 기준 | 비선형 분류 모델과 비교 |
| 정형 데이터 기반 LightGBM | 가격·수급·시장 정보를 활용한 분류 | Chronos-2 예측 피처 결합 효과 검증 |
| 시계열 예측 | 미래 가격 분포 추정 | 분류 피처 및 포트폴리오 수익 전망에 활용 |
| LLM 기반 분석 | 외부 정보 활용에 유리하나 환각 및 수치 불일치 가능 | 정량 모델, 도구 호출, 출력 검증, 기록 및 사후 평가 결합 |

차별점은 개별 모델의 신규 제안 자체보다 **예측 → 외부 정보 검토 → 투자 비중 계산 → 사후 평가 → 개선안 생성**을 연결하는 통합 시스템에 있다. 기존 시스템 대비 우월성이 모든 단계에서 실증된 것은 아니다.

## 4. 전체 시스템 구조

```mermaid
flowchart TD
    A[가격·거래량·수급·시장지수] --> B[(PostgreSQL)]
    B --> C[정형 피처 생성]
    B --> D[Chronos-2 가격 분포 예측]
    C --> E[LightGBM 급락 분류]
    D --> E
    E --> F[Financial AI Harness]
    N[웹 뉴스·OpenDART 공시] --> F
    M[스킬·과거 판단 메모리] --> F
    E --> S[SHAP 분석]
    S --> F
    F --> G[포트폴리오 최적화]
    D --> G
    G --> H[FastAPI / React]
    F --> H
    F --> I[판단 결과 저장]
    I --> J[5거래일 이후 실제 결과 평가]
    J --> K[스킬 개선안 생성]
    K --> L[검토 후 적용]
    L --> M
```

## 5. 데이터 및 전처리

| 데이터 | 출처 | 활용 |
|---|---|---|
| 수정주가 OHLCV | pykrx | 수익률·변동성·가격 분포·급락 라벨 |
| 거래대금·시가총액 | KRX / pykrx | 유동성 및 정형 피처 |
| 외국인·기관 수급 | KRX / pykrx | 수급 피처 |
| KOSPI 지수 | KRX / pykrx | 시장 수익률 및 변동성 |
| 기업 공시 | OpenDART | 추론 시 외부 위험 검토 |
| 최신 뉴스 | OpenAI 웹 검색 | 추론 시 기사별 위험 분류 |
| 산업 및 테마 | KRX, 기업 정보, LLM 및 웹 검색 | 상담 후보 탐색 |

초기 실험 데이터 기간은 2022-10-17~2026-11-25이며, 정형 모델 실험의 보통주 대상은 829개였다. 거래정지일 및 품질 검토 대상 라벨을 제외한다. 시간 순서 기반 분할을 사용하며, 학습 라벨이 평가 기간을 참조하지 않도록 경계 구간을 제거한다. 뉴스는 과거 시점별 기사 확보 문제로 분류기 학습에 사용하지 않는다.

## 6. 예측 모델

### Chronos-2

사전학습 시계열 모델을 사용하여 미래 5거래일의 가격 분포를 추정한다. 단변량 가격 입력과 수급·거래량·시장지수를 포함한 공변량 입력을 비교한다. 예측 결과에서 급락 관련 지표(`p_crash`), 하방 분위수 기반 지표(`q05_ret_min`), 수익률 분위수(`q10_ret`, `q50_ret`, `q90_ret`), 분포 폭 및 비대칭성 피처를 구성한다. 분위수는 최대 손실 또는 확정 수익률을 의미하지 않는다.

### LightGBM

가격 변화, 변동성, 낙폭, 거래량, 시가총액, 수급, 시장 수익률 및 Chronos-2 예측 피처를 입력으로 받아 급락 분류 점수를 산출한다. 비선형 상호작용을 학습할 수 있으며 SHAP으로 개별 예측의 주요 기여 피처를 확인한다. SHAP은 인과관계를 증명하지 않는다.

저장된 모델: `lgbm-20261204` (`models/crash_lgbm.txt`, `models/crash_lgbm.json`). 모델 메타데이터상 정형 피처 27개와 Chronos-2 피처 7개를 사용한다. Chronos-2 추가 학습에 대한 성능 우위는 본 문서에서 주장하지 않는다.

## 7. Financial AI Harness

LLM을 단독 예측 모델로 사용하지 않고 정량 예측 결과와 외부 정보에 접근하는 분석 계층으로 사용한다.

| 구성 | 역할 |
|---|---|
| Agent | 분석 절차 수행 및 종합 위험 판단 |
| Toolbox | 급락 신호, 가격 요약, 뉴스, 공시, 과거 판단 조회 |
| Skill / Prompt | 금융 판단 절차 및 출력 규칙 |
| Memory | 기존 판단·평가 사례 참조 |
| Guardrail | 출력 형식, 확률 범위 등 검증 |
| Scoring | 미래 실측 결과에 따른 사후 평가 |
| Evolution | 평가 사례 기반 스킬 개선안 생성 |

상담 기능에서는 후보 종목에 대해 필수 도구 결과를 확보한 후 Full Agent 검토를 수행하고, 검토 실패 종목 및 고위험 판단 종목을 제외한다. 최초 분류기 확률과 에이전트 보정 확률을 구분해 표시한다. 최신 뉴스는 기사별 위험 정도를 분류하고, 공시는 수집된 제목·위험 태그를 중심으로 활용한다. 기사 URL 검증이 기사 내용 전체의 사실 검증을 의미하지는 않는다.

상담 검토 결과는 `advisor_review`에 별도로 저장한다. 현재 검토 정책은 `advisor-v3`, 최대 검토 대상은 상담당 15개, 캐시 유효시간은 1시간이다. 모델·프롬프트·스킬·LLM·정책 버전에 따라 캐시를 구분한다.

## 8. Self-evolving Framework

1. 기준일의 모델 예측 및 에이전트 판단을 저장한다.
2. 이후 5거래일의 실제 종가로 급락 발생 여부를 평가한다.
3. 오류 사례 및 과거 판단 기록을 축적한다.
4. 채점된 사례를 이용해 금융 스킬 개선안을 생성한다.
5. 사람이 개선안을 검토한 후 적용한다.

비교 방식은 분류기 단독, 뉴스·공시를 활용한 방식, 스킬·메모리를 포함한 방식이다. 이는 LLM 가중치를 자동 재학습하는 방식이 아니라 판단 절차를 개선하는 human-in-the-loop 구조다. 장기간의 사후 평가와 개선 효과 검증은 후속 연구 과제로 남아 있다.

## 9. 포트폴리오 최적화

$$\max_w \; \mu^\top w-\lambda w^\top\Sigma w-\gamma p^\top w$$

- $w$: 종목별 투자 비중
- $\mu$: Chronos-2 5거래일 수익률 중앙값 (기댓값 자체는 아님)
- $\Sigma$: 최근 60거래일 수익률 기반 5일 공분산 추정치 (대각 축소 적용)
- $p$: 급락 위험 입력값 (에이전트 검토 결과 반영 가능)
- $\lambda,\gamma$: 변동성 및 급락 위험에 대한 감점 계수

SciPy SLSQP를 사용하여 비중을 계산한다. 상담 시 투자 성향별 설정은 아래와 같다.

| 성향 | λ | γ | 급락 확률 상한 | 종목당 최대 비중 | 최소 현금 |
|---|---:|---:|---:|---:|---:|
| 안정형 | 6 | 1.0 | 15% | 20% | 10% |
| 중립 | 3 | 0.5 | 30% | 30% | 5% |
| 공격형 | 1 | 0.3 | 30% | 40% | 0% |

현행 상담 최적화는 후보 수와 비중 상한 및 최소 현금으로 계산한 투자 비중 목표를 등식 제약으로 사용한다. 적격 종목이 부족하거나 정수 단위 매수에 제약이 있으면 현금이 남을 수 있다. 예산 입력 시 기준일 종가로 주수와 금액을 계산한다. 수수료·세금 및 실시간 체결가는 반영하지 않는다.

## 10. 실험 결과

### 동일 평가 표본 기반 모델 비교

Chronos-2 예측이 존재하는 날짜를 중심으로 비교한 평가 데이터는 54,650행이며 실제 급락 비율은 7.94%다. 아래 값은 저장소의 `models/experiments.csv` 기준이다.

| 모델 | ROC-AUC ↑ | PR-AUC ↑ | Precision@20 ↑ | Brier ↓ |
|---|---:|---:|---:|---:|
| 변동성 규칙 | 0.7778 | 0.2359 | 31.62% | — |
| 로지스틱 회귀 | 0.7045 | 0.2246 | **36.54%** | 0.0704 |
| LightGBM (정형) | **0.8110** | 0.2834 | 34.93% | **0.0661** |
| LightGBM (가중치) | 0.7953 | 0.2689 | 35.74% | 0.1529 |
| Chronos-2 | 0.7740 | 0.2297 | 28.16% | 0.0673 |
| LightGBM + Chronos-2 | 0.8047 | **0.2839** | 35.00% | 0.0675 |
| Chronos-2 + 공변량 | 0.7786 | 0.2357 | 29.12% | 0.0671 |
| LightGBM + Chronos-2 + 공변량 | 0.8047 | 0.2814 | 34.04% | 0.0679 |

- PR-AUC 기준으로 LightGBM + Chronos-2를 저장 모델로 선정했다. 무작위 기준선 0.0794 대비 약 3.58배이며 위험 상위 20종목 적중률은 35%, lift는 약 4.41이다.
- 정형 LightGBM 대비 PR-AUC 차이는 0.0005에 불과하고 ROC-AUC 및 Brier는 정형 모델이 더 좋았다. Chronos 결합의 유의한 분류 성능 향상은 입증되지 않았다.
- 공변량 추가 및 불균형 가중치 적용 역시 일관된 개선을 보이지 않았다. 확률 보정과 운영 비용을 추가 검토해야 한다.
- 위 수치는 분류 실험 결과이며, Harness의 성능 향상이나 포트폴리오 투자 수익률을 입증하는 수치는 아니다.

자세한 실험 기록: [docs/experiments.md](docs/experiments.md) · [models/experiments.csv](models/experiments.csv) · [모델 메타데이터](models/crash_lgbm.json)

## 11. 주요 서비스 기능

| 기능 | 설명 |
|---|---|
| 급락 위험 조회 | 기준일과 예측일, 종목별 급락 점수 조회 |
| 종목 상세 분석 | 가격 차트, SHAP 근거, 뉴스·공시 및 위험 판단 |
| 자연어 포트폴리오 상담 | 투자금·성향·테마·종목 수·포함/제외 조건 해석 |
| 테마 탐색 | 기존 테마 태그 또는 웹 검색으로 KOSPI 보통주 후보 탐색 |
| 후속 상담 | 기존 조건을 유지하며 요청한 조건 변경 |
| 상세 검토 리포트 | 최초/보정 확률, 검토 상태, 판단 근거, 뉴스·공시 출처 |
| 투자 금액 계산 | 추천 비중, 매수 주수, 투자액, 잔여 현금 |

시연 예시: `2000만원으로 안정형 포트폴리오 5개 추천해줘` → `삼성전자는 빼줘`. 분석 대상에 따라 외부 API 호출 시간이 발생할 수 있다.

## 12. 자동화 파이프라인

전 거래일 장 마감 데이터를 기준으로 다음 거래일부터의 5거래일 급락 위험을 분석한다. 매일 오전 6시 실행을 목표로 수집, 라벨 갱신, Chronos 추론, 분류, 에이전트 검토, 포트폴리오 및 사후 평가를 연결한다. 결과는 DB 및 `data/reports/`에 기록한다.

Windows 작업 스케줄러와 macOS 실행 스크립트를 지원한다. macOS CPU 환경에서는 배치 크기 및 스레드 수를 제한하는 별도 실행 모듈을 사용한다. 자동 실행은 컴퓨터 및 Docker 작동 상태와 네트워크/API 가용성에 의존한다.

## 13. 기술 스택 및 디렉터리

| 계층 | 기술 |
|---|---|
| 데이터·AI | Python, pandas, NumPy, PyTorch, Chronos-2, LightGBM, SHAP |
| 최적화 | SciPy |
| 외부 데이터·LLM | pykrx, KRX, OpenDART, OpenAI API |
| 저장소 | PostgreSQL, Docker Compose |
| 서비스 | FastAPI, React, Vite |
| 테스트 | pytest |

```text
ai/
  common/          DB 및 공통 데이터 처리
  ingestion/       데이터 수집 및 테마 분류
  labeling/        급락 라벨 생성
  features/        정형 피처
  forecasting/     Chronos-2 예측
  classification/  분류 모델 학습·추론
  explain/         SHAP
  optimization/    포트폴리오 비중 계산
  harness/         에이전트·도구·메모리·평가·스킬 개선
  pipeline/        일일 실행 및 환경 점검
backend/           FastAPI
frontend/          React
db/migrations/   DB 스키마 변경 이력
models/            모델 및 실험 결과
scripts/           운영 스크립트
docs/              연구 및 실험 기록
```

## 14. 설치 및 실행

### 환경 구성

저장소 루트에서 실행한다. Python, Node.js, Docker가 필요하다. 실제 API 키는 `.env`에만 저장하고 Git에 올리지 않는다.

**macOS / Linux**

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r ai/requirements.txt
pip install -r ai/requirements-chronos.txt
pip install -r backend/requirements.txt
cp .env.example .env
```

**Windows (cmd)**

```bat
python -m venv .venv
.venv\Scripts\activate
pip install -r ai\requirements.txt
pip install -r ai\requirements-chronos.txt
pip install -r backend\requirements.txt
copy .env.example .env
```

`.env.example`을 참고하여 KRX 계정, OpenDART 및 OpenAI API 설정을 입력한다. PyTorch 설치는 운영체제와 CPU/GPU 환경에 맞춘다.

### DB 및 데이터 준비

```bash
docker compose up -d
python -m pytest -q
python -m ai.pipeline.check_setup --api
```

기존 DB 사용 시 최신 마이그레이션까지 적용해야 한다. Windows는 `scripts/db_migrate.bat`를 사용한다. macOS에서 기존 DB에 상담 검토 테이블이 없는 경우 앞선 마이그레이션 적용 여부를 확인한 뒤 `0014_advisor_review.sql`을 적용한다.

```bash
docker exec -i ai-stock-db psql -U ai_stock -d ai_stock_assistant -v ON_ERROR_STOP=1 < db/migrations/0014_advisor_review.sql
```

처음 데이터를 구축하는 경우:

```bash
python scripts/fetch_kospi_codes.py
python scripts/load_stock_master.py
python -m ai.ingestion.run_ingest --source pykrx --days 1500 --limit 10
python -m ai.ingestion.run_ingest --source pykrx --days 1500 --resume
python -m ai.labeling.build_crash_label
```

팀 데이터는 DB dump로 전달할 수 있다. 가져오기 전 기존 DB를 백업한다. 데이터 및 API 인증 정보는 Git 저장소와 별도로 관리한다.

### 모델 실험 재현

```bash
python -m ai.forecasting.run_forecast --start 2023-06-01 --end 2026-10-31 --stride 5 --no-covariates
python -m ai.forecasting.run_forecast --start 2023-06-01 --end 2026-10-31 --stride 5
python -m ai.classification.train
python -m ai.classification.train --label mkt
```

학습은 저장 모델 및 실험 파일을 변경할 수 있으므로 기존 파일을 백업하고 실행한다. 저장된 모델과 DB 결과로 시연할 경우 재학습은 필요하지 않다.

### 일일 실행 및 평가

```bash
python -m ai.pipeline.run_daily
python -m ai.pipeline.run_daily --date 2026-12-07 --skip-ingest --no-llm
python -m ai.harness.scoring --report
```

macOS 운영 환경:

```bash
bash scripts/run_daily.sh
```

Windows 자동 실행 등록(cmd):

```bat
schtasks /create /tn "AI Stock Daily" /tr "%CD%\scripts\run_daily.bat" /sc daily /st 06:00
```

macOS는 `launchd`를 이용해 동일 스크립트를 예약 실행하도록 구성할 수 있다. 사용자별 등록 경로와 권한 설정이 필요하다. 로그는 `logs/run_daily_날짜.log`에서 확인한다.

### 스킬 개선 및 테마 갱신

```bash
python -m ai.harness.evolve --skill crash_review
python -m ai.ingestion.themes --show-indexes
python -m ai.ingestion.themes
```

스킬 개선안은 충분한 채점 사례(운영 기준 30건)를 확보한 후 생성하고, 내용을 검토하여 적절한 개선안 ID를 지정해 적용한다: `python -m ai.harness.evolve --apply 1` (1은 예시 ID).

### 웹 서비스 실행

터미널 1 (저장소 루트, 가상환경 활성화):

```bash
uvicorn backend.app.main:app --reload --port 8000
```

터미널 2:

```bash
cd frontend
npm install
npm run dev
```

브라우저에서 [http://localhost:5173](http://localhost:5173) 접속. API 문서는 [http://localhost:8000/docs](http://localhost:8000/docs)에서 확인한다.

## 15. 연구 한계 및 향후 연구

- 급락 발생 비율의 시간적 변화로 예측 확률 보정이 필요할 수 있다.
- Chronos-2 결합의 분류 성능 개선은 제한적이므로 추가 학습, 비용 대비 효용 및 반복 검증이 필요하다.
- 외부 뉴스 검색은 누락될 수 있으며, 공시 제목 기반 위험 분류는 본문 전체 분석이 아니다. LLM 설명에도 오류가 발생할 수 있다.
- 테마의 직접·간접 사업 연관성을 보다 엄밀하게 분류할 필요가 있다.
- Self-evolving의 개선 효과는 충분한 사후 평가 표본을 확보한 뒤 검증해야 한다.
- 포트폴리오의 실현 수익률, 거래비용, 최대 낙폭 등을 반영한 백테스트가 필요하다.

## 16. 참고 자료

- [Chronos-2 공식 저장소](https://github.com/amazon-science/chronos-forecasting)
- [LightGBM 공식 문서](https://lightgbm.readthedocs.io/)
- [SHAP 공식 문서](https://shap.readthedocs.io/)
- [KRX 정보데이터시스템](https://data.krx.co.kr/)
- [pykrx](https://github.com/sharebook-kr/pykrx)
- [OpenDART](https://opendart.fss.or.kr/)
- [OpenAI API 문서](https://platform.openai.com/docs/)

---

본 프로젝트는 학술 연구 및 투자 의사결정 지원을 위한 프로토타입이다. 예측 점수와 추천 결과는 실제 수익 또는 안전성을 보장하지 않으며 자동 주문 기능을 제공하는 서비스가 아니다.
