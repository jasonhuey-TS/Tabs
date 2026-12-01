import { useState, useEffect } from "react";
import { api } from "../api/client";

const Z = { accent: "#4B5EDE", accentLight: "#EEF0FD", textPrimary: "#111827", textSecondary: "#6B7280", textMuted: "#9CA3AF", border: "#E2E8F0", tableHeader: "#F8FAFC",
            good: "#15803D", fair: "#B45309", fairLight: "#FFFBEB", poor: "#B91C1C", poorLight: "#FEF2F2" };
const n = v => Number(v || 0).toLocaleString("en-US");
const day = iso => (iso ? new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "numeric", year: "numeric" }) : "none");
const GROUPS = [["zylo_only", "Active in Zylo only", Z.fair], ["tab_only", "Active in Tab only", Z.accent], ["both", "Active in both", Z.good], ["neither", "Not active in either", Z.textMuted]];
const REASON = { tab_older: "Older sign-in in Tab", tab_none: "No sign-in recorded in Tab", not_in_tab: "Not assigned in Tab", zylo_older: "Older activity in Zylo", zylo_none: "No activity date in Zylo", not_in_zylo: "Not listed in Zylo" };

/** Why does Zylo show a different number of active people than Tab? Person by person, using the same window on both sides. */
export default function ZyloCompare({ app, onClose }) {
  const [d, setD] = useState(null);
  const [open, setOpen] = useState(null);
  useEffect(() => { let alive = true; api.get(`/zylo/compare?app_id=${encodeURIComponent(app.id)}`).then(r => alive && setD(r)).catch(e => alive && setD({ state: "error", message: e.message || "Could not compare" })); return () => { alive = false; }; }, [app.id]);
  const go = page => { onClose(); window.dispatchEvent(new CustomEvent("tab:navigate", { detail: { page } })); };
  const box = { border: `1px solid ${Z.border}`, borderRadius: 10, padding: "10px 16px", flex: 1, minWidth: 180 };
  return (
    <div role="dialog" aria-label="Compare with Zylo" onClick={onClose} style={{ position: "fixed", inset: 0, background: "rgba(17,24,39,0.45)", zIndex: 70, display: "flex", alignItems: "center", justifyContent: "center" }}>
      <div onClick={e => e.stopPropagation()} style={{ background: "#fff", borderRadius: 14, width: 780, maxWidth: "94vw", maxHeight: "88vh", overflow: "auto", padding: "22px 26px" }}>
        <div style={{ display: "flex", alignItems: "center", marginBottom: 6 }}><h3 style={{ margin: 0, flex: 1, fontSize: 18 }}>Tab and Zylo: {app.name}</h3><button onClick={onClose} style={{ background: "none", border: "none", color: Z.accent, fontWeight: 600, cursor: "pointer" }}>Close</button></div>
        {!d ? <div data-loading style={{ color: Z.textMuted, padding: "20px 0" }}>Asking Zylo…</div> : d.state !== "ok" ? (
          <div data-state={d.state} style={{ padding: "8px 0" }}>
            <div style={{ background: Z.fairLight, border: "1px solid #FDE68A", color: Z.fair, borderRadius: 10, padding: "12px 14px", fontSize: 14, lineHeight: 1.55 }}>{d.message}</div>
            {["not_matched", "not_connected", "needs_permission"].includes(d.state) && <button onClick={() => go("zylo")} style={{ marginTop: 12, padding: "7px 14px", borderRadius: 8, border: `1px solid ${Z.accent}`, background: Z.accent, color: "#fff", fontWeight: 600, cursor: "pointer" }}>Open Zylo Sync</button>}
          </div>) : (<>
          <div style={{ fontSize: 13, color: Z.textSecondary, marginBottom: 14 }}>Active means activity in the past <strong>{d.window_days} days</strong>, counted the same way for both. People are matched by email.</div>
          <div style={{ display: "flex", gap: 12, flexWrap: "wrap", marginBottom: 14 }}>
            <div data-box="tab" style={box}><div style={{ fontSize: 12, color: Z.textMuted, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.05em" }}>Tab</div><div style={{ fontSize: 26, fontWeight: 700 }}>{n(d.tab.active)}</div><div style={{ fontSize: 13, color: Z.textSecondary }}>active of {n(d.tab.people)} assigned</div></div>
            <div data-box="zylo" style={box}><div style={{ fontSize: 12, color: Z.textMuted, fontWeight: 700, textTransform: "uppercase", letterSpacing: "0.05em" }}>Zylo ({d.zylo_app.name})</div><div style={{ fontSize: 26, fontWeight: 700 }}>{n(d.zylo.active)}</div>
              <div style={{ fontSize: 13, color: Z.textSecondary }}>active of {n(d.zylo.people)} listed{d.zylo.flagged_active !== null && d.zylo.flagged_active !== d.zylo.active && <span data-flag> · Zylo's own flag says {n(d.zylo.flagged_active)}</span>}</div></div>
          </div>
          <div data-explain style={{ background: Z.accentLight, border: "1px solid #C7D2FE", color: "#312E81", borderRadius: 10, padding: "12px 14px", fontSize: 14, lineHeight: 1.6, marginBottom: 14 }}>
            {d.explanation.map((t, i) => <p key={i} style={{ margin: i ? "6px 0 0" : 0 }}>{t}</p>)}
          </div>
          {GROUPS.map(([key, label, color]) => (
            <div key={key} data-group={key} style={{ borderTop: `1px solid ${Z.border}`, padding: "9px 0" }}>
              <div style={{ display: "flex", alignItems: "center", gap: 10 }}>
                <span style={{ width: 10, height: 10, borderRadius: "50%", background: color }} /><span style={{ flex: 1, fontWeight: 600 }}>{label}</span><strong data-count>{n(d.counts[key])}</strong>
                {d.counts[key] > 0 && <button aria-label={`Show people: ${label}`} onClick={() => setOpen(open === key ? null : key)} style={{ background: "none", border: "none", color: Z.accent, fontWeight: 600, cursor: "pointer", fontSize: 13 }}>{open === key ? "Hide" : "Show people"}</button>}
              </div>
              {open === key && (
                <div data-people style={{ marginTop: 8, overflow: "auto", maxHeight: 260 }}>
                  <table style={{ width: "100%", borderCollapse: "collapse", fontSize: 13 }}>
                    <thead><tr>{["Person", "Zylo last activity", "Tab last activity", "Why"].map(h => <th key={h} style={{ textAlign: "left", padding: "6px 8px", fontSize: 11, color: Z.textMuted, textTransform: "uppercase", background: Z.tableHeader }}>{h}</th>)}</tr></thead>
                    <tbody>{d.lists[key].map(p => <tr key={p.email} data-person={p.email}><td style={{ padding: "5px 8px" }}>{p.name ? <>{p.name}<div style={{ fontSize: 11.5, color: Z.textMuted }}>{p.email}</div></> : p.email}</td><td style={{ padding: "5px 8px" }}>{day(p.zylo_last)}</td><td style={{ padding: "5px 8px" }}>{day(p.tab_last)}</td><td style={{ padding: "5px 8px", color: Z.textSecondary }}>{p.reason ? REASON[p.reason] : ""}</td></tr>)}</tbody>
                  </table>
                  {d.more[key] > 0 && <div style={{ fontSize: 12, color: Z.textMuted, padding: "6px 8px" }}>…and {n(d.more[key])} more.</div>}
                </div>)}
            </div>))}
        </>)}
      </div>
    </div>
  );
}
