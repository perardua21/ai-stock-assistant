import { useEffect, useState } from "react";
import { api } from "./api.js";
import Dashboard from "./components/Dashboard.jsx";
import StockDetail from "./components/StockDetail.jsx";
import Advisor from "./components/Advisor.jsx";
import { dayLabel } from "./format.js";

const TABS = [
  ["dashboard", "급락 위험·추천"],
  ["advisor", "포트폴리오 상담"],
];

export default function App() {
  const [tab, setTab] = useState("dashboard");
  const [info, setInfo] = useState(null);
  const [date, setDate] = useState(null);
  const [code, setCode] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    api
      .dates()
      .then((d) => {
        setInfo(d);
        setDate(d.items[0]?.date || null);
      })
      .catch((e) => setError(e.message));
  }, []);

  const items = info?.items || [];
  const cur = items.find((x) => x.date === date);
  // 지금쯤 있어야 할 예측보다 최신 결과가 오래됐으면 알려줌
  const stale = info && items[0] && items[0].date < info.expected_date;

  return (
    <div className="page">
      <header className="top">
        <div className="brand">
          <span className="logo" />
          AI Stock Assistant
        </div>
        <div className="headline">
          <div>
            <p className="eyebrow">KOSPI 급락 위험 예측</p>
            <h1>{cur ? dayLabel(cur.target) : "예측 결과 없음"}</h1>
            <p className="sub">{cur ? `${dayLabel(cur.date)} 장 마감 데이터 기준` : ""}</p>
          </div>
          <div className="side">
            <span className="reset">
              <i />
              매일 오전 6시 업데이트
            </span>
            <select value={date || ""} onChange={(e) => setDate(e.target.value)} disabled={!items.length} aria-label="지난 예측">
              {items.map((x) => (
                <option key={x.date} value={x.date}>
                  {dayLabel(x.target)} 예측
                </option>
              ))}
            </select>
          </div>
        </div>
      </header>

      {stale && (
        <div className="notice">
          데이터가 {dayLabel(items[0].date)}까지라 {dayLabel(info.expected_target)} 예측은 아직 없음. 수집 후 다시 계산해야
          함.
        </div>
      )}

      <nav className="tabs">
        {TABS.map(([key, label]) => (
          <button key={key} className={tab === key ? "on" : ""} onClick={() => setTab(key)}>
            {label}
          </button>
        ))}
      </nav>

      {error && <div className="error">서버 연결 실패: {error} (FastAPI가 켜져 있는지 확인)</div>}

      {tab === "dashboard" && date && <Dashboard date={date} target={cur?.target} onSelect={setCode} />}
      {tab === "advisor" && date && <Advisor date={date} target={cur?.target} onSelect={setCode} />}

      {code && <StockDetail code={code} date={date} onClose={() => setCode(null)} />}
    </div>
  );
}
