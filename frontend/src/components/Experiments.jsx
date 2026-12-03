import { useEffect, useState } from "react";
import { api } from "../api.js";
import { num, pct } from "../format.js";

const TITLES = {
  experiments: "급락 기준 abs (5거래일 안에 종가 -10%)",
  experiments_mkt: "급락 기준 mkt (같은 기간 KOSPI보다 10%p 더 하락)",
};

export default function Experiments() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.experiments().then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="error">{error}</div>;
  if (!data) return <div className="loading">불러오는 중...</div>;
  const names = Object.keys(data.tables);
  if (!names.length) return <div className="card muted">아직 실험 결과가 없음 (python -m ai.classification.train)</div>;

  return (
    <>
      {data.model && (
        <section className="card">
          <h2>운영 모델</h2>
          <p>
            {data.model.version} · Chronos 피처 {data.model.forecast_model || "안 씀 (정형 피처만)"} · 학습 끝 {data.model.train_end}
          </p>
        </section>
      )}
      {names.map((n) => {
        const rows = data.tables[n];
        const best = Math.max(...rows.map((r) => r.pr_auc ?? 0));
        return (
          <section className="card" key={n}>
            <h2>{TITLES[n] || n}</h2>
            <p className="hint">
              같은 test 기간에서 비교. 급락이 드물어서 PR-AUC를 주로 봄. 무작위 기준선 = 급락 비율 {pct(rows[0]?.base_rate)}
            </p>
            <table className="tbl">
              <thead>
                <tr>
                  <th>모델</th>
                  <th className="r">AUC</th>
                  <th className="r">PR-AUC</th>
                  <th className="r">상위 20개 적중률</th>
                  <th className="r">lift</th>
                  <th className="r">Brier</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.model} className={r.pr_auc === best ? "best" : ""}>
                    <td>{r.model}</td>
                    <td className="r">{num(r.auc)}</td>
                    <td className="r">{num(r.pr_auc)}</td>
                    <td className="r">{pct(r.precision_at_20)}</td>
                    <td className="r">{num(r.lift_at_20, 2)}</td>
                    <td className="r">{num(r.brier)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        );
      })}
    </>
  );
}
