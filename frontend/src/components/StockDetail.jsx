import { useEffect, useState } from "react";
import { api } from "../api.js";
import { FEATURE_LABELS, JUDGMENT, NEWS, VARIANT_LABELS, dayLabel, pct, won } from "../format.js";
import LineChart from "./LineChart.jsx";

export default function StockDetail({ code, date, onClose }) {
  const [d, setD] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    setD(null);
    setError(null);
    api.stock(code, date).then(setD).catch((e) => setError(e.message));
  }, [code, date]);

  useEffect(() => {
    const onKey = (e) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const maxShap = d ? Math.max(...d.shap.map((s) => Math.abs(s.shap_value)), 0.01) : 1;
  const today = d?.decisions.filter((x) => x.run_date === d.date) || [];
  const past = d?.decisions.filter((x) => x.run_date !== d.date && !x.prompt_version.includes(":")) || [];

  return (
    <div className="overlay" onClick={onClose}>
      <aside className="panel" onClick={(e) => e.stopPropagation()}>
        <button className="close" onClick={onClose} aria-label="닫기">
          ×
        </button>
        {error && <div className="error">{error}</div>}
        {!d && !error && <div className="loading">불러오는 중...</div>}
        {d && (
          <>
            <h2>
              {d.name} <span className="muted">{d.code}</span>
            </h2>
            <p className="hint">
              {dayLabel(d.target_date)} 예측 · {dayLabel(d.date)} 장 마감 기준
            </p>

            <h3>최근 종가</h3>
            <LineChart points={d.prices.map((p) => [p.trade_date, p.close])} format={won} />

            <h3>급락 확률 추이</h3>
            <LineChart points={d.probability_history.map((p) => [p.run_date, p.crash_probability])} format={(v) => pct(v)} color="#f04452" />

            <h3>분류기 근거 (SHAP 상위 피처)</h3>
            {d.shap.length === 0 && <div className="muted">이 날짜 SHAP 결과 없음</div>}
            <div className="shap">
              {d.shap.map((s) => (
                <div key={s.feature_name} className="shap-row">
                  <span className="name">{FEATURE_LABELS[s.feature_name] || s.feature_name}</span>
                  <div className="shap-bar">
                    <i
                      className={s.shap_value > 0 ? "up" : "down"}
                      style={{ width: `${(Math.abs(s.shap_value) / maxShap) * 50}%` }}
                    />
                  </div>
                  <span className="val">{s.shap_value > 0 ? "위험↑" : "위험↓"}</span>
                </div>
              ))}
            </div>

            {d.forecast.length > 0 && (
              <>
                <h3>Chronos-2 예측 (5거래일)</h3>
                <table className="tbl small">
                  <thead>
                    <tr>
                      <th>모델</th>
                      <th>급락 확률</th>
                      <th>하위 10%</th>
                      <th>중앙값</th>
                      <th>상위 10%</th>
                    </tr>
                  </thead>
                  <tbody>
                    {d.forecast.map((f) => (
                      <tr key={f.model_name}>
                        <td>{f.model_name}</td>
                        <td>{pct(f.p_crash)}</td>
                        <td>{pct(f.q10_ret)}</td>
                        <td>{pct(f.q50_ret)}</td>
                        <td>{pct(f.q90_ret)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}

            <h3>최근 뉴스 (악재 정도 상·중·하)</h3>
            {d.news.length === 0 && <div className="muted">검색한 뉴스 없음 (에이전트가 검토한 종목만 검색)</div>}
            {d.news.map((n, i) => (
              <div key={i} className="news">
                <div className="row">
                  <span className={NEWS[n.risk_level]}>{n.risk_level}</span>
                  {n.url?.startsWith("http") ? (
                    <a href={n.url} target="_blank" rel="noreferrer">
                      {n.title}
                    </a>
                  ) : (
                    <b>{n.title}</b>
                  )}
                </div>
                <div className="muted tiny">
                  {[n.source, n.published].filter(Boolean).join(" · ")}
                  {!n.cited && " · 출처 확인 안 됨"}
                </div>
                {n.reason && <p>{n.reason}</p>}
              </div>
            ))}

            <h3>에이전트 판단</h3>
            {today.length === 0 && <div className="muted">이 날짜에 에이전트가 검토하지 않은 종목</div>}
            {today.map((x) => (
              <div key={x.prompt_version} className="decision">
                <div className="row">
                  <span className={JUDGMENT[x.judgment].cls}>{JUDGMENT[x.judgment].text}</span>
                  <span className="muted">{VARIANT_LABELS[x.prompt_version] || x.prompt_version}</span>
                  <span>
                    분류기 {pct(x.model_probability)} → 에이전트 {pct(x.agent_probability)}
                  </span>
                </div>
                <ul>
                  {(x.reasons || []).map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
                {x.watch && <p className="muted">지켜볼 점: {x.watch}</p>}
              </div>
            ))}

            {past.length > 0 && (
              <>
                <h3>지난 판단과 결과</h3>
                <table className="tbl small">
                  <thead>
                    <tr>
                      <th>날짜</th>
                      <th>판단</th>
                      <th>확률</th>
                      <th>실제 5일 최저</th>
                      <th>결과</th>
                    </tr>
                  </thead>
                  <tbody>
                    {past.map((x) => (
                      <tr key={x.run_date + x.prompt_version}>
                        <td>{x.run_date}</td>
                        <td>{JUDGMENT[x.judgment].text}</td>
                        <td>{pct(x.agent_probability)}</td>
                        <td>{x.min_return == null ? "채점 전" : pct(x.min_return)}</td>
                        <td>{x.correct == null ? "-" : x.correct ? "맞음" : "틀림"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </>
            )}
            <p className="muted tiny">위험 판단 참고용이고 투자 권유가 아님.</p>
          </>
        )}
      </aside>
    </div>
  );
}
