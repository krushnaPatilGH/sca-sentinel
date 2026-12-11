const byId = id => document.getElementById(id);
let report = null;

const SAMPLES = [
  {file: 'legacy-express-api.package.json', as: 'package.json', name: 'Legacy Express API',
   desc: 'A 2021-era Node backend: express, axios, jsonwebtoken, lodash, all pinned to old releases.', expect: ['Held', 'red']},
  {file: 'django-storefront.requirements.txt', as: 'requirements.txt', name: 'Django storefront',
   desc: 'Python shop on Django 3.2 with Pillow and urllib3 versions that have since been patched many times.', expect: ['Held', 'red']},
  {file: 'polyglot-monorepo.zip', as: 'polyglot-monorepo.zip', name: 'Polyglot monorepo',
   desc: 'ZIP with a React lockfile, a Flask API and a node_modules folder that must be ignored. A few lines are unpinned.', expect: ['Partial', 'amber']},
  {file: 'tidy-utility.package.json', as: 'package.json', name: 'Tidy utility',
   desc: 'A small library with current, exactly pinned dependencies. Should come back clean.', expect: ['Cleared', 'green']},
  {file: 'loose-pins.requirements.txt', as: 'requirements.txt', name: 'Loose pins',
   desc: 'Only version ranges. Shows that nothing checked does not mean nothing found.', expect: ['Incomplete', 'amber']},
];

function el(tag, props = {}, ...children) {
  const node = Object.assign(document.createElement(tag), props);
  node.append(...children);
  return node;
}

function showPicked(name) {
  byId('picked').replaceChildren(name ? el('b', {textContent: name}) : 'no file loaded');
}

function renderRows() {
  const query = byId('search').value.toLowerCase();
  const filter = byId('filter').value;
  const dependencies = report.dependencies.filter(dep =>
    `${dep.name} ${dep.source}`.toLowerCase().includes(query) &&
    (filter === 'all' || (filter === 'affected' ? dep.vulnerabilities.length > 0 : !dep.vulnerabilities.length)));
  byId('rows').replaceChildren();
  for (const dep of dependencies) {
    const hit = dep.vulnerabilities.length > 0;
    const tr = el('tr', {className: hit ? 'hit' : ''});
    tr.append(el('td', {textContent: dep.name}), el('td', {textContent: dep.version}),
      el('td', {textContent: dep.ecosystem}), el('td', {className: 'src', textContent: dep.source}));
    const td = el('td', {}, el('span', {className: hit ? 'badge bad' : 'badge',
      textContent: hit ? `${dep.vulnerabilities.length} advisor${dep.vulnerabilities.length === 1 ? 'y' : 'ies'}` : 'No known matches'}));
    if (hit) td.append(el('div', {className: 'ids'}, ...dep.vulnerabilities.map(v =>
      el('a', {href: v.url, target: '_blank', rel: 'noopener noreferrer', textContent: v.id}))));
    tr.append(td);
    byId('rows').append(tr);
  }
  byId('visibleCount').textContent = `Showing ${dependencies.length} of ${report.dependencies.length} packages. Downloads include the full report.`;
}

function renderVerdict(s) {
  let stamp, tone, title, text;
  if (s.coverage === 'none') {
    [stamp, tone, title] = ['Incomplete', 'amber', 'Nothing could be checked'];
    text = 'No entry had an exact version, so no advisories were looked up. Pin versions or include a lockfile and run it again.';
  } else if (s.affected) {
    [stamp, tone, title] = ['Held', 'red', `${s.affected} of ${s.dependencies} packages flagged`];
    text = `${s.unique_advisories} distinct advisories matched. Affected rows are marked below. Each ID links to the OSV record with fixed versions.`;
  } else {
    [stamp, tone, title] = ['Cleared', 'green', `${s.dependencies} packages, no known advisories`];
    text = 'None of the checked versions matched a published advisory today. New advisories appear over time, so scan again later.';
  }
  if (s.coverage === 'partial') text += ` ${s.skipped} entries could not be checked (see the warning).`;
  const node = byId('stamp');
  node.className = 'stamp ' + tone; node.textContent = stamp;
  node.style.animation = 'none'; void node.offsetWidth; node.style.animation = '';  // replay the stamp
  byId('verdictTitle').textContent = title;
  byId('verdictText').textContent = text;
  byId('affectedBox').className = s.affected ? 'hot' : '';
  byId('vulnsBox').className = s.vulnerabilities ? 'hot' : '';
}

// Quote every cell and neutralize spreadsheet formulas from uploaded text.
function csvCell(value) {
  let text = String(value);
  if (/^[\s]*[=+@-]|^[\t\r\n]/.test(text)) text = "'" + text;
  return '"' + text.replaceAll('"', '""') + '"';
}

function download(format) {
  if (!report) return;
  const columns = ['Package', 'Version', 'Ecosystem', 'Source', 'Advisories', 'Coverage', 'Generated at', 'Warnings'];
  const rows = report.dependencies.map(dep => [dep.name, dep.version, dep.ecosystem, dep.source,
    dep.vulnerabilities.map(v => v.id).join('; '), report.summary.coverage, report.generated_at, report.warnings.join('; ')]);
  // Preserve coverage warnings even when the report has no checked dependencies.
  if (!rows.length) rows.push(['', '', '', '', '', report.summary.coverage, report.generated_at, report.warnings.join('; ')]);
  const content = format === 'json' ? JSON.stringify(report, null, 2) : [columns, ...rows].map(row => row.map(csvCell).join(',')).join('\r\n');
  const url = URL.createObjectURL(new Blob([content], {type: format === 'json' ? 'application/json' : 'text/csv;charset=utf-8'}));
  const a = document.createElement('a'); a.href = url; a.download = `sca-sentinel-report.${format}`;
  document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function scan(body) {
  report = null;
  byId('results').style.display = 'none';
  byId('status').className = 'busy'; byId('status').textContent = 'Scanning dependencies… querying OSV';
  byId('scanButton').disabled = true;
  try {
    const response = await fetch('/api/v1/analyze', {method: 'POST', body});
    const data = await response.json();
    if (!response.ok) throw new Error(typeof data.detail === 'string' ? data.detail : 'Scan failed. Check your upload.');
    report = data;
    const s = data.summary;
    for (const [id, value] of Object.entries({count: s.dependencies, affected: s.affected, vulns: s.vulnerabilities, unique: s.unique_advisories, skipped: s.skipped})) byId(id).textContent = value;
    byId('coverage').textContent = `Manifest coverage: ${s.coverage}. Unique advisories: ${s.unique_advisories}. Report: ${data.generated_at}`;
    byId('reportTime').textContent = new Date(data.generated_at).toLocaleString();
    byId('warnings').textContent = data.warnings.join(' ');
    byId('manifests').textContent = 'Analyzed: ' + data.manifests.join(', ');
    byId('search').value = ''; byId('filter').value = 'all';
    renderVerdict(s); renderRows();
    byId('results').style.display = 'block';
    byId('status').className = s.coverage === 'none' ? 'error' : 'success';
    byId('status').textContent = s.coverage === 'none' ? 'Scan finished without checking any versions.' : 'Scan complete. Report below.';
    byId('results').scrollIntoView({behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
  } catch (error) { byId('status').className = 'error'; byId('status').textContent = error.message; }
  finally { byId('scanButton').disabled = false; }
}

// Specimen drawer: fetch the bundled file, show it, and run it through the same upload path.
SAMPLES.forEach((sample, i) => {
  const card = el('button', {type: 'button', className: 'spec'},
    el('span', {className: 'no', textContent: `No. ${String(i + 1).padStart(2, '0')}`}),
    el('span', {className: 'name', textContent: sample.name}),
    el('span', {className: 'desc', textContent: sample.desc}),
    el('span', {className: 'file', textContent: sample.as}),
    el('span', {className: `expect ${sample.expect[1]}`, textContent: `expect: ${sample.expect[0]}`}));
  card.addEventListener('click', async () => {
    document.querySelectorAll('.spec').forEach(c => c.classList.toggle('active', c === card));
    const blob = await (await fetch(`/static/samples/${sample.file}`)).blob();
    const file = new File([blob], sample.as, {type: blob.type});
    const peek = byId('peek');
    peek.textContent = sample.file.endsWith('.zip')
      ? `${sample.as}\n├─ README.md\n├─ api/requirements.txt\n└─ web/\n   ├─ package.json\n   ├─ package-lock.json\n   └─ node_modules/ignored/package.json   (skipped)`
      : `── ${sample.as} ──\n${await blob.text()}`;
    peek.classList.add('show');
    try { const dt = new DataTransfer(); dt.items.add(file); byId('file').files = dt.files; } catch { /* older browsers: still scan */ }
    showPicked(`${sample.name} · ${sample.as}`);
    const body = new FormData(); body.append('file', file);
    scan(body);
  });
  byId('specimens').append(card);
});

const tray = byId('tray');
['dragenter', 'dragover'].forEach(t => tray.addEventListener(t, () => tray.classList.add('over')));
['dragleave', 'drop'].forEach(t => tray.addEventListener(t, () => tray.classList.remove('over')));
byId('file').addEventListener('change', () => {
  showPicked(byId('file').files[0]?.name);
  document.querySelectorAll('.spec').forEach(c => c.classList.remove('active'));
  byId('peek').classList.remove('show');
});
byId('search').addEventListener('input', () => report && renderRows());
byId('filter').addEventListener('change', () => report && renderRows());
byId('jsonExport').addEventListener('click', () => download('json'));
byId('csvExport').addEventListener('click', () => download('csv'));
byId('scanForm').addEventListener('submit', event => { event.preventDefault(); scan(new FormData(byId('scanForm'))); });
