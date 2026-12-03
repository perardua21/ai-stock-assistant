import { useEffect, useState } from "react";
import { api } from "./api.js";
import Dashboard from "./components/Dashboard.jsx";
import StockDetail from "./components/StockDetail.jsx";
import Experiments from "./components/Experiments.jsx";
import AgentScores from "./components/AgentScores.jsx";

const TABS = [
  ["dashboard", "오늘의 위험·추천"],
  ["experiments", "모델 비교"],
  ["agent", "에이전트 채점"],
];

export default function App() {
  const [tab, setTab] = useState("dashboard");
  const [dates, setDates] = useState([]);
  const [date, setDate] = useState(null);
  const [code, setCode] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api
      .dates()
      .then((ds) => {
        setDates(ds);
        setDate(ds[0] || null);
      })
      .catch((e) => setError(e.message));
  }, []);

  return (
    <div className="page">
      <header className="top">
        <div>
          <h1>AI Stock Assistant</h1>
          <p className="sub">KOSPI 5거래일 급락 위험 · Chronos-2 + 급락 분류기 + 하네스 에이전트</p>
        </div>
        <label className="date">
          기준일
          <select value={date || ""} onChange={(e) => setDate(e.target.value)} disabled={!dates.length}>
            {dates.map((d) => (
              <option key={d} value={d}>
                {d}
              </option>
            ))}
          </select>
        </label>
      </header>

      <nav className="tabs">
        {TABS.map(([key, label]) => (
          <button key={key} className={tab === key ? "on" : ""} onClick={() => setTab(key)}>
            {label}
          </button>
        ))}
      </nav>

      {error && <div className="error">서버 연결 실패: {error} (FastAPI가 켜져 있는지 확인)</div>}

      {tab === "dashboard" && date && <Dashboard date={date} onSelect={setCode} />}
      {tab === "experiments" && <Experiments />}
      {tab === "agent" && <AgentScores />}

      {code && <StockDetail code={code} date={date} onClose={() => setCode(null)} />}
    </div>
  );
}
