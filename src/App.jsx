import { useEffect, useState } from "react";
import "./App.css";
import Dashboard from "./pages/Dashboard";
import Stats from "./pages/Stats";
import AlertDashboard from "./components/AlertDashboard";

const PAGES = {
  overview: ["Overview", <Stats key="overview" />],
  analyze: ["Video Analysis", <Dashboard />],
  incidents: ["Incidents", <AlertDashboard />],
  reports: ["Reports", <Stats key="reports" reports />],
};

const section = () => location.hash.slice(1).split("/")[0];
const current = () => (PAGES[section()] ? section() : "overview");

function App() {
  const [page, setPage] = useState(current);

  useEffect(() => {
    const onChange = () => setPage(current());
    window.addEventListener("hashchange", onChange);
    return () => window.removeEventListener("hashchange", onChange);
  }, []);

  return (
    <div className="shell">
      <nav className="side">
        <strong>Sentinel Eye</strong>
        {Object.entries(PAGES).map(([key, [name]]) => (
          <a key={key} href={`#${key}`} className={key === page ? "on" : ""}>{name}</a>
        ))}
      </nav>
      <div className="content">{PAGES[page][1]}</div>
    </div>
  );
}

export default App;
