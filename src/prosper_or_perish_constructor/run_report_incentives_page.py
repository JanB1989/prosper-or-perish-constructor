"""The incentives page of the run report (`incentives.html`), drawn from the data of run_report_incentives.

One scope at a time (all countries or a size class). What the countries chose: every source of a cut with the share of
countries holding it at four dates and over the run, town rights and industry promotions by type. What was built and
what the estates paid: payments by estate and building gold by group over the run, the table of the groups. What it
changed: the part of the building gold a group took where it had no cut, a small one, a large one; every source with the
gold the estates paid through it and its holders against the rest. The countries that built most.
"""

from __future__ import annotations

import html
import json
from datetime import datetime
from typing import Any

from prosper_or_perish_constructor.run_report import ECHARTS_URL, PAGE_CSS

INCENTIVES_CSS = r"""
.bar{display:flex;flex-wrap:wrap;gap:8px 16px;align-items:center;margin:18px 0 4px;font-size:13px;color:var(--muted)}
.views button i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px}
td .muted,td.muted{font-size:12px;color:var(--muted)}
td.src{font-weight:600;white-space:nowrap} td.src div.muted{white-space:normal;font-weight:400;max-width:46ch} td.who{white-space:nowrap} .tall{max-height:720px;overflow-y:auto} .tall thead th{position:sticky;top:0;background:var(--card)} td.cuts{min-width:220px;font-size:12px;color:var(--muted)}
.chipk{display:inline-block;padding:0 7px;border-radius:999px;background:var(--chip);font-size:11px;white-space:nowrap}
.est{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px;vertical-align:baseline}
svg.spark{display:block;width:120px;height:26px} svg.spark path{fill:none;stroke:var(--accent);stroke-width:1.5;vector-effect:non-scaling-stroke}
svg.spark line{stroke:var(--line);stroke-width:1;vector-effect:non-scaling-stroke}
.meter{display:inline-block;width:70px;height:8px;border-radius:4px;background:var(--chip);vertical-align:middle;margin-left:8px;overflow:hidden}
.meter i{display:block;height:100%;background:var(--accent)}
td.up{color:var(--pos);font-weight:600} td.down{color:var(--neg)}
.cols2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,520px),1fr));gap:0 16px}
"""

INCENTIVES_JS = r"""
(() => {
  'use strict';
  const D = JSON.parse(document.getElementById('inc-data').textContent);
  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const dark = window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches;
  const INK = dark ? '#eceef0' : '#1d1d1b', MUTED = dark ? '#a0a6b0' : '#6b6b67', LINE = dark ? '#2c3038' : '#e2e2de';
  const PALETTE = ['#2a78d6', '#e34948', '#eda100', '#1baf7a', '#e87ba4', '#4a3aa7', '#008300', '#a0522d', '#5fb8c4', '#eb6834', '#7d8b2a', '#c9a227', '#6b4c9a', '#9a9a96', '#b3b3ad'];
  const big = v => (v == null || !isFinite(v)) ? '–' : Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(Math.abs(v) >= 1e7 ? 0 : 1) + ' M' : Math.abs(v) >= 1e4 ? (v / 1e3).toFixed(0) + 'k' : Math.abs(v) >= 1e3 ? (v / 1e3).toFixed(1) + 'k' : v.toFixed(0);
  const pct = (v, d) => (v == null || !isFinite(v)) ? '–' : (100 * v).toFixed(d == null ? (Math.abs(v) < 0.1 ? 1 : 0) : d) + ' %';
  const sum = a => a.reduce((x, y) => x + y, 0);
  const KIND = {societal: 'Societal value', privilege: 'Privilege', law: 'Law', industry: 'Industry promotion', other: 'Other'};
  const GROUP = new Map(D.groups.map(g => [g.id, g])), ESTATE = new Map(D.estates.map(e => [e.id, e]));
  const YEARS = D.years, STEPS = YEARS.slice(1);
  const S = {scope: 'all', kind: 'all'};
  const MIN_GOLD = 5000;  // a ratio is shown only where the comparison rests on at least this much expected gold
  const charts = {};
  const dot = e => ESTATE.has(e) ? `<i class=est style="background:${ESTATE.get(e).color}"></i>` : '';
  const nearest = y => { let best = 0; YEARS.forEach((v, i) => { if (Math.abs(v - y) < Math.abs(YEARS[best] - y)) best = i; }); return best; };
  const MARKS = [0, nearest(1500), nearest(1700), YEARS.length - 1].filter((v, i, a) => a.indexOf(v) === i);

  function chart(id, option) {
    const el = document.getElementById(id);
    if (!el || !window.echarts) return;
    charts[id] = charts[id] || echarts.init(el, null, {renderer: 'canvas'});
    charts[id].setOption(Object.assign({backgroundColor: 'transparent', textStyle: {color: INK}, animation: false}, option), true);
  }
  const axis = extra => Object.assign({axisLine: {lineStyle: {color: LINE}}, axisLabel: {color: MUTED}, splitLine: {lineStyle: {color: LINE}}}, extra);
  function stacked(id, xs, lines, kind, fmt) {
    chart(id, {color: PALETTE, grid: {left: 56, right: 16, top: 16, bottom: 86},
      tooltip: {trigger: 'axis', confine: true, valueFormatter: v => fmt(v)},
      legend: {bottom: 0, type: 'scroll', textStyle: {color: MUTED}},
      xAxis: axis({type: 'category', data: xs, boundaryGap: kind === 'bar'}), yAxis: axis({type: 'value', axisLabel: {color: MUTED, formatter: v => fmt(v)}}),
      series: lines.map(l => Object.assign({name: l.name, type: kind, stack: 'a', data: l.data, symbol: 'none', lineStyle: {width: 1}, areaStyle: kind === 'line' ? {opacity: .75} : undefined},
        l.color ? {itemStyle: {color: l.color}} : {}))});
  }
  function spark(values) {
    const top = Math.max(0.05, ...values), n = values.length;
    const pts = values.map((v, i) => `${i ? 'L' : 'M'}${(i / (n - 1) * 120).toFixed(1)},${(24 - v / top * 22).toFixed(1)}`).join('');
    return `<svg class=spark viewBox="0 0 120 26" preserveAspectRatio="none"><line x1=0 y1=25 x2=120 y2=25></line><path d="${pts}"></path></svg>`;
  }
  const table = (id, head, rows) => { document.getElementById(id).innerHTML =
    `<table><thead><tr>${head.map(h => `<th${h[1] ? ' class=num' : ''}>${esc(h[0])}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table>`; };
  const cutsText = t => t.cuts.map(([g, c]) => `${esc((GROUP.get(g) || {name: g}).name)} ${(100 * c).toFixed(0)} %`).join(', ');
  const payers = t => [...new Set(t.cuts.map(([g]) => (GROUP.get(g) || {}).estate).filter(Boolean))];

  function tiles(A) {
    const gold = sum(A.total), paid = sum(D.estates.map(e => sum(A.estates[e.id].paid))), orders = sum(D.estates.map(e => sum(A.estates[e.id].orders)));
    const worth = sum(D.groups.map(g => A.groups[g.id] ? sum(A.groups[g.id].wanted) : 0));
    const t = (label, value, sub) => `<div class=tile><div class=label>${label}</div><div class=value>${value}</div><div class=sub>${sub}</div></div>`;
    $('#tiles').innerHTML = t('Buildings built', big(gold), `gold over the run, ${YEARS[0]} to ${YEARS[YEARS.length - 1]}`)
      + t('Estates paid', big(paid), `${pct(gold ? paid / gold : null, 1)} of that gold`)
      + t('Orders with an estate paying', big(orders), 'building levels ordered')
      + t('The cuts were worth', big(worth), `the estates had the gold for ${pct(worth ? paid / worth : null)} of it`)
      + D.estates.map(e => t(e.name, big(sum(A.estates[e.id].paid)), `${big(sum(A.estates[e.id].orders))} orders`)).join('');
  }

  function chosen(A) {
    const rows = D.tools.filter(t => S.kind === 'all' || t.kind === S.kind).map(t => ({t, x: A.tools[t.id]}))
      .sort((a, b) => b.x.share[b.x.share.length - 1] - a.x.share[a.x.share.length - 1]);
    table('sources', [['Source'], ['Kind'], ['Who pays'], ['Cheaper buildings'], ...MARKS.map(i => [String(YEARS[i]), 1]), ['Over the run'], ['How strongly, end', 1]],
      rows.map(({t, x}) => `<tr><td class=src>${esc(t.name)}${t.term ? ' <span title="Also raises the builder\'s score">▲</span>' : ''}</td>`
        + `<td><span class=chipk>${KIND[t.kind] || t.kind}</span></td><td class=who>${payers(t).map(e => dot(e) + esc(ESTATE.get(e).name)).join('<br>')}</td>`
        + `<td class=cuts>${cutsText(t)}</td>${MARKS.map(i => `<td class=num>${pct(x.share[i])}</td>`).join('')}<td>${spark(x.share)}</td>`
        + `<td class=num>${t.kind === 'societal' ? pct(x.strength[1]) : ''}</td></tr>`));
    for (const [id, key, word] of [['rights', 'rights', 'town rights'], ['promos', 'promotions', 'promotions']]) {
      const R = D[key][S.scope], lines = R.types.map(t => ({name: t.name, data: t.n}));
      if (sum(R.other)) lines.push({name: 'Other ' + word, data: R.other, color: '#b3b3ad'});
      stacked(id, YEARS, lines, 'line', v => String(Math.round(v)));
    }
  }

  function spent(A) {
    stacked('paid', STEPS, D.estates.map(e => ({name: e.name, data: A.estates[e.id].paid, color: e.color})), 'bar', big);
    const groups = D.groups.filter(g => A.groups[g.id]).map(g => ({g, x: A.groups[g.id], gold: sum(A.groups[g.id].gold)})).sort((a, b) => b.gold - a.gold);
    const top = groups.slice(0, 11), rest = groups.slice(11);
    const lines = top.map(o => ({name: o.g.name, data: o.x.gold}));
    if (rest.length) lines.push({name: 'All other groups', data: STEPS.map((_, i) => sum(rest.map(o => o.x.gold[i]))), color: '#b3b3ad'});
    stacked('built', STEPS, lines, 'line', big);
    const all = sum(A.total);
    table('groups', [['Buildings'], ['Who pays'], ['Built, gold', 1], ['Of all building', 1], ['Cuts held were worth', 1], ['Estates paid', 1], ['Of the gold built', 1]],
      groups.map(({g, x, gold}) => { const worth = sum(x.wanted), paid = sum(x.paid);
        return `<tr><td class=src>${esc(g.name)}${g.term ? ' <span title="Cuts here also raise the builder\'s score">▲</span>' : ''}</td><td class=who>${g.estate ? dot(g.estate) + esc(ESTATE.get(g.estate).name) : '<span class=muted>nobody</span>'}</td>`
          + `<td class=num>${big(gold)}</td><td class=num>${pct(all ? gold / all : null, 1)}<span class=meter><i style="width:${Math.min(100, all ? 250 * gold / all : 0).toFixed(0)}%"></i></span></td>`
          + `<td class=num>${g.estate ? big(worth) : ''}</td><td class=num>${g.estate ? big(paid) : ''}</td><td class=num>${g.estate ? pct(gold ? paid / gold : null, 1) : ''}</td></tr>`; }));
  }

  function changed(A) {
    const share = b => b[1] > 0 ? b[0] / b[1] : null;
    const cell = r => r == null ? '<td class=num>–</td>' : `<td class="num ${r >= 1.25 ? 'up' : r <= 0.8 ? 'down' : ''}">${r >= 10 ? 'over 10' : r.toFixed(2)}×</td>`;
    const groups = D.groups.filter(g => g.estate && A.groups[g.id]).map(g => ({g, b: A.groups[g.id].bands.map(share), gold: sum(A.groups[g.id].gold)})).sort((a, b) => b.gold - a.gold);
    const same = p => (p && p[1] >= MIN_GOLD) ? p[0] / p[1] : null;
    table('bands', [['Buildings'], ['No cut', 1], [`Cut under ${(100 * D.large).toFixed(0)} %`, 1], [`Cut of ${(100 * D.large).toFixed(0)} % or more`, 1], ['Small cut against none, same years', 1], ['Large cut against none, same years', 1]],
      groups.map(({g, b}) => { const x = A.groups[g.id].same;
        return `<tr><td class=src>${esc(g.name)}${g.term ? ' ▲' : ''}</td>${b.map(v => `<td class=num>${pct(v, 1)}</td>`).join('')}${cell(same(x[0]))}${cell(same(x[1]))}</tr>`; }));
    const tools = D.tools.map(t => ({t, x: A.tools[t.id]})).sort((a, b) => b.x.paid - a.x.paid);
    table('impact', [['Source'], ['Kind'], ['Estates paid through it', 1], ['Its buildings, holders', 1], ['Its buildings, the rest', 1], ['Holders against the rest, same years', 1], ['Country-steps held', 1]],
      tools.map(({t, x}) => { const h = share(x.holders), r = share(x.rest);
        return `<tr><td class=src>${esc(t.name)}${t.term ? ' ▲' : ''}<div class=muted>${cutsText(t)}</div></td><td><span class=chipk>${KIND[t.kind] || t.kind}</span></td>`
          + `<td class=num>${big(x.paid)}</td><td class=num>${pct(h, 1)}</td><td class=num>${pct(r, 1)}</td>${cell(x.holders[2] >= 30 ? same(x.same) : null)}<td class=num>${big(x.holders[2])}</td></tr>`; }));
    const top = tools.slice(0, 24).reverse();
    chart('toolbar', {grid: {left: 210, right: 60, top: 8, bottom: 24}, tooltip: {trigger: 'axis', confine: true, valueFormatter: big},
      xAxis: axis({type: 'value', axisLabel: {color: MUTED, formatter: big}}), yAxis: axis({type: 'category', data: top.map(o => o.t.name), axisLabel: {color: INK}}),
      series: [{type: 'bar', data: top.map(o => ({value: o.x.paid, itemStyle: {color: (ESTATE.get(payers(o.t)[0]) || {color: '#9a9a96'}).color}})), label: {show: true, position: 'right', color: MUTED, formatter: p => big(p.value)}}]});
  }

  function countries() {
    table('countries', [['Country'], ['Most locations held', 1], ['Built, gold', 1], ['Estates paid', 1], ['Of the gold built', 1]],
      D.topCountries.map(c => `<tr><td class=src>${esc(c.name)}</td><td class=num>${c.locations}</td><td class=num>${big(c.gold)}</td><td class=num>${big(c.paid)}</td><td class=num>${pct(c.gold ? c.paid / c.gold : null, 1)}</td></tr>`));
  }

  function render() {
    const A = D.data[S.scope];
    document.querySelectorAll('#scopes button').forEach(b => b.classList.toggle('active', b.dataset.s === S.scope));
    document.querySelectorAll('#kinds button').forEach(b => b.classList.toggle('active', b.dataset.k === S.kind));
    const n = A.countries;
    $('#scopenote').textContent = `${Math.round(n[0])} countries at the start, ${Math.round(n[n.length - 1])} at the end`;
    tiles(A); chosen(A); spent(A); changed(A);
  }
  $('#scopes').innerHTML = D.scopes.map(s => `<button type=button data-s="${s.id}">${esc(s.name)}</button>`).join('');
  $('#kinds').innerHTML = [['all', 'All'], ['privilege', 'Privileges'], ['societal', 'Societal values'], ['law', 'Laws'], ['industry', 'Industry promotions']]
    .map(([k, n]) => `<button type=button data-k="${k}">${n}</button>`).join('');
  $('#scopes').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { S.scope = b.dataset.s; render(); } });
  $('#kinds').addEventListener('click', e => { const b = e.target.closest('button'); if (b) { S.kind = b.dataset.k; render(); } });
  window.addEventListener('resize', () => Object.values(charts).forEach(c => c.resize()));
  countries();
  render();
})();
"""


def incentives_page_html(run_name: str, years: tuple[int, int], data: dict[str, Any]) -> str:
    esc = html.escape
    payload = json.dumps(data, separators=(",", ":"), allow_nan=False).replace("</", "<\\/")
    holder = f"{100 * data['holder']:.0f}"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Incentives · {esc(run_name)} · {years[0]}–{years[1]} · Prosper or Perish</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}{INCENTIVES_CSS}</style></head><body><main>
<p><a href="index.html">← Run report</a></p>
<h1>Incentives</h1>
<div class=muted>{esc(run_name)} · {years[0]}–{years[1]}</div>
<p class=lead style="margin-top:12px">A country's privileges, laws, societal values and industry promotions make groups of
buildings cheaper for the crown, and the estate behind the group pays the difference from its own gold. This page shows
what the countries chose, how much the estates paid and whether the countries built more of what was made cheaper.</p>
<div class=bar><span>Countries</span><span class=views id=scopes></span><span id=scopenote></span></div>
<div class=tiles id=tiles></div>

<h2>What the countries chose</h2>
<section class=card><header><h3>Sources of a cut</h3><span class=views id=kinds></span></header>
  <div class="table-wrap tall" id=sources></div>
  <p class=caption>The share of countries holding each source at four dates and over the run. A societal value counts as held
  as soon as the country stands on that side at all; "how strongly" is how far the countries stand there on average at the end
  (weighted by people, 100 % = everyone at the end of the scale), and its cut grows with that. The percentages after the
  buildings are the cut at full strength. ▲ = the cut also raises the builder's score for goods producers of that group.</p></section>
<div class=cols2>
<section class=card><header><h3>Town rights held</h3></header><div id=rights class=chart style="height:400px"></div>
  <p class=caption>Town rights standing at each save, by type. A town right gives no cut; a craft's charter or rights raise
  that craft's output in the town, which is what moves it up the builder's list there.</p></section>
<section class=card><header><h3>Industry promotions held</h3></header><div id=promos class=chart style="height:400px"></div>
  <p class=caption>Promotions standing at each save, by industry. Each one is a source in the table above.</p></section>
</div>

<h2>What was built and what the estates paid</h2>
<div class=cols2>
<section class=card><header><h3>Paid by the estates</h3></header><div id=paid class=chart style="height:340px"></div>
  <p class=caption>Gold per five years, from the counters the game keeps on every country for each estate.</p></section>
<section class=card><header><h3>Built, by kind of building</h3></header><div id=built class=chart style="height:340px"></div>
  <p class=caption>Gold of new building levels per five years at their price in the location, before any cut.</p></section>
</div>
<section class=card><header><h3>Every kind of building</h3></header><div class=table-wrap id=groups></div>
  <p class=caption>Built: the gold of every level added over the run. Cuts held were worth: that gold times the cut each country
  held for the group while it built. Estates paid: the counters' payments, split over an estate's groups in proportion to that
  worth, since the counters do not say which building a payment was for. Where an estate did not have the gold, the crown paid
  the full price. ▲ = cuts on this group also raise the builder's score.</p></section>

<h2>What it changed</h2>
<section class=card><header><h3>Did a cut pull building towards the group?</h3></header><div class=table-wrap id=bands></div>
  <p class=caption>The part of a country's building gold that went into the group, pooled over all countries and five-year steps
  in which the country held no cut for it, a small one, or a large one. The two ratios compare inside the same five years:
  what the countries with the cut put into the group against what they would have at the share of the countries without it
  in those years, summed over the run; above 1 the group took more of the building where it was cheaper. Still a comparison
  of countries inside one game: those holding a cut differ from the others in more than the cut.</p></section>
<section class=card><header><h3>Every source, largest first</h3></header><div id=toolbar class=chart style="height:560px"></div>
  <div class="table-wrap tall" id=impact></div>
  <p class=caption>Estates paid through it: each group's payments split over the sources by their part of the country's cut.
  Its buildings, holders: the part of the building gold of the countries holding the source (a societal value from {holder} %
  of its scale) that went into the groups it makes cheaper; the rest: the same for everyone else. Holders against the rest
  compares inside the same five years, as above, and is left out under 30 country-steps or where nearly every country holds
  the source.</p></section>

<h2>Who built most</h2>
<section class=card><div class=table-wrap id=countries></div>
  <p class=caption>The countries with the most building gold over the run, whatever the scope chosen above.</p></section>
<footer>Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by <code>ppc report</code>. Charts: Apache ECharts.</footer>
</main>
<script id=inc-data type="application/json">{payload}</script>
<script src="{ECHARTS_URL}"></script>
<script>{INCENTIVES_JS}</script>
</body></html>
"""
