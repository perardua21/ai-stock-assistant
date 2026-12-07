// FastAPI 호출. dev 서버에서는 vite proxy가 /api 를 8000으로 넘김
async function get(path, init) {
  const res = await fetch(path, init);
  if (!res.ok) {
    let msg = `${res.status}`;
    try {
      msg = (await res.json()).detail || msg;
    } catch {
      /* 본문이 json이 아닐 때 */
    }
    throw new Error(msg);
  }
  return res.json();
}

const q = (date) => (date ? `?date=${date}` : "");

export const api = {
  dates: () => get("/api/dates"),
  risk: (date, limit = 30) => get(`/api/risk?limit=${limit}${date ? `&date=${date}` : ""}`),
  stock: (code, date) => get(`/api/stocks/${code}${q(date)}`),
  portfolio: (date) => get(`/api/portfolio${q(date)}`),
  advisor: (message, spec, date) =>
    get("/api/advisor", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message, spec, date }),
    }),
};
