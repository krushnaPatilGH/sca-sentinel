"use client";

import { useEffect, useState } from "react";
import { zipSync } from "fflate";

const API = "/api/v1";
const MAX_ARCHIVE = 16 * 1024 * 1024;
const IGNORED = new Set([".git", "node_modules", ".venv", "vendor", "__pycache__"]);
const date = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

async function request(path, options) {
  const response = await fetch(API + path, { cache: "no-store", ...options });
  if (!response.ok) {
    const error = await response.json().catch(() => ({}));
    const detail = Array.isArray(error.detail) ? error.detail[0]?.msg : error.detail;
    const failure = new Error(detail || "The request could not be completed.");
    failure.status = response.status;
    throw failure;
  }
  return response.status === 204 ? null : response.json();
}

function post(data) {
  return { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data) };
}

function Status({ value }) {
  return <span className={"status " + value}>{value}</span>;
}

function Dialog({ title, busy, onClose, children }) {
  useEffect(() => {
    const dialog = document.getElementById("dialog");
    dialog.showModal();
  }, []);
  return (
    <dialog id="dialog" aria-labelledby="dialog-title" onCancel={(event) => {
      event.preventDefault();
      if (!busy) onClose();
    }}>
      <h2 id="dialog-title">{title}</h2>
      {children}
    </dialog>
  );
}

function Account({ onAuth }) {
  const [register, setRegister] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  return (
    <section className="panel account">
      <h1>{register ? "Create account" : "Sign in"}</h1>
      <form onSubmit={async (event) => {
        event.preventDefault();
        setError("");
        setBusy(true);
        try {
          const values = new FormData(event.currentTarget);
          const user = await request(register ? "/auth/register" : "/auth/login", post(Object.fromEntries(values)));
          onAuth({ required: true, ...user });
        } catch (failure) {
          setError(failure.message);
        } finally { setBusy(false); }
      }}>
        <label>Username<input name="username" autoComplete="username" minLength={3} maxLength={64} required /></label>
        <label>Password<input name="password" type="password" minLength={register ? 10 : undefined}
          autoComplete={register ? "new-password" : "current-password"} required /></label>
        {register && <small>Use at least 10 characters.</small>}
        {error && <p className="error" role="alert">{error}</p>}
        <button disabled={busy}>{register ? "Create account" : "Sign in"}</button>
        <button type="button" className="secondary" disabled={busy} onClick={() => {
          setError("");
          setRegister(!register);
        }}>{register ? "Back to sign in" : "Create an account"}</button>
      </form>
    </section>
  );
}

function ProjectDialog({ onSave, onClose }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <Dialog title="New project" busy={busy} onClose={onClose}>
      <form onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        setError("");
        const fields = new FormData(event.currentTarget);
        try {
          const project = await request("/projects", post({
            name: fields.get("name").trim(),
            repository: fields.get("repository").trim() || null,
          }));
          onSave(project);
        } catch (failure) { setError(failure.message); }
        finally { setBusy(false); }
      }}>
        <label>Project name<input name="name" maxLength={255} required autoFocus /></label>
        <label>GitHub repository (optional)<input name="repository" type="url" maxLength={2048}
          placeholder="https://github.com/owner/repository" /></label>
        {error && <p role="alert" className="error">{error}</p>}
        <div className="actions">
          <button type="button" className="secondary" onClick={onClose} disabled={busy}>Cancel</button>
          <button disabled={busy}>Create project</button>
        </div>
      </form>
    </Dialog>
  );
}

async function folderArchive(files) {
  const entries = Object.create(null);
  let total = 0;
  let count = 0;
  for (const file of files) {
    const parts = file.webkitRelativePath.split("/");
    if (parts.some((part) => IGNORED.has(part))) continue;
    if (++count > 15_000) throw new Error("The folder contains too many files.");
    if (file.size > 4 * 1024 * 1024) {
      if (["package.json", "package-lock.json", "requirements.txt", "pyproject.toml"].includes(file.name)) {
        throw new Error("A manifest exceeds 4 MB.");
      }
      continue;
    }
    total += file.size;
    if (total > 32 * 1024 * 1024) throw new Error("The selected folder exceeds 32 MB.");
    entries[parts.slice(1).join("/")] = new Uint8Array(await file.arrayBuffer());
  }
  if (!Object.keys(entries).length) throw new Error("Select a folder with source files.");
  return zipSync(entries, { level: 3 });
}

function ScanDialog({ project, onSave, onClose }) {
  const [source, setSource] = useState("github");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  return (
    <Dialog title="Scan repository" busy={busy} onClose={onClose}>
      <form onSubmit={async (event) => {
        event.preventDefault();
        setBusy(true);
        setError("");
        const form = event.currentTarget;
        try {
          const input = form.elements.repository;
          let body = input.value.trim();
          if (source === "zip") body = input.files[0];
          if (source === "folder") body = await folderArchive(input.files);
          if ((body.size ?? body.byteLength ?? 0) > MAX_ARCHIVE) throw new Error("Choose an archive under 16 MB.");
          const scan = await request("/projects/" + project.id + "/analyses?source=" + source, {
            method: "POST", body, headers: { "Content-Type": source === "github" ? "text/plain" : "application/zip" },
          });
          onSave(scan);
        } catch (failure) { setError(failure.message); }
        finally { setBusy(false); }
      }}>
        <label>Repository source<select value={source} disabled={busy} onChange={(event) => setSource(event.target.value)}>
          <option value="github">Public GitHub repository</option>
          <option value="zip">ZIP archive</option>
          <option value="folder">Local repository folder</option>
        </select></label>
        {source === "github" && <label>Repository URL<input key="github" type="url" name="repository" required
          placeholder="https://github.com/owner/repository" defaultValue={project.repository ?? ""} /></label>}
        {source === "zip" && <label>ZIP archive<input key="zip" type="file" name="repository" accept=".zip" required /></label>}
        {source === "folder" && <label>Local folder<input key="folder" type="file" name="repository" webkitdirectory="" required /></label>}
        <p className="muted">Repository files are read without running project code. Advisory matching sends package names and versions to OSV. Maintenance checks query npm and PyPI metadata.</p>
        {error && <p role="alert" className="error">{error}</p>}
        <div className="actions">
          <button type="button" className="secondary" onClick={onClose} disabled={busy}>Cancel</button>
          <button disabled={busy}>{busy ? "Submitting…" : "Run scan"}</button>
        </div>
      </form>
    </Dialog>
  );
}

function Findings({ findings }) {
  const [category, setCategory] = useState("");
  const [limit, setLimit] = useState(50);
  const visible = findings.filter((item) => !category || item.category === category);
  return (
    <>
      <label className="filter">Filter findings<select value={category} onChange={(event) => {
        setCategory(event.target.value); setLimit(50);
      }}>
        <option value="">All findings</option>
        {[...new Set(findings.map((item) => item.category))].sort().map((value) => <option key={value}>{value}</option>)}
      </select></label>
      {visible.length > 0 && <p className="result-count" role="status">{visible.length} {visible.length === 1 ? "finding" : "findings"}</p>}
      {!visible.length && <p className="empty">{category ? "No findings match this category." : "No findings were detected in the completed checks."}</p>}
      <div className="list">
        {visible.slice(0, limit).map((item, index) => (
          <details key={category + index} className="finding">
            <summary>
              <span><strong>{item.title}</strong><small>{item.category} · {item.path}{item.line ? ":" + item.line : ""}</small></span>
              <Status value={item.priority} />
            </summary>
            <div className="detail">
              <p>{item.impact}</p>
              <h4>Recommended action</h4><p>{item.remediation}</p>
              <small>Risk {item.score}/100 · Severity {item.severity}{item.cvss != null ? " · CVSS " + item.cvss : ""}</small>
              {item.advisory && <p><a href={"https://osv.dev/vulnerability/" + encodeURIComponent(item.advisory)}
                target="_blank" rel="noreferrer">View OSV advisory</a></p>}
              {!!item.affected?.length && <details><summary>Affected ranges</summary>
                {item.affected.map((range, position) => <p key={position}>
                  {range.events.map((event) => Object.entries(event).map(([key, value]) => key + " " + value).join(", ")).join(" · ")}
                </p>)}</details>}
              <details><summary>Risk factors</summary><p>{Object.entries(item.factors)
                .map(([name, value]) => name + " " + Math.round(value * 100) + "%").join(" · ")}</p></details>
            </div>
          </details>
        ))}
      </div>
      {visible.length > limit && <button className="secondary more" onClick={() => setLimit(limit + 50)}>Show more findings</button>}
    </>
  );
}

function Dependencies({ report }) {
  const [query, setQuery] = useState("");
  const [limit, setLimit] = useState(50);
  const byId = new Map(report.packages.map((item) => [item.id, item]));
  const children = new Map();
  for (const [parent, child] of report.relationships) {
    const list = children.get(parent) || [];
    list.push(byId.get(child));
    children.set(parent, list);
  }
  const packages = report.packages.filter((item) => item.name.toLowerCase().includes(query.toLowerCase()));
  return (
    <>
      <label className="filter">Find a dependency<input type="search" value={query} onChange={(event) => {
        setQuery(event.target.value); setLimit(50);
      }} /></label>
      <p className="muted">{report.relationships.length} resolved dependency links</p>
      {!packages.length && <p className="empty">No matching dependencies.</p>}
      <div className="list">
        {packages.slice(0, limit).map((item) => <details className="finding" key={item.id}>
          <summary><span><strong>{item.name}</strong><small>{item.path}</small></span>
            <span>{item.version || "Unresolved"} · {item.direct ? "Direct" : "Transitive"} · {item.ecosystem}</span></summary>
          <div className="detail">
            <h4>Resolved child dependencies</h4>
            {children.has(item.id) ? <ul>{children.get(item.id).map((child) =>
              <li key={child.id}><button className="link-button" onClick={() => { setQuery(child.name); setLimit(50); }}>{child.name} {child.version}</button></li>)}</ul> : <p>No resolved child links in this scan.</p>}
          </div>
        </details>)}
      </div>
      {packages.length > limit && <button className="secondary more" onClick={() => setLimit(limit + 50)}>Show more dependencies</button>}
    </>
  );
}

function ImpactGraph({ project, report }) {
  const findings = report.findings;
  const [selected, setSelected] = useState(0);
  if (!findings.length) return <p className="empty">No findings are available to trace.</p>;
  const item = findings[selected];
  const packages = new Map(report.packages.map((value) => [value.id, value]));
  const parents = new Map();
  for (const [parent, child] of report.relationships) {
    const values = parents.get(child) || [];
    values.push(parent);
    parents.set(child, values);
  }
  const visited = new Set();
  const queue = item.dependency ? [[item.dependency, []]] : [];
  let chain = [];
  while (queue.length) {
    const [id, trail] = queue.shift();
    if (visited.has(id) || !packages.has(id)) continue;
    visited.add(id);
    const current = [packages.get(id), ...trail];
    if (!chain.length) chain = current;
    if (packages.get(id).direct) { chain = current; break; }
    queue.push(...(parents.get(id) || []).map((parent) => [parent, current]));
  }
  const nodes = [
    ["Application", project.name],
    ...chain.map((value) => [value.direct ? "Direct dependency" : "Transitive dependency", value.name + " " + (value.version || "")]),
    ["Finding", item.title],
    ["Affected file", item.path],
    ["Potential impact", item.impact],
  ];
  return (
    <>
      <label className="filter">Finding<select value={selected} onChange={(event) => setSelected(Number(event.target.value))}>
        {findings.map((value, index) => <option key={index} value={index}>{value.title} · {value.path}</option>)}
      </select></label>
      <p className="muted">This graph shows static relationships and potential impact.</p>
      <ol className="graph">{nodes.map(([label, text], index) => <li key={index}><small>{label}</small><strong>{text}</strong></li>)}</ol>
    </>
  );
}

function Report({ scanId, project, data }) {
  const [tab, setTab] = useState("Findings");
  const report = data.report;
  const unscored = report && !report.findings.length && ["skipped", "unavailable"].includes(report.advisory_status);
  const pending = data.status === "pending" || data.status === "running";
  return (
    <section className="report" aria-labelledby="report-title">
      <div className="spread"><h2 id="report-title">Scan #{scanId}</h2><Status value={data.status} /></div>
      {pending && <p role="status" className="empty">
        {data.status === "pending" ? "Waiting for a scanner worker." : "Analyzing repository files…"}
      </p>}
      {data.failure && <p role="alert" className="error">{data.failure}</p>}
      {report && <>
        {report.repository_url && <p className="muted">Scanned <a href={report.repository_url}
          target="_blank" rel="noreferrer">{report.repository_url}</a></p>}
        <div className="metrics">
          {[["Risk score", unscored ? "Not scored" : report.risk_score + "/100"], ["Findings", report.findings.length],
            ["Dependencies", report.packages.length], ["Text files", report.files]].map(([label, value]) =>
            <div key={label}><span>{label}</span><strong>{value}</strong></div>)}
        </div>
        {unscored && report.advisory_status === "skipped" &&
          <p className="coverage-note">The scan found no issues in its static checks and had no exact dependency versions to match against advisories.</p>}
        {['partial', 'unavailable'].includes(report.advisory_status) &&
          <p className='coverage-note'>Advisory coverage is incomplete. See Coverage for details.</p>}
        <div className="spread tools">
          <div className="tabs" aria-label="Report sections">
            {["Findings", "Dependencies", "Impact graph", "Coverage"].map((label) =>
              <button key={label} aria-pressed={label === tab} onClick={() => setTab(label)}>{label}</button>)}
          </div>
          <div className="downloads" aria-label="Download reports">
            {[["pdf","PDF"], ["json","JSON"], ["markdown","Markdown"]].map(([format, label]) =>
              <a key={format} href={API + "/scans/" + scanId + "/report/" + format}>{label}</a>)}
          </div>
        </div>
        {tab === "Findings" && <Findings findings={report.findings} />}
        {tab === "Dependencies" && <Dependencies report={report} />}
        {tab === "Impact graph" && <ImpactGraph report={report} project={project} />}
        {tab === "Coverage" && <div className="coverage">
          <p>OSV lookup <Status value={report.advisory_status} /></p>
          {!!report.platforms.length && <p>Ecosystems · {report.platforms.join(", ")}</p>}
          {!!report.notes.length && <ul>{report.notes.map((note, index) => <li key={index}>{note}</li>)}</ul>}
          <h3>Dependency manifests</h3>
          {report.manifests.length ? <ul>{report.manifests.map((path) => <li key={path}>{path}</li>)}</ul>
            : <p>No supported dependency manifests were found.</p>}
        </div>}
      </>}
    </section>
  );
}

export default function Dashboard() {
  const [auth, setAuth] = useState(null);
  const [projects, setProjects] = useState([]);
  const [project, setProject] = useState(null);
  const [scans, setScans] = useState([]);
  const [scanId, setScanId] = useState(null);
  const [analysis, setAnalysis] = useState(null);
  const [modal, setModal] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  function fail(failure) {
    if (failure.status === 401) {
      setAuth({ required: true, username: null });
      setProjects([]); setProject(null); setScans([]); setScanId(null); setAnalysis(null); setModal("");
    } else setError(failure.message);
  }

  useEffect(() => {
    request("/auth/session").then(setAuth).catch(fail);
  }, []);

  useEffect(() => {
    if (!auth || (auth.required && !auth.username)) return;
    let active = true;
    request("/projects").then((items) => {
      if (!active) return;
      setProjects(items);
      setProject(items[0] ?? null);
    }).catch((failure) => active && fail(failure));
    return () => { active = false; };
  }, [auth]);

  useEffect(() => {
    if (!project) return;
    let active = true;
    setLoading(true);
    request("/projects/" + project.id + "/scans").then((items) => {
      if (!active) return;
      setScans(items);
      setScanId(items[0]?.id ?? null);
    }).catch((failure) => active && fail(failure)).finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [project]);

  useEffect(() => {
    if (!scanId) return;
    let active = true;
    let timer;
    async function refresh() {
      try {
        const result = await request("/scans/" + scanId + "/analysis");
        if (!active) return;
        setAnalysis(result);
        setScans((items) => items.map((item) => item.id === scanId ? { ...item, status: result.status } : item));
        if (["pending", "running"].includes(result.status)) timer = setTimeout(refresh, 1000);
      } catch (failure) {
        if (!active) return;
        if (failure.status === 404) setAnalysis({ status: scans.find((item) => item.id === scanId)?.status, failure: failure.message });
        else fail(failure);
      }
    }
    refresh();
    return () => { active = false; clearTimeout(timer); };
  }, [scanId]);

  function chooseProject(item) {
    if (item.id === project?.id) return;
    setProject(item); setScans([]); setScanId(null); setAnalysis(null); setError("");
  }

  return (
    <>
      <header><div className="header-inner">
        <a href="/" className="brand"><span aria-hidden="true">S</span>SCA Sentinel</a>
        <div className="header-actions"><a href="/docs">API docs</a>
          {auth?.username && <button className="secondary" onClick={async () => {
            try { await request("/auth/logout", { method: "POST" }); }
            catch (failure) { fail(failure); return; }
            setAuth({ required: true, username: null });
            setProjects([]); setProject(null); setScans([]); setScanId(null); setAnalysis(null); setError("");
          }}>Sign out</button>}
        </div>
      </div></header>
      {error && <p role="alert" className="error page-error">{error}</p>}
      {!auth && !error && <p className="loading" role="status">Loading workspace…</p>}
      {auth?.required && !auth.username && <Account onAuth={setAuth} />}
      {auth && (!auth.required || auth.username) && <main>
        <aside className="sidebar" aria-label="Project navigation">
          <section className="panel projects-panel" aria-label="Projects">
          <div className="spread"><h2>Projects</h2><button className="secondary small" onClick={() => setModal("project")}>New project</button></div>
          <nav aria-label="Projects">
            {projects.map((item) => <button key={item.id} onClick={() => chooseProject(item)}
              aria-current={project?.id === item.id ? "true" : undefined}>{item.name}</button>)}
            {!projects.length && <p className="muted">No projects yet.</p>}
          </nav>
          </section>
          {project && <section className="panel history-panel" aria-label="Scan history">
            <h2>Scan history</h2>
            <div className="list history">
              {scans.map((item) => <button key={item.id} className="secondary scan" aria-pressed={scanId === item.id}
                onClick={() => { if (scanId !== item.id) { setScanId(item.id); setAnalysis(null); } }}>
                <span><strong>Scan #{item.id}</strong><small>{date.format(new Date(/(?:Z|[+-]\d{2}:\d{2})$/.test(item.created_at) ? item.created_at : item.created_at + "Z"))}</small></span>
                <Status value={item.status} />
              </button>)}
              {!scans.length && <p className="empty">{loading ? "Loading scans…" : "No scans yet."}</p>}
            </div>
          </section>}
        </aside>
        <section className="panel workspace" aria-label="Project report">
          <div className="spread workspace-heading">
            <div><h1>{project?.name || "Repository scans"}</h1>{project?.repository && <p className="muted">{project.repository}</p>}</div>
            {project && <button disabled={loading} onClick={() => setModal("scan")}>Scan repository</button>}
          </div>
          {project ? <>
            {analysis ? <Report key={scanId} scanId={scanId} project={project} data={analysis} />
              : <p className="empty" role="status">{loading || scanId ? "Loading report…" : "Run a scan to see findings and reports here."}</p>}
          </> : <p className="empty">Create a project to scan a repository and review its findings.</p>}
        </section>
      </main>}
      {modal === "project" && <ProjectDialog onClose={() => setModal("")} onSave={(item) => {
        setProjects((items) => [item, ...items]); chooseProject(item); setModal("");
      }} />}
      {modal === "scan" && <ScanDialog project={project} onClose={() => setModal("")} onSave={(item) => {
        setScans((items) => [item, ...items]); setScanId(item.id); setAnalysis({ status: item.status }); setModal("");
      }} />}
    </>
  );
}
