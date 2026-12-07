// 라이브러리 없이 SVG로 그리는 간단한 선 그래프. points = [[날짜, 값], ...]
export default function LineChart({ points, format = (v) => v, color = "#3182f6", height = 140 }) {
  const data = points.filter((p) => p[1] != null);
  if (data.length < 2) return <div className="muted">데이터 부족</div>;

  const W = 600;
  const H = height;
  const pad = { l: 8, r: 8, t: 10, b: 20 };
  const ys = data.map((p) => p[1]);
  const min = Math.min(...ys);
  const max = Math.max(...ys);
  const span = max - min || 1;
  const x = (i) => pad.l + (i / (data.length - 1)) * (W - pad.l - pad.r);
  const y = (v) => pad.t + (1 - (v - min) / span) * (H - pad.t - pad.b);
  const path = data.map((p, i) => `${i ? "L" : "M"}${x(i).toFixed(1)},${y(p[1]).toFixed(1)}`).join(" ");
  const last = data[data.length - 1];

  return (
    <div className="chart">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" role="img">
        <defs>
          <linearGradient id={`g${color.slice(1)}`} x1="0" x2="0" y1="0" y2="1">
            <stop offset="0" stopColor={color} stopOpacity="0.28" />
            <stop offset="1" stopColor={color} stopOpacity="0" />
          </linearGradient>
        </defs>
        <path d={`${path} L${x(data.length - 1).toFixed(1)},${H - pad.b} L${pad.l},${H - pad.b} Z`} fill={`url(#g${color.slice(1)})`} />
        <path d={path} fill="none" stroke={color} strokeWidth="2" vectorEffect="non-scaling-stroke" />
        <circle cx={x(data.length - 1)} cy={y(last[1])} r="3" fill={color} />
      </svg>
      <div className="axis">
        <span>{data[0][0]}</span>
        <span>
          최저 {format(min)} · 최고 {format(max)} · 마지막 <b>{format(last[1])}</b>
        </span>
        <span>{last[0]}</span>
      </div>
    </div>
  );
}
