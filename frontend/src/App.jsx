import { useState, useEffect } from "react";
import Sidebar from "./components/Sidebar";
import Analytics from "./pages/Analytics";
import Apps from "./pages/Apps";
import Contracts from "./pages/Contracts";
import Licenses from "./pages/Licenses";
import SyncStatus from "./pages/SyncStatus";
import Settings from "./pages/Settings";
import IntegrationLibrary from "./pages/IntegrationLibrary";
import Reclamation from "./pages/Reclamation";
import Payments from "./pages/Payments";
import Assistant from "./pages/Assistant";
import Categories from "./pages/Categories";
import ZyloSync from "./pages/ZyloSync";
import ShadowIT from "./pages/ShadowIT";
import DataHealth from "./pages/DataHealth";
import Access from "./pages/Access";
import { MeProvider, useMe, NoAccess, ViewerBanner, SessionBanner, Toast } from "./auth/MeContext";

export default function App() {
  return <MeProvider><Shell /></MeProvider>;
}

function Shell() {
  const { me } = useMe();
  const [page, setPage] = useState("dashboard");
  const [workflowPrefill, setWorkflowPrefill] = useState(null);   // "Start Workflow" on an app opens the Reclamation form

  useEffect(() => {
    const onStart = e => { setWorkflowPrefill(e.detail); setPage("reclamation"); };
    const onNavigate = e => { if (e.detail && e.detail.page) setPage(e.detail.page); };
    window.addEventListener("tab:start-workflow", onStart);
    window.addEventListener("tab:navigate", onNavigate);
    return () => { window.removeEventListener("tab:start-workflow", onStart); window.removeEventListener("tab:navigate", onNavigate); };
  }, []);

  const pages = {
    dashboard: <Analytics />,
    reclamation: <Reclamation initialPrefill={workflowPrefill} onPrefillConsumed={() => setWorkflowPrefill(null)} />,
    apps: <Apps />,
    contracts: <Contracts />,
    licenses: <Licenses />,
    payments: <Payments />,
    assistant: <Assistant />,
    categories: <Categories />,
    zylo: <ZyloSync />,
    shadow: <ShadowIT />,
    health: <DataHealth />,
    access: <Access />,
    sync: <SyncStatus />,
    settings: <Settings />,
    "integration-library": <IntegrationLibrary />,
  };

  if (!me) return <div data-screen="loading" style={{ height: "100vh", background: "#F4F6FA" }} />;       // a moment, while Tab finds out who you are
  if (me.enforcing && me.role === "none") return <NoAccess me={me} />;          // only when roles are really being enforced: in log mode nobody is turned away

  return (
    <div style={{ display: "flex", height: "100vh", overflow: "hidden", fontFamily: "'Inter', -apple-system, BlinkMacSystemFont, sans-serif" }}>
      <Sidebar active={page} onNav={setPage} />
      <div style={{ flex: 1, display: "flex", flexDirection: "column", minWidth: 0 }}>
        <SessionBanner />
        <ViewerBanner />
        <main style={{ flex: 1, overflowY: "auto", background: "#F4F6FA", padding: "2rem 2.5rem" }}>
          {pages[page] || <Analytics />}
        </main>
      </div>
      <Toast />
    </div>
  );
}
