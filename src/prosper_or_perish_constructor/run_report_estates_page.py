"""The estates page of the run report (`estates.html`), drawn from `estates/index.js`, `estates/summary.js` and
`estates/<n>.js` (run_report_estates). Layout as the societal values page: world, world regions, size classes and the
largest countries on the left; save, weighting and estate on top; then the estate's measures as a table and as band
charts over the run (median, 16-84 % and 2.5-97.5 % of the countries), one measure large, every estate side by side,
the distribution at the chosen save, the estate's ledger over the run (summed over the scope), the constructions it
pays for, and at the chosen save its privileges, plans and wealth gates. State lives in the URL hash.
"""

from __future__ import annotations

import html

from prosper_or_perish_constructor.run_report import ECHARTS_URL, PAGE_CSS
from prosper_or_perish_constructor.run_report_budget_page import BUDGET_CSS
from prosper_or_perish_constructor.run_report_data import LOADER_JS
from prosper_or_perish_constructor.run_report_goods_page import GOODS_CSS
from prosper_or_perish_constructor.run_report_society_page import SOCIETY_CSS

ESTATES_CSS = r"""
.eseg button i{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px;vertical-align:baseline}
.cols2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,420px),1fr));gap:0 12px}
"""

ESTATES_JS = r"""
(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const dark = window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches;
  const INK = dark ? '#eceef0' : '#1d1d1b', MUTED = dark ? '#a0a6b0' : '#6b6b67', BAND = dark ? '#6da7ec' : '#2a78d6';
  const num = v => (v == null || !isFinite(v)) ? '–' : (Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2));
  const PALETTE = ['#2a78d6', '#e34948', '#eda100', '#1baf7a', '#e87ba4', '#4a3aa7', '#008300', '#a0522d', '#5fb8c4', '#eb6834', '#7d8b2a', '#9a9a96', '#c9a227', '#6b4c9a', '#b3b3ad'];
  const LEDGER = {taxable_income: 'Taxable income', uncontrolled_income: 'Untaxed income (outside crown control)', trade_income: 'Trade', tariff_income: 'Tariffs',
    interest_income: 'Interest', other: 'Other income', paid_taxes: 'Taxes paid', pop_expense: 'Pop needs', building_expense: 'Upkeep of its buildings',
    invest_expense: 'Investment in buildings', infra_expense: 'Constructions and roads', io_expense: 'Orders and organisations', rebel_expense: 'Rebels',
    food_expense: 'Food', private_army_expense: 'Private armies'};
  let IX = null, SUM = null;
  const SAVES = new Map(), charts = {};
  const S = {k: 0, s: 0, w: 'w', e: 0, v: 0, per: 't'};
  const scopeIndex = new Map();
  const scope = i => IX.scopes[i] || {name: '?'};
  const isCountry = i => scope(i).kind === 'country';
  const estate = () => IX.estates[S.e] || {name: '?'};
  function loadSave(i) { if (!SAVES.has(i)) SAVES.set(i, loadData(IX.saves[i].file).catch(() => ({rows: [], privileges: {}, plans: {}}))); return SAVES.get(i); }
  const saveTime = i => { const d = String(IX.saves[i].date || IX.saves[i].label).split('.').map(Number); return Date.UTC(d[0], (d[1] || 1) - 1, d[2] || 1); };
  const yearOf = i => Number(String(IX.saves[i].label).slice(0, 4));
  const xs = () => IX.saves.map((s, i) => saveTime(i));
  const keyOf = (e, m) => `${e}|${m}`;

  function chart(id) {
    const el = document.getElementById(id);
    if (!charts[id] || charts[id].getDom() !== el) {
      if (charts[id]) charts[id].dispose();
      charts[id] = echarts.init(el, dark ? 'dark' : null);
      new ResizeObserver(() => charts[id].resize()).observe(el);
    }
    return charts[id];
  }
  const empty = (el, text) => { el.clear(); el.setOption({title: {text, left: 'center', top: 'middle', textStyle: {color: MUTED, fontSize: 12, fontWeight: 'normal'}}}, true); };
  const bandOf = (k, key) => { const E = SUM.q[String(isCountry(k) ? 0 : k)] || {}; return ((E[key] || {})[S.w]) || null; };
  const ownOf = (k, key) => (((SUM.q[String(k)] || {})[key] || {}).own) || null;
  const UNIT = {pct: v => num(v) + '%', months: v => num(v) + ' mo', num};
  const fmtOf = meta => UNIT[meta.unit] || num;
  const timeAxis = small => ({type: 'time', min: xs()[0], max: xs()[xs().length - 1], axisLabel: {formatter: v => String(new Date(v).getUTCFullYear()), hideOverlap: true, fontSize: small ? 9 : 12}});
  const gridOf = small => small ? {left: 4, right: 8, top: 6, bottom: 18, containLabel: true} : {left: 8, right: 16, top: 40, bottom: 30, containLabel: true};
  const saveLine = () => ({silent: true, symbol: 'none', label: {show: false}, lineStyle: {color: MUTED, type: 'dashed', width: 1}, data: [{xAxis: xs()[S.s]}]});

  // the wealth gates of the estate's pop type as dashed lines on the Wealth Impact chart: lowest, middle and highest
  function gateMarks(meta) {
    if (meta.id !== 'wealth_impact') return [];
    const g = (estate().gates || []).map(x => x[1]).filter(v => v != null).sort((a, b) => a - b);
    if (!g.length) return [];
    const pick = [['lowest gate', g[0]], ['middle gate', g[Math.floor(g.length / 2)]], ['highest gate', g[g.length - 1]]];
    return pick.map(([name, y]) => ({yAxis: y, name, lineStyle: {color: '#c9a227', type: 'dotted', width: 1.2}, label: {show: true, formatter: `${name} ${num(y)}`, color: MUTED, fontSize: 9, position: 'insideEndTop'}}));
  }

  function band(id, meta, opts = {}) {
    const el = chart(id);
    const key = keyOf(S.e, meta.id);
    const Q = bandOf(S.k, key);
    const fmt = fmtOf(meta);
    if (!Q) { empty(el, 'Too few countries with this estate'); return; }
    const X = xs();
    if (meta.kind === 'mean') {
      const own = isCountry(S.k) ? ownOf(S.k, key) : null;
      el.setOption({
        backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: v => fmt(v)},
        legend: opts.small ? {show: false} : {top: 0, left: 0, textStyle: {color: INK}}, grid: gridOf(opts.small), xAxis: timeAxis(opts.small),
        yAxis: {type: 'value', min: meta.min, max: meta.max, axisLabel: {fontSize: opts.small ? 9 : 11, formatter: v => fmt(v)}},
        series: [{type: 'line', name: S.w === 'w' ? 'Share, weighted by people' : 'Share of countries', showSymbol: false, color: INK, lineStyle: {width: 2},
          areaStyle: {color: BAND, opacity: 0.2}, data: (Q.mean || []).map((v, j) => [X[j], v]), markLine: saveLine()},
          ...(own ? [{type: 'line', name: scope(S.k).name, showSymbol: false, color: '#e34948', data: own.map((v, j) => [X[j], v])}] : [])],
      }, true);
      return;
    }
    const diff = (a, b) => a.map((v, j) => (v == null || b[j] == null) ? null : b[j] - v);
    const hidden = {type: 'line', showSymbol: false, silent: true, lineStyle: {opacity: 0}, stackStrategy: 'all', tooltip: {show: false}};
    const marks = saveLine();
    marks.data = [...marks.data, ...(opts.small ? [] : gateMarks(meta))];
    const series = [
      {...hidden, name: '2.5-97.5 %', stack: 'outer', data: Q.q025.map((v, j) => [X[j], v])},
      {...hidden, name: '2.5-97.5 %', stack: 'outer', color: BAND, areaStyle: {color: BAND, opacity: 0.16}, data: diff(Q.q025, Q.q975).map((v, j) => [X[j], v])},
      {...hidden, name: '16-84 %', stack: 'inner', data: Q.q16.map((v, j) => [X[j], v])},
      {...hidden, name: '16-84 %', stack: 'inner', color: BAND, areaStyle: {color: BAND, opacity: 0.38}, data: diff(Q.q16, Q.q84).map((v, j) => [X[j], v])},
      {type: 'line', name: isCountry(S.k) ? 'World median' : 'Median', showSymbol: false, color: INK, lineStyle: {width: opts.small ? 1.6 : 2.5}, data: Q.q50.map((v, j) => [X[j], v]), markLine: marks},
    ];
    const own = isCountry(S.k) ? ownOf(S.k, key) : null;
    if (own) series.push({type: 'line', name: scope(S.k).name, showSymbol: false, color: '#e34948', lineStyle: {width: 2.5}, data: own.map((v, j) => [X[j], v])});
    for (const [name, values, color] of opts.extra || []) series.push({type: 'line', name, showSymbol: false, color, lineStyle: {width: 1.4}, data: values.map((v, j) => [X[j], v])});
    const tip = ps => {
      const j = ps[0] ? ps[0].dataIndex : 0;
      let h = `<b>${esc(IX.saves[j].label)}</b><br>median ${fmt(Q.q50[j])} · 16-84 %: ${fmt(Q.q16[j])} to ${fmt(Q.q84[j])} · 2.5-97.5 %: ${fmt(Q.q025[j])} to ${fmt(Q.q975[j])}`;
      for (const p of ps) if (p.seriesIndex >= 5 && p.value && p.value[1] != null) h += `<br>${esc(p.seriesName)}: ${fmt(p.value[1])}`;
      return h;
    };
    const top = meta.max != null ? meta.max : Math.max(...Q.q975.filter(v => v != null), ...(own || []).filter(v => v != null), 1);
    el.setOption({
      backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, formatter: tip},
      legend: opts.small ? {show: false} : {type: 'scroll', top: 0, left: 0, right: 0, textStyle: {color: INK}}, grid: gridOf(opts.small), xAxis: timeAxis(opts.small),
      yAxis: {type: 'value', min: meta.min != null ? meta.min : undefined, max: meta.max != null ? meta.max : (top >= 5 ? Math.ceil(top) : undefined), scale: meta.min == null,
              axisLabel: {fontSize: opts.small ? 9 : 11, formatter: v => fmt(v)}},
      series,
    }, true);
  }

  // ---------------------------------------------------------------- measures: grid, table, large chart, all estates, histogram
  const BLOCKS = [['#gstanding', 'standing'], ['#gwealth', 'wealth'], ['#gmoney', 'money']];
  function grid() {
    const cell = (m, i) => `<div class="svcell${i === S.v ? ' on' : ''}" data-v="${i}"><div class=svname>${esc(m.name)}</div><div id="em-${i}" class=svchart></div></div>`;
    for (const [id, block] of BLOCKS) $(id).innerHTML = IX.measures.map((m, i) => m.block === block ? cell(m, i) : '').join('');
    IX.measures.forEach((m, i) => band('em-' + i, m, {small: true}));
  }
  function nearest(year) { let best = 0; IX.saves.forEach((s, i) => { if (Math.abs(yearOf(i) - year) < Math.abs(yearOf(best) - year)) best = i; }); return best; }
  function table() {
    const points = [0, nearest(1450), nearest(1550), nearest(1650), IX.saves.length - 1].filter((v, i, a) => a.indexOf(v) === i);
    const head = `<table class=gt><thead><tr><th>${esc(estate().name)}</th>${points.map(i => `<th class=num title="median (16 % to 84 %)">${esc(IX.saves[i].label)}</th>`).join('')}</tr></thead><tbody>`;
    const row = (m, mi) => {
      const key = keyOf(S.e, m.id), Q = bandOf(S.k, key), own = isCountry(S.k) ? ownOf(S.k, key) : null, fmt = fmtOf(m);
      const at = i => own ? fmt(own[i]) : !Q ? '–' : m.kind === 'mean' ? fmt(Q.mean[i]) : `${fmt(Q.q50[i])} <span class=muted>(${fmt(Q.q16[i])} to ${fmt(Q.q84[i])})</span>`;
      return `<tr class="grp flat" data-v="${mi}"><td class=lead>${esc(m.name)}</td>${points.map(i => `<td class=num>${at(i)}</td>`).join('')}</tr>`;
    };
    const names = {standing: 'Standing', wealth: 'Wealth', money: 'Income and spending'};
    return head + BLOCKS.map(([, b]) => `<tr class=sum><td colspan=${points.length + 1}>${names[b]}</td></tr>` + IX.measures.map((m, mi) => m.block === b ? row(m, mi) : '').join('')).join('') + '</tbody></table>';
  }
  async function big() {
    const m = IX.measures[S.v];
    $('#bigtitle').textContent = `${estate().name}: ${m.name}`;
    const D = await loadSave(S.s);
    const extra = [];
    if (!isCountry(S.k)) {
      const sc = scope(S.k);
      const seen = new Set();
      const rows = D.rows.filter(r => r[0] >= 0 && r[4] === S.e && (sc.kind !== 'region' || r[2] === S.k) && (sc.kind !== 'size' || r[3] === S.k))
        .sort((a, b) => b[1] - a[1]).filter(r => !seen.has(r[0]) && seen.add(r[0])).slice(0, 6);
      rows.forEach((r, j) => { const own = ownOf(r[0], keyOf(S.e, m.id)); if (own) extra.push([scope(r[0]).name, own, PALETTE[(j + 1) % PALETTE.length]]); });
    }
    band('big', m, {extra});
    // every estate's median (or share) of the same measure
    const el = chart('allest');
    const X = xs(), fmt = fmtOf(m);
    const series = IX.estates.map((e, ei) => {
      const key = keyOf(ei, m.id);
      const line = isCountry(S.k) ? ownOf(S.k, key) : (bandOf(S.k, key) || {})[m.kind === 'mean' ? 'mean' : 'q50'];
      return line ? {type: 'line', name: e.name, showSymbol: false, color: e.color, lineStyle: {width: ei === S.e ? 3 : 1.5}, data: line.map((v, j) => [X[j], v])} : null;
    }).filter(Boolean);
    if (!series.length) { empty(el, 'No estate has this measure here'); } else {
      series[0].markLine = saveLine();
      el.setOption({backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: v => fmt(v)},
        legend: {type: 'scroll', top: 0, left: 0, right: 0, textStyle: {color: INK}}, grid: gridOf(false), xAxis: timeAxis(false),
        yAxis: {type: 'value', min: m.min != null ? m.min : undefined, max: m.max != null ? m.max : undefined, scale: m.min == null, axisLabel: {formatter: v => fmt(v)}}, series}, true);
    }
    $('#alltitle').textContent = `Every estate: ${m.name}`;
  }
  async function hist() {
    const m = IX.measures[S.v];
    const D = await loadSave(S.s);
    const sc = scope(S.k);
    const col = 5 + IX.measures.indexOf(m);
    const rows = D.rows.filter(r => r[4] === S.e).filter(r => sc.kind === 'region' ? r[2] === S.k : sc.kind === 'size' ? r[3] === S.k : true).filter(r => r[col] != null);
    const sorted = rows.map(r => r[col]).sort((a, b) => a - b);
    const lo = m.min != null ? m.min : (sorted[0] || 0);
    const hi = m.max != null ? m.max : (sorted[Math.floor(sorted.length * 0.975)] || lo + 1);
    const step = (hi - lo) / 20 || 1, fmt = fmtOf(m);
    const bin = x => Math.max(0, Math.min(19, Math.floor((x - lo) / step)));
    const bins = Array.from({length: 20}, (_, b) => lo + b * step);
    const totals = bins.map(() => 0);
    for (const r of rows) totals[bin(r[col])] += S.w === 'w' ? r[1] : 1;
    const all = totals.reduce((a, b) => a + b, 0) || 1;
    const own = isCountry(S.k) ? (D.rows.find(r => r[0] === S.k && r[4] === S.e) || [])[col] : null;
    chart('hist').setOption({
      backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: x => (x * 100).toFixed(1) + '%'},
      grid: {left: 8, right: 16, top: 16, bottom: 30, containLabel: true},
      xAxis: {type: 'category', data: bins.map(b => `${fmt(b)} to ${fmt(b + step)}`), axisLabel: {formatter: (x, i) => i % 4 === 0 ? fmt(bins[i]) : '', interval: 0}},
      yAxis: {type: 'value', axisLabel: {formatter: x => (x * 100).toFixed(0) + '%'}},
      series: [{type: 'bar', name: S.w === 'w' ? 'Share of people' : 'Share of countries', color: BAND, data: totals.map(t => t / all),
        markLine: own == null ? undefined : {silent: true, symbol: 'none', label: {formatter: scope(S.k).name}, lineStyle: {color: '#e34948', width: 2}, data: [{xAxis: bin(own)}]}}],
    }, true);
    $('#histtitle').textContent = `Distribution at the chosen save: ${estate().name}, ${m.name}`;
    $('#histnote').textContent = `${rows.length} countries with this estate and the value in ${IX.saves[S.s].label}${isCountry(S.k) ? ' (the world; the red line is ' + scope(S.k).name + ')' : ''}.`;
  }

  // ---------------------------------------------------------------- the ledger over the run, summed over the scope
  function ledger() {
    const T = ((SUM.sums[String(S.k)] || {})[String(S.e)]) || null;
    const X = xs();
    const per = S.per === 'h';
    const scale = j => per ? (T.people[j] > 0 ? 1 / T.people[j] : null) : 1;
    for (const [id, fields, title] of [['ledin', IX.in, 'Income'], ['ledout', IX.out, 'Spending']]) {
      const el = chart(id);
      if (!T) { empty(el, 'No such estate here'); continue; }
      const series = fields.map((f, i) => ({type: 'line', name: LEDGER[f] || f, stack: 'all', showSymbol: false, areaStyle: {opacity: 0.85}, lineStyle: {width: 0},
        color: PALETTE[i % PALETTE.length], data: (T[f] || []).map((v, j) => [X[j], v == null || scale(j) == null ? null : v * scale(j)])}))
        .filter(s => s.data.some(p => p[1]));
      if (series.length) series[0].markLine = saveLine();
      el.setOption({backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: v => num(v)},
        legend: {type: 'scroll', top: 0, left: 0, right: 0, textStyle: {color: INK}}, grid: gridOf(false), xAxis: timeAxis(false),
        yAxis: {type: 'value', name: per ? 'gold a month per 1,000 of its people' : 'gold a month', nameTextStyle: {color: MUTED, align: 'left'}, axisLabel: {formatter: v => num(v)}}, series}, true);
    }
    const el = chart('ledgold');
    if (!T) { empty(el, 'No such estate here'); return; }
    el.setOption({backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: v => num(v)},
      legend: {top: 0, left: 0, textStyle: {color: INK}}, grid: gridOf(false), xAxis: timeAxis(false),
      yAxis: [{type: 'value', name: per ? 'gold per 1,000 of its people' : 'gold', nameTextStyle: {color: MUTED, align: 'left'}, axisLabel: {formatter: v => num(v)}},
              {type: 'value', name: 'people (thousands)', nameTextStyle: {color: MUTED, align: 'right'}, axisLabel: {formatter: v => num(v)}, splitLine: {show: false}}],
      series: [{type: 'line', name: 'Gold held', showSymbol: false, color: '#c9a227', lineStyle: {width: 2.5}, data: T.gold.map((v, j) => [X[j], v == null || scale(j) == null ? null : v * scale(j)]), markLine: saveLine()},
               {type: 'line', name: 'Its people', yAxisIndex: 1, showSymbol: false, color: MUTED, lineStyle: {width: 1.5, type: 'dashed'}, data: T.people.map((v, j) => [X[j], v])}]}, true);
  }

  // ---------------------------------------------------------------- constructions running, per save
  function building() {
    const el = chart('build');
    const B = ((SUM.build[String(S.k)] || {})[String(S.e)]) || [];
    const X = xs();
    if (!B.length) { empty(el, 'No construction of this estate running in any save'); return; }
    const series = B.map(([name, vals], i) => ({type: 'bar', name, stack: 'all', barMaxWidth: 18, color: name === 'Other' ? '#b3b3ad' : PALETTE[i % PALETTE.length],
      data: vals.map((v, j) => [X[j], v || null])}));
    series[0].markLine = saveLine();
    el.setOption({backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, order: 'valueDesc'},
      legend: {type: 'scroll', top: 0, left: 0, right: 0, textStyle: {color: INK}}, grid: gridOf(false), xAxis: timeAxis(false),
      yAxis: {type: 'value', name: 'constructions running', nameTextStyle: {color: MUTED, align: 'left'}}, series}, true);
  }

  // ---------------------------------------------------------------- at the chosen save: privileges, plans, wealth gates
  async function atSave() {
    const D = await loadSave(S.s);
    const sc = scope(S.k);
    const at = sc.kind === 'region' ? String(S.k) : '0';
    const where = sc.kind === 'region' ? sc.name : 'the world';
    const priv = ((D.privileges || {})[at] || {})[String(S.e)] || [];
    $('#privnote').textContent = `Held by the ${estate().name.toLowerCase()} of ${where} in ${IX.saves[S.s].label}${sc.kind === 'size' || sc.kind === 'country' ? ' (the world: privileges are summed for the world and its regions only)' : ''}.`;
    $('#priv').innerHTML = !priv.length ? '<div class=empty>No privileges held.</div>' :
      `<table class=gt><thead><tr><th>Privilege</th><th class=num>Countries</th><th class=num title="of the countries with this estate">Share</th><th class=num title="of the people of the countries with this estate">People</th></tr></thead><tbody>` +
      priv.map(r => `<tr class="grp flat"><td>${esc(r[0])}</td><td class=num>${r[1]}</td><td class=num>${num(r[2])}%</td><td class=num>${num(r[3])}%</td></tr>`).join('') + '</tbody></table>';
    const plans = ((D.plans || {})[at] || {})[String(S.e)] || [];
    $('#plannote').textContent = `The building each estate plans next, ${where}, ${IX.saves[S.s].label}.`;
    $('#plans').innerHTML = !plans.length ? '<div class=empty>No plans.</div>' :
      `<table class=gt><thead><tr><th>Building</th><th class=num>Estates planning it</th></tr></thead><tbody>` +
      plans.map(r => `<tr class="grp flat"><td>${esc(r[0])}</td><td class=num>${r[1]}</td></tr>`).join('') + '</tbody></table>';
    // gates: the share of this scope's estates whose Wealth Impact reaches each gate
    const g = estate().gates || [];
    const wcol = 5 + IX.measures.findIndex(m => m.id === 'wealth_impact');
    const rows = D.rows.filter(r => r[4] === S.e && r[wcol] != null).filter(r => sc.kind === 'region' ? r[2] === S.k : sc.kind === 'size' ? r[3] === S.k : sc.kind === 'country' ? r[0] === S.k : true);
    const weight = r => S.w === 'w' ? r[1] : 1;
    const total = rows.reduce((a, r) => a + weight(r), 0);
    $('#gatenote').textContent = estate().popName ? `Goods gated for ${estate().popName.toLowerCase()} (the ${estate().name.toLowerCase()}' largest pop type), with the share of ${sc.kind === 'country' ? 'this country' : 'the countries'} whose ${estate().name.toLowerCase()} reach the gate in ${IX.saves[S.s].label}.` : '';
    $('#gates').innerHTML = !g.length ? '<div class=empty>No wealth gates for this estate\'s pop type.</div>' :
      `<table class=gt><thead><tr><th>Good</th><th class=num>Gate</th><th class=num>Reach it</th></tr></thead><tbody>` +
      g.map(([good, t]) => { const reach = total ? rows.filter(r => r[wcol] >= t).reduce((a, r) => a + weight(r), 0) / total * 100 : null;
        return `<tr class="grp flat"><td>${esc(good)}</td><td class=num>${num(t)}</td><td class=num>${num(reach)}%</td></tr>`; }).join('') + '</tbody></table>';
  }

  function buildList() {
    const q = $('#search').value.trim().toLowerCase();
    const item = i => { const s = scope(i); if (q && !s.name.toLowerCase().includes(q)) return '';
      return `<a href="#" data-k="${i}" class="${i === S.k ? 'on' : ''}">${s.color ? `<i style="background:${s.color}"></i>` : ''}<span>${esc(s.name)}</span></a>`; };
    const of = kind => IX.scopes.map((s, i) => i).filter(i => IX.scopes[i].kind === kind);
    $('#scopelist').innerHTML = item(0) + '<h4>World regions</h4>' + of('region').map(item).join('') + '<h4>Countries by size</h4>' + of('size').map(item).join('') +
      '<h4>Largest countries of this save</h4>' + (IX.saves[S.s].top || []).map(item).join('');
  }
  function writeHash() { const h = `#k=${encodeURIComponent(scope(S.k).id)}&s=${S.s}&w=${S.w}&e=${encodeURIComponent(estate().id)}&v=${S.v}&p=${S.per}`; if (location.hash !== h) history.replaceState(null, '', h); }
  function readHash() {
    const p = new URLSearchParams(location.hash.slice(1));
    if (p.has('k') && scopeIndex.has(p.get('k'))) S.k = scopeIndex.get(p.get('k'));
    if (p.has('s')) { const s = Number(p.get('s')); if (s >= 0 && s < IX.saves.length) S.s = s; }
    if (['w', 'n'].includes(p.get('w'))) S.w = p.get('w');
    if (p.has('e')) { const e = IX.estates.findIndex(x => x.id === p.get('e')); if (e >= 0) S.e = e; }
    if (p.has('v')) { const v = Number(p.get('v')); if (v >= 0 && v < IX.measures.length) S.v = v; }
    if (['t', 'h'].includes(p.get('p'))) S.per = p.get('p');
  }
  async function render() {
    writeHash();
    $('#save').value = String(S.s);
    document.querySelectorAll('#weight button').forEach(b => b.classList.toggle('on', b.dataset.w === S.w));
    document.querySelectorAll('#estate button').forEach(b => b.classList.toggle('on', Number(b.dataset.e) === S.e));
    document.querySelectorAll('#per button').forEach(b => b.classList.toggle('on', b.dataset.p === S.per));
    buildList();
    document.title = `${estate().name} · ${scope(S.k).name} · Estates · ${IX.run}`;
    $('#head').innerHTML = `<div class=ghead><div><h1><i class=dot style="background:${estate().color}"></i>${esc(estate().name)} · ${esc(scope(S.k).name)}</h1><div class=muted>Estates · ${S.w === 'w' ? 'countries weighted by their people' : 'every country counts once'} · save ${esc(IX.saves[S.s].label)}${isCountry(S.k) ? ' · its own line against the world' : ''}</div></div></div>`;
    $('#table').innerHTML = table();
    grid();
    await big();
    await hist();
    ledger();
    building();
    await atSave();
  }
  async function init() {
    try { IX = await loadData('estates/index.js'); SUM = await loadData('estates/summary.js'); }
    catch (err) { $('#head').innerHTML = '<div class=empty>The estates data did not load. Open the page from the published site or over a local web server.</div>'; return; }
    IX.scopes.forEach((s, i) => scopeIndex.set(s.id, i));
    S.s = IX.saves.length - 1;
    readHash();
    $('#runname').textContent = `${IX.run} · ${IX.years[0]}–${IX.years[1]}`;
    $('#save').innerHTML = IX.saves.map((s, i) => `<option value="${i}">${esc(s.label)}</option>`).join('');
    $('#estate').innerHTML = IX.estates.map((e, i) => `<button type=button data-e="${i}"><i style="background:${e.color}"></i>${esc(e.name)}</button>`).join('');
    $('#save').addEventListener('change', e => { S.s = Number(e.target.value); render(); });
    $('#prev').addEventListener('click', () => { if (S.s > 0) { S.s--; render(); } });
    $('#next').addEventListener('click', () => { if (S.s < IX.saves.length - 1) { S.s++; render(); } });
    document.querySelectorAll('#weight button').forEach(b => b.addEventListener('click', () => { S.w = b.dataset.w; render(); }));
    document.querySelectorAll('#estate button').forEach(b => b.addEventListener('click', () => { S.e = Number(b.dataset.e); render(); }));
    document.querySelectorAll('#per button').forEach(b => b.addEventListener('click', () => { S.per = b.dataset.p; render(); }));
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


def estates_page_html(run_name: str, years: tuple[int, int]) -> str:
    esc = html.escape
    title = f"Estates · {esc(run_name)} · {years[0]}–{years[1]} · Prosper or Perish"
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="robots" content="noindex">
<style>{PAGE_CSS}{GOODS_CSS}{BUDGET_CSS}{SOCIETY_CSS}{ESTATES_CSS}</style></head><body>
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
  <div class=bar><label>Estate <span class="seg eseg" id=estate></span></label></div>
  <section id=head></section>
  <section class=card><header><h3>The estate at a glance</h3></header><div class=table-wrap id=table></div>
    <p class=caption>Per save: the median of the countries that have this estate and, in brackets, the range holding the middle 68 % (16 % to 84 %,
    about one sigma). A country: its own value. Land owners only; an estate without people in a country is left out there (the crown has none,
    so it has no per-head figures). Estate power is not written to the save (the game works it out when it shows it), so it is not here; the
    estate's share of all estate income in its country stands for its weight. Click a row to open the measure large.</p></section>
  <section class=card><header><h3>Standing</h3></header><div id=gstanding class=svgrid></div>
    <p class=caption>Satisfaction (0 to 100 %), the privileges it holds (implemented, each counted for its estate), its share of the country's
    people and its share of the income of all the country's estates. Line: the median; dark band: 16 % to 84 % of the countries (about one
    sigma); light band: 2.5 % to 97.5 % (about two sigma); dashed: the chosen save. Click a chart to open it large.</p></section>
  <section class=card><header><h3>Wealth</h3></header><div id=gwealth class=svgrid></div>
    <p class=caption>Wealth Impact is the estate's income over its expenses, as the game books it; a good with a wealth gate is bought by a pop
    only when its estate's Wealth Impact reaches the gate. "Wealth-gated goods it may buy": the share of its largest pop type's gated goods
    whose gate it reaches. Gold in months of its income; kept of its income: last month's balance over its income (below zero: it spent
    more than it earned); the share of estates spending above their income is one line.</p></section>
  <section class=card><header><h3>Income and spending</h3></header><div id=gmoney class=svgrid></div>
    <p class=caption>Last month's ledger: income and spending a month per 1,000 of its people, the share of its income paid as tax, the shares
    of its spending on pop needs and on buildings and roads (upkeep of its own buildings, investment in others, constructions), and the share
    of estates with a construction of their own running at the save.</p></section>
  <section class=card id=bigcard><header><h3 id=bigtitle>Measure</h3></header><div id=big class=chart style="height:440px"></div>
    <p class=caption>The same bands, with the largest countries of the scope at the chosen save as lines of their own (a country: its line
    against the world's bands). On Wealth Impact the dotted lines are the lowest, middle and highest wealth gate of the estate's pop type.</p></section>
  <section class=card><header><h3 id=alltitle>Every estate</h3></header><div id=allest class=chart style="height:360px"></div>
    <p class=caption>The median of each estate (a country: its own values; a yes / no measure: its share), the chosen estate drawn thicker.</p></section>
  <section class=card><header><h3 id=histtitle>Distribution at the chosen save</h3></header><div id=hist class=chart style="height:300px"></div>
    <p class=caption><span id=histnote></span> Twenty bars along the measure's range; the share of the scope's people or countries in each.</p></section>
  <section class=card><header><h3>Ledger over the run</h3><span class=seg id=per><button type=button data-p=t>Total</button><button type=button data-p=h>Per 1,000 of its people</button></span></header>
    <div class=cols2><div id=ledin class=chart style="height:340px"></div><div id=ledout class=chart style="height:340px"></div></div>
    <div id=ledgold class=chart style="height:280px"></div>
    <p class=caption>Last month's income (left) and spending (right) of the estate summed over the scope, in gold a month, stacked by line, and
    the gold it holds with its people. Taxable income is what its land and buildings earn under the crown's control; the
    untaxed income is what it earns where the crown has no control. Constructions and roads: what it pays for building; the upkeep of its buildings is a
    flat charge per building it owns.</p></section>
  <section class=card><header><h3>What it builds</h3></header><div id=build class=chart style="height:380px"></div>
    <p class=caption>The civil constructions the estate pays for that are running at each save, by building (roads by kind), summed over the
    scope; the crown is the state's own building. A snapshot of the queue every five years, not every level built in between.</p></section>
  <div class=cols2>
    <section class=card><header><h3>Privileges at the chosen save</h3></header><div class=table-wrap id=priv></div><p class=caption id=privnote></p></section>
    <section class=card><header><h3>Planned next</h3></header><div class=table-wrap id=plans></div><p class=caption id=plannote></p></section>
  </div>
  <section class=card><header><h3>Wealth gates</h3></header><div class=table-wrap id=gates></div><p class=caption id=gatenote></p></section>
</div>
</div>
<script src="{ECHARTS_URL}"></script>
<script>{LOADER_JS}{ESTATES_JS}</script>
</body></html>
"""
