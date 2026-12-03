import { useEffect, useState } from "react";
import { api } from "../api.js";
import { JUDGMENT, pct, won } from "../format.js";

export default function Dashboard({ date, onSelect }) {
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
  const maxP = Math.max(...risk.items.map((r) => r.crash_probability), 0.01);

  return (
    <>
      <section className="cards">
        <div className="card stat">
          <span>분석 종목</span>
          <b>{risk.n_stocks.toLocaleString()}개</b>
        </div>
        <div className="card stat">
          <span>평균 급락 확률</span>
          <b>{pct(risk.mean_probability)}</b>
        </div>
        <div className="card stat">
          <span>위험 1위</span>
          <b>{risk.items[0] ? `${risk.items[0].name} ${pct(risk.items[0].crash_probability)}` : "-"}</b>
        </div>
        <div className="card stat">
          <span>에이전트 검토</span>
          <b>{reviewed}개 종목</b>
        </div>
      </section>

      <div className="grid">
        <section className="card">
          <h2>급락 위험 상위 30</h2>
          <p className="hint">5거래일 안에 종가가 -10% 이하로 떨어질 확률. 종목을 누르면 근거가 나옵니다.</p>
          <table className="tbl">
            <thead>
              <tr>
                <th>#</th>
                <th>종목</th>
                <th>급락 확률</th>
                <th>에이전트</th>
                <th className="r">종가</th>
              </tr>
            </thead>
            <tbody>
              {risk.items.map((r, i) => (
                <tr key={r.code} className="click" onClick={() => onSelect(r.code)}>
                  <td>{i + 1}</td>
                  <td>
                    {r.name} <span className="muted">{r.code}</span>
                  </td>
                  <td>
                    <div className="bar">
                      <i style={{ width: `${(r.crash_probability / maxP) * 100}%` }} />
                      <span>{pct(r.crash_probability)}</span>
                    </div>
                  </td>
                  <td>
                    {r.judgment ? (
                      <span className={JUDGMENT[r.judgment].cls}>{JUDGMENT[r.judgment].text}</span>
                    ) : (
                      <span className="muted">-</span>
                    )}
                  </td>
                  <td className="r">{won(r.close_price)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>

        <section className="card">
          <h2>추천 포트폴리오</h2>
          <p className="hint">수익률 − λ·위험 − γ·급락위험을 최대화. 급락 확률이 높은 종목은 제외.</p>
          {!port && <div className="loading">불러오는 중...</div>}
          {port && port.items.length === 0 && <div className="muted">이 날짜의 추천 결과가 없음</div>}
          {port && port.items.length > 0 && (
            <>
              <table className="tbl">
                <thead>
                  <tr>
                    <th>종목</th>
                    <th>비중</th>
                    <th className="r">급락 확률</th>
                  </tr>
                </thead>
                <tbody>
                  {port.items.map((p) => (
                    <tr key={p.code} className="click" onClick={() => onSelect(p.code)}>
                      <td>{p.name}</td>
                      <td>
                        <div className="bar green">
                          <i style={{ width: `${p.weight * 100 * 4}%` }} />
                          <span>{pct(p.weight)}</span>
                        </div>
                      </td>
                      <td className="r">{pct(p.crash_probability)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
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
