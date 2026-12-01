import { createContext, useContext, useEffect, useState } from "react";
import { api } from "../api/client";

// Who is signed in, and what role they have. Tab's server makes the real decisions; this only decides what to show.
const MeContext = createContext({ me: null, expired: false, toast: null, dismissToast: () => {} });
export const useMe = () => useContext(MeContext);

export function MeProvider({ children }) {
  const [me, setMe] = useState(null);
  const [expired, setExpired] = useState(false);
  const [toast, setToast] = useState(null);

  useEffect(() => {
    let alive = true;
    api.get("/me").then(m => alive && setMe(m)).catch(() => alive && setMe({ enabled: false, role: "admin" }));       // can't tell: show everything; the server still enforces
    return () => { alive = false; };
  }, []);

  // A safety net for every page: when the server says "sign in again" or "you can't do that", say so plainly instead of failing silently.
  useEffect(() => {
    const original = window.fetch;
    window.fetch = async (...args) => {
      const res = await original(...args);
      try {
        const url = String(typeof args[0] === "string" ? args[0] : (args[0] && args[0].url) || "");
        if (url.includes("/api/")) {
          if (res.status === 401) setExpired(true);
          else if (res.status === 403) {
            const body = await res.clone().json().catch(() => null);
            if (body && typeof body.detail === "string") setToast(body.detail);
          }
        }
      } catch { /* never let the safety net break a request */ }
      return res;
    };
    return () => { window.fetch = original; };
  }, []);

  useEffect(() => {
    if (!toast) return undefined;
    const id = setTimeout(() => setToast(null), 8000);
    return () => clearTimeout(id);
  }, [toast]);

  return <MeContext.Provider value={{ me, expired, toast, dismissToast: () => setToast(null) }}>{children}</MeContext.Provider>;
}

const bar = { padding: "8px 20px", fontSize: 13, display: "flex", alignItems: "center", gap: 12, flexShrink: 0 };

export function ViewerBanner() {
  const { me } = useMe();
  if (!(me && me.enabled && me.enforcing && me.role === "viewer")) return null;
  return <div data-banner="viewer" style={{ ...bar, background: "#EEF0FD", color: "#3730A3", borderBottom: "1px solid #C7D2FE" }}>
    <strong>View-only access.</strong> You can look around and ask Tab questions. Changes need a Tab admin.</div>;
}

export function SessionBanner() {
  const { expired } = useMe();
  if (!expired) return null;
  return <div data-banner="expired" role="alert" style={{ ...bar, background: "#FEF2F2", color: "#B91C1C", borderBottom: "1px solid #FECACA" }}>
    <span style={{ flex: 1 }}><strong>Your sign-in has expired.</strong> Reload to sign in again.</span>
    <button onClick={() => window.location.reload()} style={{ padding: "5px 12px", borderRadius: 8, border: "1px solid #B91C1C", background: "#B91C1C", color: "#fff", fontWeight: 600, cursor: "pointer" }}>Reload</button></div>;
}

export function Toast() {
  const { toast, dismissToast } = useMe();
  if (!toast) return null;
  return <div data-toast role="status" style={{ position: "fixed", right: 20, bottom: 20, zIndex: 80, maxWidth: 380, background: "#111827", color: "#fff", borderRadius: 10, padding: "12px 16px", fontSize: 13.5, lineHeight: 1.5, boxShadow: "0 8px 24px rgba(0,0,0,0.25)", display: "flex", gap: 12 }}>
    <span style={{ flex: 1 }}>{toast}</span><button aria-label="Dismiss" onClick={dismissToast} style={{ background: "none", border: "none", color: "#9CA3AF", cursor: "pointer", fontSize: 18, lineHeight: 1 }}>×</button></div>;
}

export function NoAccess({ me }) {
  return (
    <div data-screen="no-access" style={{ minHeight: "100vh", display: "flex", alignItems: "center", justifyContent: "center", background: "#F4F6FA", fontFamily: "'Inter', -apple-system, sans-serif", padding: 24 }}>
      <div style={{ background: "#fff", border: "1px solid #E2E8F0", borderRadius: 14, padding: "32px 36px", maxWidth: 480, boxShadow: "0 1px 3px rgba(0,0,0,0.05)" }}>
        <h1 style={{ margin: "0 0 8px", fontSize: 22 }}>You don't have access to Tab yet</h1>
        <p style={{ margin: "0 0 12px", color: "#4B5563", lineHeight: 1.6, fontSize: 14.5 }}>{me.message || "Ask a Tab admin to add you to a Tab group in Okta."}</p>
        <p style={{ margin: "0 0 20px", color: "#9CA3AF", fontSize: 13 }}>Signed in as {me.email}</p>
        <button onClick={() => window.location.reload()} style={{ padding: "8px 16px", borderRadius: 8, border: "1px solid #4B5EDE", background: "#4B5EDE", color: "#fff", fontWeight: 600, cursor: "pointer" }}>Check again</button>
      </div>
    </div>
  );
}
