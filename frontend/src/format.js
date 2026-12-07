export const pct = (v, digits = 1) => (v == null ? "-" : `${(v * 100).toFixed(digits)}%`);
export const num = (v, digits = 3) => (v == null ? "-" : Number(v).toFixed(digits));
export const won = (v) => (v == null ? "-" : Math.round(v).toLocaleString("ko-KR"));

// 9990980 -> "999만 980원", 10000000 -> "1,000만원"
export const manwon = (v) => {
  if (v == null) return "-";
  const n = Math.round(v);
  if (n < 10000) return `${n.toLocaleString("ko-KR")}원`;
  const man = Math.floor(n / 10000);
  const rest = n % 10000;
  return rest ? `${man.toLocaleString("ko-KR")}만 ${rest.toLocaleString("ko-KR")}원` : `${man.toLocaleString("ko-KR")}만원`;
};

// "2026-12-08" -> "12월 8일(화)"
export const dayLabel = (s) => {
  if (!s) return "-";
  const [y, m, d] = s.split("-").map(Number);
  const w = "일월화수목금토"[new Date(y, m - 1, d).getDay()];
  return `${m}월 ${d}일(${w})`;
};

// 피처 이름을 화면에 보여줄 한국어로
export const FEATURE_LABELS = {
  ret_1: "1일 수익률",
  ret_5: "5일 수익률",
  ret_20: "20일 수익률",
  ret_60: "60일 수익률",
  vol_20: "20일 변동성",
  vol_60: "60일 변동성",
  vol_ratio: "변동성 변화(20/60일)",
  drawdown_252: "1년 고점 대비 하락",
  ma_gap_20: "20일선 이격",
  ma_gap_60: "60일선 이격",
  range_5: "최근 5일 고저폭",
  max_drop_20: "20일 최대 일간 하락",
  down_days_5: "최근 5일 하락일 수",
  limit_down_60: "60일 내 하한가 근접",
  volume_ratio_20: "거래량 급증",
  log_trading_value_20: "거래대금 규모",
  log_market_cap: "시가총액 규모",
  foreign_flow_5: "외국인 5일 순매수",
  foreign_flow_20: "외국인 20일 순매수",
  inst_flow_5: "기관 5일 순매수",
  inst_flow_20: "기관 20일 순매수",
  foreign_sell_streak: "외국인 연속 순매도",
  mkt_ret_5: "KOSPI 5일 수익률",
  mkt_ret_20: "KOSPI 20일 수익률",
  mkt_vol_20: "KOSPI 변동성",
  rel_ret_20: "시장 대비 20일 수익률",
  beta_60: "베타",
  p_crash: "Chronos 급락 확률",
  q05_ret_min: "Chronos 하위 5% 수익률",
  q10_ret: "Chronos 하위 10% 수익률",
  q50_ret: "Chronos 중앙값 수익률",
  q90_ret: "Chronos 상위 10% 수익률",
  spread: "Chronos 불확실성",
  skew: "Chronos 꼬리 비대칭",
};

export const JUDGMENT = {
  high: { text: "위험", cls: "badge high" },
  medium: { text: "주의", cls: "badge medium" },
  low: { text: "낮음", cls: "badge low" },
};

// 급락 확률 색: 30% 이상 빨강, 15% 이상 주황
export const riskTone = (p) => (p >= 0.3 ? "high" : p >= 0.15 ? "medium" : "base");

// 뉴스 위험 등급
export const NEWS = {
  상: "badge high",
  중: "badge medium",
  하: "badge low",
};

export const VARIANT_LABELS = {
  "system@1": "full (스킬·메모리 포함)",
  "system@1:search": "search (+뉴스·공시)",
  "system@1:signal": "signal (분류기 결과만)",
};
