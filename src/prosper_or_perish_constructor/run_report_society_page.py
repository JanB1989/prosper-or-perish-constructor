"""The societal values page of the run report (`society.html`), drawn from `society/index.js`, `society/summary.js`
and `society/<n>.js` (run_report_society). Layout as the budget page: world, world regions, size classes and the
largest countries on the left, the save and the weighting on top; then the summary table, every value as a small
band chart over the run (median, 16-84 % and 2.5-97.5 % of the countries), one value large with the leading
countries, and the distribution at the chosen save. State lives in the URL hash.
"""

from __future__ import annotations

import html

from prosper_or_perish_constructor.run_report import ECHARTS_URL, PAGE_CSS
from prosper_or_perish_constructor.run_report_budget_page import BUDGET_CSS
from prosper_or_perish_constructor.run_report_data import LOADER_JS
from prosper_or_perish_constructor.run_report_goods_page import GOODS_CSS

SOCIETY_CSS = r"""
.svgrid{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(100%,300px),1fr));gap:12px;padding:4px 16px 14px}
.svcell{border:1px solid var(--line);border-radius:8px;padding:6px 8px;cursor:pointer;background:var(--card)}
.svcell:hover,.svcell.on{border-color:var(--accent)} .svcell .svname{font-size:12px;font-weight:600;display:flex;justify-content:space-between;gap:6px}
.svcell .svname span{color:var(--muted);font-weight:400} .svchart{height:150px}
td.arrow{font-size:15px;text-align:center}
"""

SOCIETY_JS = r"""
(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const dark = window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches;
  const INK = dark ? '#eceef0' : '#1d1d1b', MUTED = dark ? '#a0a6b0' : '#6b6b67', BAND = dark ? '#6da7ec' : '#2a78d6';
  const num = v => (v == null || !isFinite(v)) ? '–' : (Math.abs(v) >= 10 ? v.toFixed(0) : v.toFixed(1));
  const people = v => { if (v == null) return '–'; const p = v * 1000; return p >= 1e6 ? (p / 1e6).toFixed(1) + 'M' : p >= 1e3 ? (p / 1e3).toFixed(0) + 'k' : p.toFixed(0); };
  let IX = null, SUM = null;
  const SAVES = new Map(), charts = {};
  const S = {k: 0, s: 0, w: 'w', v: 0};
  const scopeIndex = new Map();
  const scope = i => IX.scopes[i] || {name: '?'};
  const isCountry = i => scope(i).kind === 'country';
  function loadSave(i) { if (!SAVES.has(i)) SAVES.set(i, loadData(IX.saves[i].file).catch(() => ({rows: []}))); return SAVES.get(i); }
  const saveTime = i => { const d = String(IX.saves[i].date || IX.saves[i].label).split('.').map(Number); return Date.UTC(d[0], (d[1] || 1) - 1, d[2] || 1); };
  const yearOf = i => Number(String(IX.saves[i].label).slice(0, 4));

  function chart(id) {
    const el = document.getElementById(id);
    if (!charts[id] || charts[id].getDom() !== el) {
      if (charts[id]) charts[id].dispose();
      charts[id] = echarts.init(el, dark ? 'dark' : null);
      new ResizeObserver(() => charts[id].resize()).observe(el);
    }
    return charts[id];
  }
  // the quantiles of a value in a scope (a country: the world's band)
  const bandOf = (k, key) => { const E = SUM[String(isCountry(k) ? 0 : k)] || {}; return ((E[key] || {})[S.w]) || null; };
  const ownOf = (k, key) => (((SUM[String(k)] || {})[key] || {}).own) || null;

  const UNIT = {pct: v => num(v) + '%', months: v => num(v) + ' mo', num};
  const fmtOf = meta => UNIT[meta.unit] || num;
  const titleOf = meta => meta.block === 'values' ? `${meta.left} vs ${meta.right}` : meta.name;
  function band(id, key, opts = {}) {
    const el = chart(id);
    const xs = IX.saves.map((s, i) => saveTime(i));
    const Q = bandOf(S.k, key);
    const meta = IX.values.find(v => v.id === key) || {left: '', right: ''};
    const fmt = fmtOf(meta);
    if (!Q) { el.clear(); el.setOption({title: {text: 'Too few countries', left: 'center', top: 'middle', textStyle: {color: MUTED, fontSize: 12, fontWeight: 'normal'}}}, true); return; }
    if (meta.kind === 'mean') {
      const own = isCountry(S.k) ? ownOf(S.k, key) : null;
      el.setOption({
        backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: v => fmt(v)},
        legend: opts.small ? {show: false} : {top: 0, left: 0, textStyle: {color: INK}},
        grid: opts.small ? {left: 4, right: 8, top: 6, bottom: 18, containLabel: true} : {left: 8, right: 16, top: 40, bottom: 30, containLabel: true},
        xAxis: {type: 'time', min: xs[0], max: xs[xs.length - 1], axisLabel: {formatter: v => String(new Date(v).getUTCFullYear()), hideOverlap: true, fontSize: opts.small ? 9 : 12}},
        yAxis: {type: 'value', min: meta.min, max: meta.max, axisLabel: {fontSize: opts.small ? 9 : 11, formatter: v => fmt(v)}},
        series: [{type: 'line', name: S.w === 'w' ? 'Share, weighted by people' : 'Share of countries', showSymbol: false, color: INK, lineStyle: {width: 2},
          areaStyle: {color: BAND, opacity: 0.2}, data: (Q.mean || []).map((v, j) => [xs[j], v]),
          markLine: {silent: true, symbol: 'none', label: {show: false}, lineStyle: {color: MUTED, type: 'dashed', width: 1}, data: [{xAxis: xs[S.s]}]}},
          ...(own ? [{type: 'line', name: scope(S.k).name, showSymbol: false, color: '#e34948', data: own.map((v, j) => [xs[j], v])}] : [])],
      }, true);
      return;
    }
    const diff = (a, b) => a.map((v, j) => (v == null || b[j] == null) ? null : b[j] - v);
    const hidden = {type: 'line', showSymbol: false, silent: true, lineStyle: {opacity: 0}, stackStrategy: 'all', tooltip: {show: false}};
    const series = [
      {...hidden, name: '2.5-97.5 %', stack: 'outer', data: Q.q025.map((v, j) => [xs[j], v])},
      {...hidden, name: '2.5-97.5 %', stack: 'outer', color: BAND, areaStyle: {color: BAND, opacity: 0.16}, data: diff(Q.q025, Q.q975).map((v, j) => [xs[j], v])},
      {...hidden, name: '16-84 %', stack: 'inner', data: Q.q16.map((v, j) => [xs[j], v])},
      {...hidden, name: '16-84 %', stack: 'inner', color: BAND, areaStyle: {color: BAND, opacity: 0.38}, data: diff(Q.q16, Q.q84).map((v, j) => [xs[j], v])},
      {type: 'line', name: isCountry(S.k) ? 'World median' : 'Median', showSymbol: false, color: INK, lineStyle: {width: opts.small ? 1.6 : 2.5}, data: Q.q50.map((v, j) => [xs[j], v]),
        markLine: {silent: true, symbol: 'none', label: {show: false}, lineStyle: {color: MUTED, type: 'dashed', width: 1}, data: [{yAxis: 0}, {xAxis: xs[S.s]}]}},
    ];
    const own = isCountry(S.k) ? ownOf(S.k, key) : null;
    if (own) series.push({type: 'line', name: scope(S.k).name, showSymbol: false, color: '#e34948', lineStyle: {width: 2.5}, data: own.map((v, j) => [xs[j], v])});
    for (const [name, values, color] of opts.extra || []) series.push({type: 'line', name, showSymbol: false, color, lineStyle: {width: 1.4}, data: values.map((v, j) => [xs[j], v])});
    const tip = ps => {
      const j = ps[0] ? ps[0].dataIndex : 0;
      let h = `<b>${esc(IX.saves[j].label)}</b><br>median ${fmt(Q.q50[j])} · 16-84 %: ${fmt(Q.q16[j])} to ${fmt(Q.q84[j])} · 2.5-97.5 %: ${fmt(Q.q025[j])} to ${fmt(Q.q975[j])}`;
      for (const p of ps) if (p.seriesIndex >= 5 && p.value && p.value[1] != null) h += `<br>${esc(p.seriesName)}: ${fmt(p.value[1])}`;
      return h;
    };
    const slider = meta.block === 'values';
    // an open-ended measure: the axis ends at the 97.5 % band's highest point (a few huge treasuries flatten the rest)
    const top = meta.max != null ? meta.max : Math.max(...Q.q975.filter(v => v != null), ...(own || []).filter(v => v != null), 1);
    const yAxis = slider
      ? {type: 'value', min: -100, max: 100, interval: opts.small ? 100 : 50, axisLabel: {fontSize: opts.small ? 9 : 11, formatter: v => v === -100 ? meta.left : v === 100 ? meta.right : String(v)}}
      : {type: 'value', min: meta.min != null ? meta.min : undefined, max: meta.max != null ? meta.max : Math.ceil(top), scale: meta.min == null,
         axisLabel: {fontSize: opts.small ? 9 : 11, formatter: v => fmt(v)}};
    el.setOption({
      backgroundColor: 'transparent', animation: false,
      tooltip: {trigger: 'axis', confine: true, formatter: tip},
      legend: opts.small ? {show: false} : {type: 'scroll', top: 0, left: 0, right: 0, textStyle: {color: INK}},
      grid: opts.small ? {left: 4, right: 8, top: 6, bottom: 18, containLabel: true} : {left: 8, right: 16, top: 40, bottom: 30, containLabel: true},
      xAxis: {type: 'time', min: xs[0], max: xs[xs.length - 1], axisLabel: {formatter: v => String(new Date(v).getUTCFullYear()), hideOverlap: true, fontSize: opts.small ? 9 : 12}},
      yAxis, series,
    }, true);
  }

  // ---------------------------------------------------------------- the grid, the large chart, the histogram, the table
  function grid() {
    const cell = (v, i) => `<div class="svcell${i === S.v ? ' on' : ''}" data-v="${i}"><div class=svname>${v.block === 'values' ? `${esc(v.left)} <span>vs</span> ${esc(v.right)}` : esc(v.name)}</div><div id="sv-${i}" class=svchart></div></div>`;
    for (const [id, block] of [['#grid', 'values'], ['#grid2', 'realm']])
      $(id).innerHTML = IX.values.map((v, i) => v.block === block ? cell(v, i) : '').join('');
    IX.values.forEach((v, i) => band('sv-' + i, v.id, {small: true}));
  }
  async function big() {
    const v = IX.values[S.v];
    $('#bigtitle').textContent = titleOf(v);
    const D = await loadSave(S.s);
    const extra = [];
    if (!isCountry(S.k)) {
      const sc = scope(S.k);
      const regionIdx = sc.kind === 'region' ? S.k : null, sizeIdx = sc.kind === 'size' ? S.k : null;
      const rows = D.rows.filter(r => r[0] >= 0 && (regionIdx == null || r[2] === regionIdx) && (sizeIdx == null || r[3] === sizeIdx)).sort((a, b) => b[1] - a[1]).slice(0, 6);
      const colours = ['#e34948', '#eda100', '#1baf7a', '#e87ba4', '#4a3aa7', '#008300'];
      rows.forEach((r, j) => { const own = ownOf(r[0], v.id); if (own) extra.push([scope(r[0]).name, own, colours[j]]); });
    }
    band('big', v.id, {extra});
  }
  async function hist() {
    const v = IX.values[S.v];
    const D = await loadSave(S.s);
    const sc = scope(S.k);
    const col = 4 + IX.values.indexOf(v);
    const rows = D.rows.filter(r => sc.kind === 'region' ? r[2] === S.k : sc.kind === 'size' ? r[3] === S.k : true).filter(r => r[col] != null);
    // the slider in steps of ten; another measure from its axis minimum to its 97.5 % point (or axis maximum)
    const sorted = rows.map(r => r[col]).sort((a, b) => a - b);
    const lo = v.block === 'values' ? -100 : v.min != null ? v.min : (sorted[0] || 0);
    const hi = v.block === 'values' ? 100 : v.max != null ? v.max : (sorted[Math.floor(sorted.length * 0.975)] || lo + 1);
    const step = (hi - lo) / 20 || 1, fmt = fmtOf(v);
    const bin = x => Math.max(0, Math.min(19, Math.floor((x - lo) / step)));
    const bins = Array.from({length: 20}, (_, b) => lo + b * step);
    const totals = bins.map(() => 0);
    for (const r of rows) totals[bin(r[col])] += S.w === 'w' ? r[1] : 1;
    const all = totals.reduce((a, b) => a + b, 0) || 1;
    const own = isCountry(S.k) ? (D.rows.find(r => r[0] === S.k) || [])[col] : null;
    const el = chart('hist');
    const edge = (x, i) => v.block === 'values' ? (i === 0 ? v.left : i === 19 ? v.right : '') : (i % 4 === 0 ? fmt(bins[i]) : '');
    el.setOption({
      backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: x => (x * 100).toFixed(1) + '%'},
      grid: {left: 8, right: 16, top: 16, bottom: 30, containLabel: true},
      xAxis: {type: 'category', data: bins.map(b => `${fmt(b)} to ${fmt(b + step)}`), axisLabel: {formatter: edge, interval: 0}},
      yAxis: {type: 'value', axisLabel: {formatter: x => (x * 100).toFixed(0) + '%'}},
      series: [{type: 'bar', name: S.w === 'w' ? 'Share of people' : 'Share of countries', color: BAND, data: totals.map(t => t / all),
        markLine: own == null ? undefined : {silent: true, symbol: 'none', label: {formatter: scope(S.k).name}, lineStyle: {color: '#e34948', width: 2},
          data: [{xAxis: bin(own)}]}}],
    }, true);
    $('#histtitle').textContent = `Distribution at the chosen save: ${titleOf(v)}`;
    $('#histnote').textContent = `${rows.length} countries with the value in ${IX.saves[S.s].label}${isCountry(S.k) ? ' (the world; the red line is ' + scope(S.k).name + ')' : ''}.`;
  }
  function nearest(year) { let best = 0; IX.saves.forEach((s, i) => { if (Math.abs(yearOf(i) - year) < Math.abs(yearOf(best) - year)) best = i; }); return best; }
  function table() {
    const points = [0, nearest(1500), nearest(1650), IX.saves.length - 1];
    const span = (yearOf(points[3]) - yearOf(points[0])) / 100 || 1;
    const head = `<table class=gt><thead><tr><th>Value</th>${points.map(i => `<th class=num title="median (16 % to 84 %)">${esc(IX.saves[i].label)}</th>`).join('')}<th class=num title="median, points per century">Drift</th><th></th></tr></thead><tbody>`;
    const row = (v, vi) => {
      const Q = bandOf(S.k, v.id), own = isCountry(S.k) ? ownOf(S.k, v.id) : null, fmt = fmtOf(v);
      const at = i => own ? fmt(own[i]) : !Q ? '–' : v.kind === 'mean' ? fmt(Q.mean[i])
        : `${fmt(Q.q50[i])} <span class=muted>(${fmt(Q.q16[i])} to ${fmt(Q.q84[i])})</span>`;
      const line = own || (Q ? (v.kind === 'mean' ? Q.mean : Q.q50) : null);
      const drift = line && line[points[0]] != null && line[points[3]] != null ? (line[points[3]] - line[points[0]]) / span : null;
      const still = drift == null || Math.abs(drift) < (v.block === 'values' ? 1 : 0.01 * Math.max(1, Math.abs(line[points[0]] || 0)));
      const arrow = still ? '·' : v.block === 'values' ? (drift < 0 ? `← ${esc(v.left)}` : `${esc(v.right)} →`) : (drift < 0 ? '↓' : '↑');
      return `<tr class="grp flat" data-v="${vi}"><td class=lead>${esc(titleOf(v))}</td>${points.map(i => `<td class=num>${at(i)}</td>`).join('')}<td class=num>${drift == null ? '–' : (drift > 0 ? '+' : '') + num(drift)}</td><td class=arrow>${arrow}</td></tr>`;
    };
    const block = (name, b) => `<tr class=sum><td colspan=${points.length + 3}>${name}</td></tr>` + IX.values.map((v, vi) => v.block === b ? row(v, vi) : '').join('');
    return head + block('Societal values', 'values') + block('State of the realms', 'realm') + '</tbody></table>';
  }
  function buildList(D) {
    const q = $('#search').value.trim().toLowerCase();
    const item = i => { const s = scope(i); if (q && !s.name.toLowerCase().includes(q)) return '';
      return `<a href="#" data-k="${i}" class="${i === S.k ? 'on' : ''}">${s.color ? `<i style="background:${s.color}"></i>` : ''}<span>${esc(s.name)}</span></a>`; };
    const of = kind => IX.scopes.map((s, i) => i).filter(i => IX.scopes[i].kind === kind);
    $('#scopelist').innerHTML = item(0) + '<h4>World regions</h4>' + of('region').map(item).join('') + '<h4>Countries by size</h4>' + of('size').map(item).join('') +
      '<h4>Largest countries of this save</h4>' + (IX.saves[S.s].top || []).map(item).join('');
  }
  function writeHash() { const h = `#k=${encodeURIComponent(scope(S.k).id)}&s=${S.s}&w=${S.w}&v=${S.v}`; if (location.hash !== h) history.replaceState(null, '', h); }
  function readHash() {
    const p = new URLSearchParams(location.hash.slice(1));
    if (p.has('k') && scopeIndex.has(p.get('k'))) S.k = scopeIndex.get(p.get('k'));
    if (p.has('s')) { const s = Number(p.get('s')); if (s >= 0 && s < IX.saves.length) S.s = s; }
    if (['w', 'n'].includes(p.get('w'))) S.w = p.get('w');
    if (p.has('v')) { const v = Number(p.get('v')); if (v >= 0 && v < IX.values.length) S.v = v; }
  }
  async function render() {
    writeHash();
    $('#save').value = String(S.s);
    document.querySelectorAll('#weight button').forEach(b => b.classList.toggle('on', b.dataset.w === S.w));
    buildList();
    document.title = `${scope(S.k).name} · Societal values · ${IX.run}`;
    $('#head').innerHTML = `<div class=ghead><div><h1>${esc(scope(S.k).name)}</h1><div class=muted>Societal values · ${S.w === 'w' ? 'countries weighted by their people' : 'every country counts once'} · save ${esc(IX.saves[S.s].label)}${isCountry(S.k) ? ' · its own line against the world' : ''}</div></div></div>`;
    $('#table').innerHTML = table();
    grid();
    await big();
    await hist();
  }
  async function init() {
    try { IX = await loadData('society/index.js'); SUM = await loadData('society/summary.js'); }
    catch (err) { $('#head').innerHTML = '<div class=empty>The societal values data did not load. Open the page from the published site or over a local web server.</div>'; return; }
    IX.scopes.forEach((s, i) => scopeIndex.set(s.id, i));
    S.s = IX.saves.length - 1;
    readHash();
    $('#runname').textContent = `${IX.run} · ${IX.years[0]}–${IX.years[1]}`;
    $('#save').innerHTML = IX.saves.map((s, i) => `<option value="${i}">${esc(s.label)}</option>`).join('');
    $('#save').addEventListener('change', e => { S.s = Number(e.target.value); render(); });
    $('#prev').addEventListener('click', () => { if (S.s > 0) { S.s--; render(); } });
    $('#next').addEventListener('click', () => { if (S.s < IX.saves.length - 1) { S.s++; render(); } });
    document.querySelectorAll('#weight button').forEach(b => b.addEventListener('click', () => { S.w = b.dataset.w; render(); }));
    $('#search').addEventListener('input', () => buildList());
    document.addEventListener('click', e => {
      const a = e.target.closest('.klist a[data-k]');
      if (a) { e.preventDefault(); S.k = Number(a.dataset.k); render(); window.scrollTo({top: 0}); return; }
      const cell = e.target.closest('[data-v]');
      if (cell) { S.v = Number(cell.dataset.v); render(); document.getElementById('bigcard').scrollIntoView({behavior: 'smooth', block: 'start'}); }
    });
    window.addEventListener('hashchange', () => { readHash(); render(); });
    render();
  }
  init();
})();
"""


def society_page_html(run_name: str, years: tuple[int, int]) -> str:
    esc = html.escape
    title = f"Societal values · {esc(run_name)} · {years[0]}–{years[1]} · Prosper or Perish"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}{GOODS_CSS}{BUDGET_CSS}{SOCIETY_CSS}</style></head><body>
<div class=app>
<aside class=side>
  <a class=back href="index.html">← Run report</a>
  <div class=run id=runname></div>
  <input id=search type=search placeholder="Find a region or country" aria-label="Find a region or country" autocomplete=off>
  <div class=klist id=scopelist role=navigation></div>
</aside>
<div class=main>
  <div class=bar>
    <label>Save <button id=prev type=button title="Previous save">‹</button><select id=save></select><button id=next type=button title="Next save">›</button></label>
    <label>Countries <span class=seg id=weight><button type=button data-w=w>Weighted by people</button><button type=button data-w=n>Each counts once</button></span></label>
  </div>
  <section id=head></section>
  <section class=card><header><h3>Where the values sit and how they drift</h3></header><div class=table-wrap id=table></div>
    <p class=caption>Each value runs from its left pole (-100) to its right pole (+100), as the game's slider. Per save: the median of the
    countries and, in brackets, the range holding the middle 68 % (16 % to 84 %, about one sigma). Drift: the median's change per century
    from the first to the last save; the arrow points to the pole it moves to. A country: its own value. Land owners only. Click a row
    to open the value large.</p></section>
  <section class=card><header><h3>Societal values over the run</h3></header><div id=grid class=svgrid></div>
    <p class=caption>Line: the median; dark band: 16 % to 84 % of the countries (about one sigma); light band: 2.5 % to 97.5 % (about two
    sigma); dashed: the zero line and the chosen save. A scope with fewer than three countries holding a value shows none. Click a chart to open it large.</p></section>
  <section class=card><header><h3>State of the realms</h3></header><div id=grid2 class=svgrid></div>
    <p class=caption>The same bands for the countries' state: stability, prestige and government power (the government's own power:
    legitimacy and its kin), the political and religious influence they gain a month (the stocks sit at their caps, so the monthly
    balance says more), war exhaustion (none counts 0), control (each country's people-weighted mean over its locations, and the share of
    its people under 25 % and over 75 % control), treasury and debt in months of income (never gold), the share of countries spending
    more than they earn (one line, not a band) and the literacy of all its people. Open-ended axes end at the 97.5 % line.</p></section>
  <section class=card id=bigcard><header><h3 id=bigtitle>Value</h3></header><div id=big class=chart style="height:440px"></div>
    <p class=caption>The same bands, with the largest countries of the scope at the chosen save as lines of their own (a country: its line against the world's bands).</p></section>
  <section class=card><header><h3 id=histtitle>Distribution at the chosen save</h3></header><div id=hist class=chart style="height:300px"></div>
    <p class=caption><span id=histnote></span> Twenty bars along the slider (or the measure's range); the share of the scope's people or countries in each.</p></section>
</div>
</div>
<script src="{ECHARTS_URL}"></script>
<script>{LOADER_JS}{SOCIETY_JS}</script>
</body></html>
"""
