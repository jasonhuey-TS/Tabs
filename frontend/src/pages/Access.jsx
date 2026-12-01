import { useState, useEffect, useCallback } from "react";
import { api } from "../api/client";

const Z = { accent: "#4B5EDE", accentLight: "#EEF0FD", textPrimary: "#111827", textSecondary: "#6B7280", textMuted: "#9CA3AF", border: "#E2E8F0", cardBg: "#FFFFFF", tableHeader: "#F8FAFC",
            good: "#15803D", goodLight: "#F0FDF4", fair: "#B45309", fairLight: "#FFFBEB", poor: "#B91C1C", poorLight: "#FEF2F2" };
const card = { background: Z.cardBg, border: `1px solid ${Z.border}`, borderRadius: 12, boxShadow: "0 1px 3px rgba(0,0,0,0.04)", padding: "16px 20px", marginBottom: 16 };
const th = { padding: "8px 12px", textAlign: "left", fontSize: 11, fontWeight: 700, color: Z.textMuted, textTransform: "uppercase", letterSpacing: "0.05em", background: Z.tableHeader, borderBottom: `1px solid ${Z.border}` };
const td = { padding: "8px 12px", fontSize: 13, borderBottom: `1px solid ${Z.border}`, verticalAlign: "top" };
const input = { padding: "7px 10px", borderRadius: 8, border: `1px solid ${Z.border}`, fontSize: 13, fontFamily: "inherit" };
const n = v => Number(v || 0).toLocaleString("en-US");
const when = iso => (iso ? new Date(iso).toLocaleString("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit" }) : "—");
const MODE = {
  off: ["Off", Z.textMuted, "Everyone Okta lets in is a full admin. Nothing is checked or recorded."],
  log: ["Logging", Z.fair, "Tab checks and records who does what, and notes what would be blocked, but blocks nothing yet."],
  enforce: ["Enforcing", Z.good, "Viewers can look but not change anything. Everyone without a group is turned away."],
};
const OUTCOME = { Allowed: Z.good, Blocked: Z.poor, "Would be blocked": Z.fair };
const WHY = { break_glass: "Your email is on the always-admin list.", admin_group: "You're in an admin group in Okta.", viewer_group: "You're in a viewer group in Okta." };

function Groups({ list }) {
  if (list === null || list === undefined) return <span style={{ color: Z.textMuted }}>not recorded yet</span>;
  if (list.length === 0) return <span data-groups="none" style={{ color: Z.poor, fontWeight: 600 }}>none received</span>;
  return <span data-groups="some">{list.map(g => <span key={g} style={{ display: "inline-block", fontSize: 11.5, padding: "1px 7px", borderRadius: 100, background: "#F3F4F6", color: Z.textSecondary, marginRight: 4, marginBottom: 2 }}>{g}</span>)}</span>;
}

function Pill({ role }) {
  const c = role === "admin" ? [Z.accent, Z.accentLight] : role === "viewer" ? [Z.textSecondary, "#F3F4F6"] : [Z.poor, Z.poorLight];
  return <span data-role={role || "none"} style={{ fontSize: 11, fontWeight: 700, padding: "2px 8px", borderRadius: 100, color: c[0], background: c[1] }}>{role === "admin" ? "Admin" : role === "viewer" ? "Viewer" : "No role"}</span>;
}

export default function Access() {
  const [o, setO] = useState(null);
  const [error, setError] = useState(null);
  const [q, setQ] = useState("");
  const [blockedOnly, setBlockedOnly] = useState(false);
  const [changesOnly, setChangesOnly] = useState(false);
  const [rows, setRows] = useState(null);
  const [you, setYou] = useState(null);
  useEffect(() => { api.get("/me").then(setYou).catch(() => setYou(null)); }, []);
  useEffect(() => { api.get("/access/overview").then(setO).catch(e => setError(e.message || "Could not load access details")); }, []);
  const qs = useCallback(() => new URLSearchParams({ ...(q.trim() && { email: q.trim() }), ...(blockedOnly && { only_blocked: "true" }), ...(changesOnly && { only_changes: "true" }) }).toString(), [q, blockedOnly, changesOnly]);
  useEffect(() => { const t = setTimeout(() => api.get(`/access/audit?${qs()}`).then(r => setRows(r.rows)).catch(() => setRows([])), q ? 250 : 0); return () => clearTimeout(t); }, [qs, q]);

  if (error) return <div style={{ padding: "24px 32px", color: Z.poor }}>{error}</div>;
  if (!o) return <div style={{ padding: "24px 32px", color: Z.textMuted }}>Loading…</div>;
  const [label, color, blurb] = MODE[o.effective_mode] || MODE.off;
  return (
    <div style={{ padding: "24px 32px", maxWidth: 1100 }}>
      <h2 style={{ margin: "0 0 4px", fontSize: 22 }}>Access</h2>
      <div style={{ fontSize: 13.5, color: Z.textSecondary, marginBottom: 18 }}>Who can use Tab, what they've done, and whether roles are switched on.</div>

      <div style={card} data-card="mode">
        <div style={{ display: "flex", alignItems: "center", gap: 10, marginBottom: 4 }}>
          <span style={{ fontWeight: 700, fontSize: 15 }}>Roles are</span><span data-mode={o.effective_mode} style={{ fontWeight: 800, fontSize: 15, color }}>{label}</span>
        </div>
        <div style={{ fontSize: 13.5, color: Z.textSecondary, marginBottom: 8 }}>{blurb}</div>
        {o.problem && <div data-problem style={{ background: Z.fairLight, border: "1px solid #FDE68A", color: Z.fair, borderRadius: 8, padding: "8px 12px", fontSize: 13, marginBottom: 8 }}>{o.problem}</div>}
        <div style={{ fontSize: 13, color: Z.textSecondary, lineHeight: 1.7 }}>
          <div>Admins: <strong data-admin-groups>{o.admin_groups.length ? o.admin_groups.join(", ") : "none set"}</strong> · Viewers: <strong data-viewer-groups>{o.viewer_groups.length ? o.viewer_groups.join(", ") : "none set"}</strong> · Always-admin emails: <strong>{n(o.break_glass_count)}</strong></div>
          {o.effective_mode === "log" && <div data-next style={{ marginTop: 6 }}>When the list below looks right, set <code>AUTH_MODE</code> to <code>enforce</code> in Coolify and redeploy.</div>}
          {o.effective_mode === "off" && <div data-next style={{ marginTop: 6 }}>To start, set <code>AUTH_MODE</code> to <code>log</code> in Coolify and redeploy. Nothing will be blocked.</div>}
        </div>
        {o.effective_mode !== "off" && (
          <div data-counts style={{ display: "flex", gap: 36, marginTop: 12, flexWrap: "wrap" }}>
            {[["Changes made", o.counts.changes], ["Blocked", o.counts.blocked], ["Would have been blocked", o.counts.would_block]].map(([l, v]) => <div key={l}><div style={{ fontSize: 22, fontWeight: 700 }}>{n(v)}</div><div style={{ fontSize: 12, color: Z.textSecondary }}>{l} in the last {o.window_days} days</div></div>)}
          </div>)}
      </div>

      {you && you.enabled && (
        <div style={card} data-card="you">
          <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 6 }}>How Tab sees you</div>
          <div data-you-role style={{ fontSize: 13.5, marginBottom: 6 }}><Pill role={you.role === "none" ? null : you.role} /> <span style={{ marginLeft: 6 }}>{you.role === "none" ? "None of the groups Okta sent match a Tab role." : WHY[you.via] || ""}</span></div>
          <div data-you-groups style={{ fontSize: 13, color: Z.textSecondary }}>Groups Okta sent with your sign-in: <Groups list={you.groups} /></div>
          {you.via === "break_glass" && <div data-you-note style={{ marginTop: 8, background: Z.fairLight, border: "1px solid #FDE68A", color: Z.fair, borderRadius: 8, padding: "8px 12px", fontSize: 13 }}>You're an admin because of the always-admin list, so this doesn't show whether Okta's groups are working. Check the groups listed for other people below.</div>}
          {(you.groups || []).length === 0 && you.groups !== undefined && <div data-you-empty style={{ marginTop: 8, background: Z.poorLight, border: "1px solid #FECACA", color: Z.poor, borderRadius: 8, padding: "8px 12px", fontSize: 13 }}>Okta sent no groups at all, so the groups can't decide anyone's role. In Okta, check the <code>groups</code> claim: it should be on the default authorization server, included in the ID token (Always), with a filter that matches your group names. Then sign out and in again.</div>}
        </div>)}

      {o.would_block.length > 0 && (
        <div style={card} data-card="would-block">
          <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 2 }}>What would be blocked once roles are enforced</div>
          <div style={{ fontSize: 12.5, color: Z.textMuted, marginBottom: 8 }}>If any of these are things the person should be allowed to do, put them in the Admins group before enforcing.</div>
          <table style={{ width: "100%", borderCollapse: "collapse" }}><thead><tr><th style={th}>Person</th><th style={th}>Role</th><th style={th}>Tried to</th><th style={th}>Times</th></tr></thead>
            <tbody>{o.would_block.map((w, i) => <tr key={i} data-would-block><td style={td}>{w.email}</td><td style={td}><Pill role={w.role} /></td><td style={{ ...td, fontFamily: "monospace", fontSize: 12 }}>{w.method} {w.path}</td><td style={td}>{n(w.count)}</td></tr>)}</tbody></table>
        </div>)}

      <div style={card} data-card="people">
        <div style={{ fontWeight: 700, fontSize: 14, marginBottom: 8 }}>Who has signed in ({n(o.users.length)})</div>
        {o.users.some(u => !u.role) && (
          <div data-no-role-help style={{ background: Z.fairLight, border: "1px solid #FDE68A", color: Z.fair, borderRadius: 8, padding: "8px 12px", fontSize: 13, lineHeight: 1.5, marginBottom: 10 }}>
            Someone shows <strong>No role</strong>? Look at what Okta sent for them. If their groups don't include {[...o.admin_groups, ...o.viewer_groups].join(" or ") || "a Tab group"}, Okta isn't sending that group: check they're in it, that the <code>groups</code> claim is set up, and that they've signed out and in again.
            If the group <em>is</em> listed, the name in Tab's settings doesn't match it exactly (capitals don't matter, spaces do).
          </div>)}
        {o.users.length === 0 ? <div style={{ fontSize: 13, color: Z.textMuted }}>{o.effective_mode === "off" ? "Not recorded while roles are off." : "Nobody yet."}</div> : (
          <table style={{ width: "100%", borderCollapse: "collapse" }}><thead><tr><th style={th}>Person</th><th style={th}>Role</th><th style={th}>Groups Okta sent</th><th style={th}>First seen</th><th style={th}>Last seen</th></tr></thead>
            <tbody>{o.users.map(u => <tr key={u.email} data-person={u.email}><td style={td}><div style={{ fontWeight: 600 }}>{u.name || u.email}</div>{u.name && <div style={{ fontSize: 12, color: Z.textMuted }}>{u.email}</div>}</td><td style={td}><Pill role={u.role} /></td><td style={td}><Groups list={u.groups} /></td><td style={td}>{when(u.first_seen_at)}</td><td style={td}>{when(u.last_seen_at)}</td></tr>)}</tbody></table>)}
      </div>

      <div style={card} data-card="activity">
        <div style={{ display: "flex", alignItems: "center", gap: 10, flexWrap: "wrap", marginBottom: 10 }}>
          <div style={{ fontWeight: 700, fontSize: 14, flex: 1 }}>Activity</div>
          <input aria-label="Search by person" placeholder="Search by person…" style={{ ...input, width: 190 }} value={q} onChange={e => setQ(e.target.value)} />
          <label style={{ fontSize: 13 }}><input type="checkbox" checked={changesOnly} onChange={e => setChangesOnly(e.target.checked)} /> Changes only</label>
          <label style={{ fontSize: 13 }}><input type="checkbox" checked={blockedOnly} onChange={e => setBlockedOnly(e.target.checked)} /> Blocked or would-be-blocked only</label>
          <a data-csv href={`/api/v1/access/audit.csv?${qs()}`} style={{ fontSize: 13, color: Z.accent, fontWeight: 600 }}>Download CSV</a>
        </div>
        {!rows ? <div style={{ color: Z.textMuted, fontSize: 13 }}>Loading…</div> : rows.length === 0 ? <div data-empty style={{ fontSize: 13, color: Z.textMuted }}>Nothing recorded for this view.</div> : (
          <div style={{ overflow: "auto" }}><table style={{ width: "100%", borderCollapse: "collapse" }}><thead><tr><th style={th}>When</th><th style={th}>Person</th><th style={th}>What</th><th style={th}>Outcome</th></tr></thead>
            <tbody>{rows.map((r, i) => <tr key={i} data-row><td style={{ ...td, whiteSpace: "nowrap" }}>{when(r.at)}</td><td style={td}>{r.email} <Pill role={r.role} /></td><td style={{ ...td, fontFamily: "monospace", fontSize: 12 }}>{r.method} {r.path}</td>
              <td style={td}><span data-outcome={r.outcome} style={{ fontWeight: 700, color: OUTCOME[r.outcome] }}>{r.outcome}</span>{r.reason && <div style={{ fontSize: 12, color: Z.textMuted }}>{r.reason}</div>}</td></tr>)}</tbody></table></div>)}
        <div style={{ fontSize: 12, color: Z.textMuted, marginTop: 8 }}>Changes and blocked requests are kept for a year. What was typed or uploaded is never stored.</div>
      </div>
    </div>
  );
}
