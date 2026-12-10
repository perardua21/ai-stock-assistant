import { useEffect, useRef, useState } from "react";
import { api } from "../api.js";
import { dayLabel, manwon, pct } from "../format.js";
import Chevron from "./Chevron.jsx";
import ReviewDetail from "./ReviewDetail.jsx";

const EXAMPLES = [
  "1000만원 내에서 에어컨 관련 안전 높게 짜줘",
  "안정성 높은 반도체, 배터리주 위주로 원해",
  "금융주로 5종목만",
  "삼성전자는 빼줘",
];

// 지금 적용 중인 조건을 짧은 칩으로
function specChips(s) {
  if (!s) return [];
  const out = [];
  if (s.budget) out.push(`예산 ${manwon(s.budget)}`);
  if (s.themes?.length) out.push(`테마 ${s.themes.join(", ")}`);
  if (s.custom_themes?.length) out.push(`웹 검색 ${s.custom_themes.join(", ")}`);
  if (s.exclude_themes?.length) out.push(`제외 테마 ${s.exclude_themes.join(", ")}`);
  if (s.include?.length) out.push(`포함 ${s.include.join(", ")}`);
  if (s.exclude?.length) out.push(`제외 ${s.exclude.join(", ")}`);
  out.push(s.risk);
  if (s.n_stocks) out.push(`${s.n_stocks}종목`);
  if (s.max_weight) out.push(`종목당 최대 ${pct(s.max_weight, 0)}`);
  return out;
}

function Result({ r, onSelect }) {
  const [open, setOpen] = useState(false);
  const budget = r.budget;
  const cashWeight = r.cash_weight ??
    (budget ? budget.cash / budget.budget : 0);
  const web = (r.web || []).filter((w) => w.found.length || w.not_listed.length);
  return (
    <div className="result">
      {web.map((w) => (
        <p key={w.keyword} className="web-note">
          <span className="badge web">웹 검색</span> '{w.keyword}' 관련으로 찾은 종목: {w.found.join(", ") || "KOSPI에는 없음"}
          {w.not_listed.length > 0 && <span className="muted"> · DB 미등록 또는 종목 정보 불일치로 제외: {w.not_listed.join(", ")}</span>}
        </p>
      ))}
      {budget && (
        <div className="budget">
          <div>
            <span>매수 금액</span>
            <b>{manwon(budget.invested)}</b>
          </div>
          <div>
            <span>보유 현금 ({pct(cashWeight)})</span>
            <b>{manwon(budget.cash)}</b>
          </div>
          <div>
            <span>예산</span>
            <b>{manwon(budget.budget)}</b>
          </div>
        </div>
      )}
      {cashWeight > 0 && (
        <p className="hint">
          주식 투자 비중 {pct(1 - cashWeight)} ·
          현금 보유 비중 {pct(cashWeight)}
        </p>
      )}

      {r.items.length > 0 && (
        <table className="tbl small">
          <thead>
            <tr>
              <th>종목</th>
              <th>테마</th>
              {budget && <th className="r">주수 · 금액</th>}
              <th>전체 자산 대비 비중</th>
              <th className="r">모델 확률</th>
                <th className="r">보정 확률</th>
                <th>검토 상태</th>
              <th />
            </tr>
          </thead>
          <tbody>
            {r.items.map((i) => (
              <tr key={i.code} className="click" onClick={() => onSelect(i.code)}>
                <td>
                  {i.name} <span className="muted">{i.code}</span>
                  {i.via === "web" && (
                    <span className="badge web" title={i.web_reason || ""}>
                      웹 검색
                    </span>
                  )}
                </td>
                <td className="muted">{(i.themes || []).join(", ") || "-"}</td>
                {budget && (
                  <td className="r">
                    {i.shares.toLocaleString()}주 <span className="muted">· {manwon(i.amount)}</span>
                  </td>
                )}
                <td>
                  <div className="bar green">
                    <i style={{ width: `${i.weight * 100}%` }} />
                    <span>{pct(i.weight)}</span>
                  </div>
                </td>
                <td className="r">
                    {pct(i.model_probability ?? i.crash_probability)}
                  </td>
                  <td className="r">
                    {i.agent_probability != null
                      ? pct(i.agent_probability)
                      : "-"}
                  </td>
                  <td>
                    <span className={
                      i.review_status === "reviewed"
                        ? "review-complete"
                        : "muted"
                    }>
                      {i.review_status === "reviewed"
                        ? "검토 완료"
                        : "미검토"}
                    </span>
                  </td>
                <td className="r">
                  <Chevron />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      {r.review_summary && (
        <div className="review-overview">
          <h3>Full Agent 분석 결과</h3>
          <div className="review-metrics">
            <div>
              <span>검토 시도</span>
              <b>{r.review_summary.attempted}개</b>
            </div>
            <div>
              <span>검토 완료</span>
              <b>{r.review_summary.completed}개</b>
            </div>
            <div>
              <span>기존 분석 재사용</span>
              <b>{r.review_summary.cached}개</b>
            </div>
            <div>
              <span>최종 추천</span>
              <b>{r.review_summary.recommended}개</b>
            </div>
          </div>
          {r.review_summary.failed > 0 && (
            <p className="muted">
              분석 실패 {r.review_summary.failed}개 종목 제외
            </p>
          )}
        </div>
      )}

      {r.items.some((i) => i.review) && (
        <section className="review-reports">
          <h3>추천 분석 상세 리포트</h3>
          {r.items.map((item) => (
            <ReviewDetail key={item.code} item={item} />
          ))}
        </section>
      )}

      {r.warnings?.length > 0 && (
        <ul className="warn">
          {r.warnings.map((w, k) => (
            <li key={k}>{w}</li>
          ))}
        </ul>
      )}
      {r.excluded?.length > 0 && (
        <button className="link" onClick={() => setOpen(!open)}>
          뺀 종목 {r.excluded.length}개 {open ? "접기" : "보기"}
        </button>
      )}
      {open && (
        <ul className="excluded">
          {r.excluded.map((e) => (
            <li key={e.code}>
              {e.name} <span className="muted">· {e.reason}</span>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

export default function Advisor({ date, target, onSelect }) {
  const [msgs, setMsgs] = useState([]);
  const [spec, setSpec] = useState(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const end = useRef(null);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "nearest" });
  }, [msgs, busy]);

  // 기준일을 바꾸면 대화도 새로
  useEffect(() => {
    setMsgs([]);
    setSpec(null);
  }, [date]);

  async function send(message) {
    const m = message.trim();
    if (!m || busy) return;
    setText("");
    setMsgs((x) => [...x, { role: "user", text: m }]);
    setBusy(true);
    try {
      const r = await api.advisor(m, spec, date);
      setSpec(r.spec);
      setMsgs((x) => [...x, { role: "bot", text: r.reply, result: r }]);
    } catch (e) {
      setMsgs((x) => [...x, { role: "bot", text: `답을 못 받았어요: ${e.message}` }]);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card advisor">
      <div className="advisor-head">
        <div>
          <h2>포트폴리오 상담</h2>
          <p className="hint">
            원하는 방향을 적으면 {dayLabel(target)} 예측 급락 확률을 기준으로 비중을 나눠 드려요. 이어서 "삼성전자 빼줘"처럼
            고쳐 달라고 해도 됩니다.
          </p>
        </div>
        {msgs.length > 0 && (
          <button
            className="ghost"
            onClick={() => {
              setMsgs([]);
              setSpec(null);
            }}
          >
            새로 시작
          </button>
        )}
      </div>

      {spec && (
        <div className="chips">
          {specChips(spec).map((c) => (
            <span key={c} className="chip">
              {c}
            </span>
          ))}
        </div>
      )}

      <div className="chat">
        {msgs.length === 0 && (
          <div className="examples">
            {EXAMPLES.map((e) => (
              <button key={e} onClick={() => send(e)}>
                {e}
              </button>
            ))}
          </div>
        )}
        {msgs.map((m, i) => (
          <div key={i} className={`msg ${m.role}`}>
            <p>{m.text}</p>
            {m.result && <Result r={m.result} onSelect={onSelect} />}
          </div>
        ))}
        {busy && <div className="msg bot muted">뉴스·공시 수집 및 Full Agent 분석 중...</div>}
        <div ref={end} />
      </div>

      <form
        className="ask"
        onSubmit={(e) => {
          e.preventDefault();
          send(text);
        }}
      >
        <input
          value={text}
          onChange={(e) => setText(e.target.value)}
          placeholder="예: 1000만원 내에서 에어컨 관련 안전 높게"
          maxLength={500}
        />
        <button type="submit" disabled={busy || !text.trim()}>
          보내기
        </button>
      </form>
      <p className="muted tiny">급락 위험 기준으로 나눈 참고용 비중이고 투자 권유가 아님.</p>
    </section>
  );
}
