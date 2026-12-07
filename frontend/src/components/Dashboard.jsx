import { useEffect, useState } from "react";
import { api } from "../api.js";
import { JUDGMENT, NEWS, dayLabel, pct, riskTone, won } from "../format.js";
import Chevron from "./Chevron.jsx";

// 포트폴리오 비중 막대 색 (큰 비중부터)
const SHADES = ["#3182f6", "#4f95f7", "#6ea8f8", "#8dbbf9", "#abcefa", "#5e6ad2", "#7c86dc", "#9aa2e6", "#64d2ff", "#8fdfff"];

export default function Dashboard({ date, target, onSelect }) {
  const [risk, setRisk] = useState(null);
  const [port, setPort] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setRisk(null);
    setPort(null);
    setError(null);
    api.risk(date, 30).then(setRisk).catch((e) => setError(e.message));
    api.portfolio(date).then(setPort).catch(() => setPort({ items: [], summary: "", warnings: [] }));
  }, [date]);

  if (error) return <div className="error">{error}</div>;
  if (!risk) return <div className="loading">불러오는 중...</div>;

  const reviewed = risk.items.filter((r) => r.judgment).length;
  const badNews = risk.items.filter((r) => r.news_risk === "상").length;
  const maxP = Math.max(...risk.items.map((r) => r.crash_probability), 0.01);
  const top = risk.items[0];

  return (
    <>
      <section className="stats">
        <div className="stat">
          <span>분석 종목</span>
          <b>{risk.n_stocks.toLocaleString()}</b>
        </div>
        <div className="stat">
          <span>평균 급락 확률</span>
          <b>{pct(risk.mean_probability)}</b>
        </div>
        <div className="stat">
          <span>위험 1위</span>
          <b className="tone-high">{top ? pct(top.crash_probability) : "-"}</b>
          <em>{top?.name}</em>
        </div>
        <div className="stat">
          <span>악재 뉴스</span>
          <b>{badNews}</b>
          <em>검토 {reviewed}종목 중</em>
        </div>
      </section>

      <div className="grid">
        <section className="card">
          <div className="card-head">
            <div className="head-row">
              <h2>급락 위험 TOP 30</h2>
              <span className="tap-hint">종목을 누르면 상세 분석</span>
            </div>
            <p className="hint">{dayLabel(target)}부터 5거래일 안에 -10% 이상 떨어질 확률</p>
          </div>
          <ol className="list">
            {risk.items.map((r, i) => (
              <li key={r.code} className="row" onClick={() => onSelect(r.code)}>
                <span className="rank">{i + 1}</span>
                <div className="who">
                  <div className="name">
                    {r.name}
                    <span className="code">{r.code}</span>
                  </div>
                  <div className="tags">
                    {r.judgment && <span className={JUDGMENT[r.judgment].cls}>에이전트 {JUDGMENT[r.judgment].text}</span>}
                    {r.news_risk && <span className={NEWS[r.news_risk]}>뉴스 {r.news_risk}</span>}
                    <span className="price">{won(r.close_price)}원</span>
                  </div>
                </div>
                <div className="prob">
                  <b className={`tone-${riskTone(r.crash_probability)}`}>{pct(r.crash_probability)}</b>
                  <div className="meter">
                    <i className={`bg-${riskTone(r.crash_probability)}`} style={{ width: `${(r.crash_probability / maxP) * 100}%` }} />
                  </div>
                </div>
                <Chevron />
              </li>
            ))}
          </ol>
        </section>

        <section className="card">
          <div className="card-head">
            <h2>추천 포트폴리오</h2>
            <p className="hint">수익률 − 위험 − 급락 확률을 함께 따진 비중</p>
          </div>
          {!port && <div className="loading">불러오는 중...</div>}
          {port && port.items.length === 0 && <div className="muted">이 날짜의 추천 결과가 없음</div>}
          {port && port.items.length > 0 && (
            <>
              <div className="alloc">
                {port.items.map((p, i) => (
                  <i key={p.code} style={{ flex: p.weight, background: SHADES[i % SHADES.length] }} title={`${p.name} ${pct(p.weight)}`} />
                ))}
              </div>
              <ul className="list">
                {port.items.map((p, i) => (
                  <li key={p.code} className="row" onClick={() => onSelect(p.code)}>
                    <span className="dot" style={{ background: SHADES[i % SHADES.length] }} />
                    <div className="who">
                      <div className="name">{p.name}</div>
                      <div className="tags">
                        <span className="price">급락 확률 {pct(p.crash_probability)}</span>
                      </div>
                    </div>
                    <div className="prob">
                      <b>{pct(p.weight)}</b>
                    </div>
                    <Chevron />
                  </li>
                ))}
              </ul>
              {port.summary && (
                <div className="summary">
                  <h3>추천 사유</h3>
                  <p>{port.summary}</p>
                  {port.warnings?.length > 0 && (
                    <ul>
                      {port.warnings.map((w, i) => (
                        <li key={i}>{w}</li>
                      ))}
                    </ul>
                  )}
                </div>
              )}
            </>
          )}
        </section>
      </div>
    </>
  );
}
