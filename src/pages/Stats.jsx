import { useEffect, useState } from "react";
import api from "../api/api";

export default function Stats({ reports }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api
      .get("/analyses/stats")
      .then((r) => setData(r.data))
      .catch(() => setError("Can't reach the server."));
  }, []);

  if (error || !data) return <main className="page">{error || "Loading…"}</main>;

  const peak = Math.max(1, ...data.days.map((d) => d.total));
  const share = data.total ? Math.round((data.violence / data.total) * 100) : 0;

  return (
    <main className="page">
      <h1>{reports ? "Reports" : "Overview"}</h1>
      <div className="tiles">
        <div><b>{data.total}</b>Videos analysed</div>
        <div><b>{data.violence}</b>Potential incidents</div>
        <div><b>{data.normal}</b>Normal</div>
      </div>

      {reports ? (
        <>
          <h2>Classification split</h2>
          <div className="split"><span style={{ width: `${share}%` }} /></div>
          <p>{share}% flagged, {data.total ? 100 - share : 0}% normal</p>

          <h2>Last 14 active days</h2>
          {data.days.map((d) => (
            <div className="barRow" key={d.day}>
              <span>{d.day}</span>
              <div className="bar" style={{ width: `${(d.total / peak) * 60}%` }}>
                <i style={{ width: `${(d.violence / d.total) * 100}%` }} />
              </div>
              <span>{d.violence}/{d.total}</span>
            </div>
          ))}

          <a className="export" href={`${api.defaults.baseURL}/alerts/export.csv`}>Export incidents CSV</a>
        </>
      ) : (
        <>
          <h2>Recent activity</h2>
          <table>
            <tbody>
              {data.recent.map((r) => (
                <tr key={r.id}>
                  <td>{new Date(r.created_at).toLocaleString("en-IN")}</td>
                  <td>{r.source}</td>
                  <td>{r.label === "violence" ? "Potential incident" : "Normal"}</td>
                  <td>{Math.round(r.confidence * 100)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
      <p className="note">AI detections are not proof of an incident. A person must review them.</p>
    </main>
  );
}
