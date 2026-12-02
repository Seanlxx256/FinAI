'use strict';
const byId = id => document.getElementById(id);
function element(tag, text) {
  const node = document.createElement(tag);
  node.textContent = text;
  return node;
}
function cells(parent, values) {
  const row = document.createElement('tr');
  for (const value of values) row.append(element('td', value));
  parent.append(row);
}
const fmt = n => n.toLocaleString('en-US');
const human = value => value.replaceAll('_', ' ');
const names = ['Rules alone', 'Rules + risk-routed AI', 'AI on every eligible document'];
const [, risk, full] = snapshot.routes;
const savings = 100 * (1 - risk.model_usage.reported_tokens / full.model_usage.reported_tokens);
for (const [value, caption] of [
  [risk.counts.correct_events + ' / ' + risk.counts.expected_events, 'Exact events on the fixed pilot'],
  [savings.toFixed(1) + '%', 'Fewer tokens than full eligible AI'],
  [snapshot.windows.filter(w => w.prior_discovery === 'source_gap').length, 'Issuer-windows with a source gap']
]) {
  const card = element('div', '');
  card.className = 'card';
  const num = element('strong', value);
  num.className = 'num';
  card.append(num, element('span', caption));
  byId('kpis').append(card);
}
snapshot.routes.forEach((r, i) => cells(byId('results'), [names[i], r.counts.correct_events + ' / ' + r.counts.expected_events, r.model_usage.reported_calls || 0, fmt(r.model_usage.reported_tokens || 0)]));
for (const button of document.querySelectorAll('nav button')) {
  button.onclick = () => {
    for (const page of document.querySelectorAll('main section')) page.hidden = page.id !== button.dataset.page;
    for (const b of document.querySelectorAll('nav button')) b.setAttribute('aria-pressed', String(b === button));
  };
}
for (const label of [...new Set(snapshot.documents.map(d => d.label))].sort()) byId('label').add(new Option(human(label), label));
function renderDocs() {
  const docs = snapshot.documents.filter(d => d.ticker.includes(byId('search').value.trim().toUpperCase()) && (!byId('label').value || d.label === byId('label').value));
  byId('doccount').textContent = docs.length + ' of ' + snapshot.documents.length + ' disclosures';
  byId('rows').replaceChildren();
  for (const d of docs) {
    const row = element('details', '');
    row.append(element('summary', [d.ticker, d.date, human(d.label)].join('  ·  ')),
      element('p', 'Expected events: ' + d.expected + '. Exact matches: ' + d.correct.map((n, i) => names[i] + ' ' + n).join(' / ')));
    for (const [i, event] of d.events.entries()) row.append(element('p', 'Risk-routed result ' + (i + 1) + ' · ' + Object.entries(event).map(([k, v]) => human(k) + ' ' + (v ?? 'unavailable')).join(' · ')));
    const link = element('a', 'Open original disclosure');
    link.href = d.url;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    row.append(link, element('p', 'Snapshot SHA-256'), element('code', d.digest));
    byId('rows').append(row);
  }
}
byId('search').oninput = byId('label').onchange = renderDocs;
renderDocs();
for (const item of snapshot.index) {
  const rows = snapshot.windows.filter(r => r.window.id === item.window);
  const {start, end} = rows[0].window;
  const title = start + ' – ' + end;
  byId('period').add(new Option(title, item.window));
  const card = element('div', '');
  card.className = 'card warn';
  card.append(element('h3', title), element('p', item.summary.discovery_outcomes.source_gap + ' of ' + rows.length + ' issuer-windows have source gaps.'), element('small', item.audit_entries + ' audit entries in the recorded run'));
  byId('windows').append(card);
}
function renderCoverage() {
  byId('gaps').replaceChildren();
  for (const w of snapshot.windows.filter(w => w.window.id === byId('period').value)) cells(byId('gaps'), [w.ticker, human(w.coverage), w.scope_gaps.map(human).join(' · ')]);
}
byId('period').onchange = renderCoverage;
renderCoverage();
for (const [path, hash] of Object.entries(snapshot.sources)) {
  byId('sources').append(element('p', path), element('code', hash));
}
