import { useEffect, useState } from "react";
import { api } from "../api.js";
import { VARIANT_LABELS, num, pct } from "../format.js";

export default function AgentScores() {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api.agentScores().then(setData).catch((e) => setError(e.message));
  }, []);

  if (error) return <div className="error">{error}</div>;
  if (!data) return <div className="loading">불러오는 중...</div>;

  return (
    <section className="card">
      <h2>에이전트 채점 (5거래일 뒤 실제 결과)</h2>
      <p className="hint">
        방식별 비교: 분류기 결과만 / + 뉴스·공시 검색 / + 스킬·메모리. Brier는 작을수록 좋고, 에이전트 Brier가 분류기
        Brier보다 작으면 에이전트가 확률을 더 잘 고친 것.
      </p>
      {data.n === 0 && <div className="muted">아직 채점된 판단이 없음 (판단 후 5거래일이 지나야 함)</div>}
      {data.n > 0 && (
        <table className="tbl">
          <thead>
            <tr>
              <th>방식</th>
              <th className="r">판단 수</th>
              <th className="r">실제 급락</th>
              <th className="r">정확도</th>
              <th className="r">급락 잡아낸 비율</th>
              <th className="r">위험 판단 적중</th>
              <th className="r">에이전트 Brier</th>
              <th className="r">분류기 Brier</th>
            </tr>
          </thead>
          <tbody>
            {data.by_variant.map((r) => (
              <tr key={r.prompt_version}>
                <td>{VARIANT_LABELS[r.prompt_version] || r.prompt_version}</td>
                <td className="r">{r.n}</td>
                <td className="r">{pct(r.crash_rate)}</td>
                <td className="r">{pct(r.accuracy)}</td>
                <td className="r">{pct(r.recall_high)}</td>
                <td className="r">{pct(r.precision_high)}</td>
                <td className="r">{num(r.agent_brier)}</td>
                <td className="r">{num(r.model_brier)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
