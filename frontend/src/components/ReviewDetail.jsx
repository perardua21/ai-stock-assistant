import { pct } from "../format.js";

function precisePct(value) {
  if (value == null || !Number.isFinite(Number(value))) {
    return "-";
  }
  return `${(Number(value) * 100).toFixed(3)}%`;
}

const JUDGMENT = {
  high: "높음",
  medium: "주의",
  low: "낮음",
};

const DISCLOSURE_RISK = {
  high: "상",
  medium: "중",
  neutral: "중립",
  positive: "긍정",
};

function safeUrl(url) {
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:"
      ? parsed.href
      : null;
  } catch {
    return null;
  }
}

function SourceLink({ url, children }) {
  const href = safeUrl(url);

  return href ? (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className="review-link"
    >
      {children}
    </a>
  ) : (
    <span>{children}</span>
  );
}

export default function ReviewDetail({ item }) {
  const review = item.review;

  if (!review || item.review_status !== "reviewed") {
    return (
      <div className="review-detail">
        <p className="muted">
          Full Agent 검토 결과가 없습니다.
        </p>
      </div>
    );
  }

  const model = Number(item.model_probability);
  const agent = Number(item.agent_probability);
  const delta = (agent - model) * 100;

  const news = review.news || [];
  const disclosures = review.disclosures || [];

  return (
    <details className="review-detail">
      <summary>
        <strong>{item.name}</strong>
        <span className="review-complete">
          Full Agent 검토 완료
        </span>
        <span className="muted">
          상세 분석 보기
        </span>
      </summary>

      <div className="review-body">
        <div className="review-metrics">
          <div>
            <span>최초 모델 급락 확률</span>
            <b>{precisePct(model)}</b>
          </div>
          <div>
            <span>에이전트 보정 확률</span>
            <b>{precisePct(agent)}</b>
          </div>
          <div>
            <span>위험 확률 변화</span>
            <b className={
              delta > 0
                ? "review-up"
                : delta < 0
                ? "review-down"
                : ""
            }>
              {delta > 0 ? "+" : ""}
              {delta.toFixed(3)}%p
            </b>
          </div>
          <div>
            <span>최종 추천 비중</span>
            <b>{pct(item.weight)}</b>
          </div>
        </div>

        <section className="review-section">
          <h4>금융 하네스 종합 판단</h4>

          <p>
            급락 위험 등급:
            {" "}
            <strong>
              {JUDGMENT[review.judgment] || "-"}
            </strong>
          </p>

          <ul>
            {(review.reasons || []).map((reason, i) => (
              <li key={i}>{reason}</li>
            ))}
          </ul>

          {review.evidence?.watch && (
            <p className="muted">
              추가 관찰 사항:
              {" "}
              {review.evidence.watch}
            </p>
          )}
        </section>

        <section className="review-section">
          <h4>정형 데이터 분석</h4>

          <p>
            Chronos-2 예상 5거래일 수익률:
            {" "}
            <strong>{pct(item.expected_return)}</strong>
          </p>

          <p className="muted">
            LightGBM의 최초 급락 확률을 기준으로
            뉴스, 공시 및 과거 판단을 종합하여
            위험 확률을 검토했습니다.
          </p>
        </section>

        <section className="review-section">
          <h4>
            뉴스 분석
            {review.news_risk && (
              <span className={
                `review-risk risk-${review.news_risk}`
              }>
                위험 {review.news_risk}
              </span>
            )}
          </h4>

          {news.length === 0 && (
            <p className="muted">
              검색 범위 내 확인된 뉴스가 없습니다.
              위험이 없다는 의미는 아닙니다.
            </p>
          )}

          {news.map((n, i) => (
            <article className="review-source" key={i}>
              <div className="review-source-head">
                <strong>
                  <SourceLink url={n.url}>
                    {n.title}
                  </SourceLink>
                </strong>

                <span className={
                  `review-risk risk-${n.risk}`
                }>
                  {n.risk || "-"}
                </span>
              </div>

              <p className="muted tiny">
                {n.source || "언론사 정보 없음"}
                {" · "}
                {n.published || "발행일 미확인"}
                {n.cited && " · 검색 출처 확인"}
              </p>

              {n.summary && <p>{n.summary}</p>}

              {n.reason && (
                <p className="muted">
                  위험 판단 근거: {n.reason}
                </p>
              )}
            </article>
          ))}
        </section>

        <section className="review-section">
          <h4>OpenDART 공시 분석</h4>

          {disclosures.length === 0 && (
            <p className="muted">
              최근 30일 조회 범위 내 확인된 공시가 없습니다.
            </p>
          )}

          {disclosures.map((d, i) => (
            <article className="review-source" key={i}>
              <strong>
                <SourceLink url={d.url}>
                  {d.title}
                </SourceLink>
              </strong>

              <p className="muted tiny">
                {d.date || "-"}
                {" · 위험 태그: "}
                {DISCLOSURE_RISK[d.risk_tag] || "-"}
              </p>
            </article>
          ))}
        </section>

        {!!review.evidence?.guard_notes?.length && (
          <section className="review-section">
            <h4>에이전트 출력 검증</h4>
            <ul>
              {review.evidence.guard_notes.map((n, i) => (
                <li key={i}>{n}</li>
              ))}
            </ul>
          </section>
        )}

        <section className="review-section">
          <h4>최종 포트폴리오 반영</h4>

          <p>
            에이전트 검토 후의 급락 확률
            {" "}
            <strong>{precisePct(agent)}</strong>
            을 최적화에 적용하여
            최종 비중 {pct(item.weight)}를 산출했습니다.
          </p>
        </section>

        <div className="review-meta muted tiny">
          분석 방식: Full Agent
          {" · "}
          {review.cached
            ? "기존 분석 재사용"
            : "신규 분석"}
          <br />
          프롬프트: {review.prompt_version || "-"}
          {" · "}
          스킬: {review.skill_version || "-"}
          <br />
          검토 시각: {review.reviewed_at || "-"}
        </div>
      </div>
    </details>
  );
}
