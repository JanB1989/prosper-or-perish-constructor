"""The estates page of the run report (`estates.html`), drawn from `estates/index.js`, `estates/summary.js` and
`estates/<n>.js` (run_report_estates). Layout as the societal values page: world, world regions, size classes and the
largest countries on the left; save and weighting on top. Then: every estate at the chosen save as one table and every
estate's median of a chosen measure over the run; one card per measure with the band chart over the run (median,
16-84 % and 2.5-97.5 % of the countries) and its own estate buttons; the ledger over the run (summed over the scope);
what an estate builds (gold a month and constructions by kind of building, the buildings it built most, what is under
way at the save); its privileges, plans and wealth gates at the chosen save. Every card picks its estate on its own.
State lives in the URL hash.
"""

from __future__ import annotations

import html

from prosper_or_perish_constructor.run_report import ECHARTS_URL, PAGE_CSS
from prosper_or_perish_constructor.run_report_budget_page import BUDGET_CSS
from prosper_or_perish_constructor.run_report_data import LOADER_JS
from prosper_or_perish_constructor.run_report_goods_page import GOODS_CSS
from prosper_or_perish_constructor.run_report_society_page import SOCIETY_CSS

ESTATES_CSS = r"""
.eseg{display:flex;flex-wrap:wrap;gap:4px}
.eseg button{font-size:12px;padding:3px 8px}
.eseg button i,.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:5px;vertical-align:baseline}
.cols2{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,460px),1fr));gap:0 12px}
.card header{flex-wrap:wrap;gap:6px}
.blockhead{margin:22px 0 4px}
.blockhead h2{margin:0;font-size:18px}
.blockhead p{margin:4px 0 0}
select.msel{font:inherit;padding:3px 6px}
td .muted{font-size:11px}
"""

ESTATES_JS = r"""
(() => {
  'use strict';
  const $ = s => document.querySelector(s);
  const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));
  const dark = window.matchMedia && matchMedia('(prefers-color-scheme: dark)').matches;
  const INK = dark ? '#eceef0' : '#1d1d1b', MUTED = dark ? '#a0a6b0' : '#6b6b67', BAND = dark ? '#6da7ec' : '#2a78d6';
  const num = v => (v == null || !isFinite(v)) ? '–' : (Math.abs(v) >= 100 ? v.toFixed(0) : Math.abs(v) >= 10 ? v.toFixed(1) : v.toFixed(2));
  const big = v => (v == null || !isFinite(v)) ? '–' : Math.abs(v) >= 1e6 ? (v / 1e6).toFixed(1) + 'M' : Math.abs(v) >= 1e4 ? (v / 1e3).toFixed(0) + 'k' : Math.abs(v) >= 1e3 ? (v / 1e3).toFixed(1) + 'k' : num(v);
  const PALETTE = ['#2a78d6', '#e34948', '#eda100', '#1baf7a', '#e87ba4', '#4a3aa7', '#008300', '#a0522d', '#5fb8c4', '#eb6834', '#7d8b2a', '#9a9a96', '#c9a227', '#6b4c9a', '#b3b3ad'];
  const LEDGER = {taxable_income: 'Taxable income', uncontrolled_income: 'Untaxed income (outside crown control)', trade_income: 'Trade', tariff_income: 'Tariffs',
    interest_income: 'Interest', other: 'Other income', paid_taxes: 'Taxes paid', pop_expense: 'Pop needs', building_expense: 'Upkeep of its buildings',
    invest_expense: 'Investment in buildings', infra_expense: 'Constructions and roads', io_expense: 'Orders and organisations', rebel_expense: 'Rebels',
    food_expense: 'Food', private_army_expense: 'Private armies'};
  const BLOCKS = [['standing', 'Standing', 'Satisfaction (0 to 100 %), the privileges it holds (each counted for its estate), its share of the country\'s people and its share of the income of all the country\'s estates. Estate power is not written to the save (the game works it out when it shows it); the share of estate income stands for its weight.'],
    ['wealth', 'Wealth', 'Wealth Impact is the estate\'s income over its expenses, as the game books it; a good with a wealth gate is bought by a pop only when its estate\'s Wealth Impact reaches the gate (dotted lines: the lowest, middle and highest gate of the estate\'s largest pop type). Gated goods it may buy: the share of those gates it reaches. Gold in months of its income; kept of its income: last month\'s balance over its income.'],
    ['money', 'Income and spending', 'Last month\'s ledger: income and spending a month per 1,000 of its people, the share of its income paid as tax, the shares of its spending on pop needs and on buildings and roads, and the share of estates with a construction of their own running at the save.'],
    ['split', 'Peasants and nobles: who gets the commoners\' income', 'A location\'s tax base is split between the estates by the wealth of their people. Of the part that belongs to peasants, laborers and soldiers the peasants estate keeps only the location\'s peasant enfranchisement; the rest is booked to the nobles. First chart: the share the peasants estate keeps (the same number on both estates). Second chart: the gold passed on, against the estate\'s own taxable income: for the nobles the share of their taxable income that comes from the commoners, for the peasants what they lose for every 100 they keep. Worked out from each location\'s estate tax and people; choose Peasants or Nobles.']];
  const GLANCE = [['satisfaction', 'Satisfaction'], ['privileges', 'Privileges'], ['people_share', 'Share of people'], ['income_share', 'Share of estate income'],
    ['wealth_impact', 'Wealth Impact'], ['gates_open', 'Gated goods open'], ['gold_months', 'Gold, months of income'], ['income_head', 'Income per 1,000'],
    ['tax_rate', 'Tax rate'], ['building', 'Building now']];
  let IX = null, SUM = null, CROWN = -1, PEOPLED = [];
  const SAVES = new Map(), charts = {}, renderers = {};
  const S = {k: 0, s: 0, w: 'w', per: 't', m: 0, bv: 'g', cards: {}};
  const scopeIndex = new Map();
  const scope = i => IX.scopes[i] || {name: '?'};
  const isCountry = i => scope(i).kind === 'country';
  const estateOf = card => { const e = S.cards[card]; return e == null ? PEOPLED[0] : e; };
  function loadSave(i) { if (!SAVES.has(i)) SAVES.set(i, loadData(IX.saves[i].file).catch(() => ({rows: [], privileges: {}, plans: {}, underway: {}}))); return SAVES.get(i); }
  const saveTime = i => { const d = String(IX.saves[i].date || IX.saves[i].label).split('.').map(Number); return Date.UTC(d[0], (d[1] || 1) - 1, d[2] || 1); };
  const xs = () => IX.saves.map((s, i) => saveTime(i));
  const keyOf = (e, m) => `${e}|${m}`;
  const atScope = () => scope(S.k).kind === 'region' ? String(S.k) : '0';
  const whereText = () => scope(S.k).kind === 'region' ? scope(S.k).name : 'the world';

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
  const timeAxis = () => ({type: 'time', min: xs()[0], max: xs()[xs().length - 1], axisLabel: {formatter: v => String(new Date(v).getUTCFullYear()), hideOverlap: true}});
  const GRID = {left: 8, right: 18, top: 36, bottom: 26, containLabel: true};
  const saveLine = () => ({silent: true, symbol: 'none', label: {show: false}, lineStyle: {color: MUTED, type: 'dashed', width: 1}, data: [{xAxis: xs()[S.s]}]});
  function niceMax(values) {
    const top = Math.max(...values.filter(v => v != null && isFinite(v)), 0);
    if (top <= 0) return 1;
    const step = Math.pow(10, Math.floor(Math.log10(top)));
    return Math.ceil(top * 1.08 / step * 2) / 2 * step;
  }
  // the axis top: the 97.5 % line, unless a few countries lie far out (then 1.8 x the 84 % line; the light band is cut there)
  function tailTop(Q) {
    const hi = Math.max(...Q.q975.filter(v => v != null), 0), mid = Math.max(...Q.q84.filter(v => v != null), 0);
    return mid > 0 && hi > 2.5 * mid ? 1.8 * mid : hi;
  }
  function seg(card, list) {
    const on = estateOf(card);
    return `<div class="seg eseg" data-seg="${card}">${list.map(e => { const x = IX.estates[e]; return `<button type=button data-card="${card}" data-e="${e}" class="${e === on ? 'on' : ''}"><i style="background:${x.color}"></i>${esc(x.name)}</button>`; }).join('')}</div>`;
  }

  // the wealth gates of the estate's pop type as dotted lines: lowest, middle and highest
  function gateMarks(meta, e) {
    if (meta.id !== 'wealth_impact') return [];
    const g = (IX.estates[e].gates || []).map(x => x[1]).filter(v => v != null).sort((a, b) => a - b);
    if (!g.length) return [];
    const pick = [['lowest gate', g[0]], ['middle gate', g[Math.floor(g.length / 2)]], ['highest gate', g[g.length - 1]]];
    return pick.map(([name, y]) => ({yAxis: y, name, lineStyle: {color: '#c9a227', type: 'dotted', width: 1.2}, label: {show: true, formatter: `${name} ${num(y)}`, color: MUTED, fontSize: 9, position: 'insideEndTop'}}));
  }

  // one measure of one estate over the run: median and the 1 / 2 sigma bands of the countries (a country: its own line)
  function band(id, meta, e) {
    const el = chart(id);
    const key = keyOf(e, meta.id);
    const Q = bandOf(S.k, key);
    const fmt = fmtOf(meta);
    const own = isCountry(S.k) ? ownOf(S.k, key) : null;
    if (!Q) { empty(el, 'Too few countries with this estate here'); return; }
    const X = xs();
    if (meta.kind === 'mean') {
      const line = Q.mean || [];
      el.setOption({
        backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: v => fmt(v)},
        legend: {top: 0, left: 0, textStyle: {color: INK}}, grid: GRID, xAxis: timeAxis(),
        yAxis: {type: 'value', min: 0, max: meta.max != null ? meta.max : niceMax([...line, ...(own || [])]), axisLabel: {formatter: v => fmt(v)}},
        series: [{type: 'line', name: S.w === 'w' ? 'Share, weighted by people' : 'Share of countries', showSymbol: false, color: INK, lineStyle: {width: 2},
          areaStyle: {color: BAND, opacity: 0.2}, data: line.map((v, j) => [X[j], v]), markLine: saveLine()},
          ...(own ? [{type: 'line', name: scope(S.k).name, showSymbol: false, color: '#e34948', data: own.map((v, j) => [X[j], v])}] : [])],
      }, true);
      return;
    }
    const diff = (a, b) => a.map((v, j) => (v == null || b[j] == null) ? null : b[j] - v);
    const hidden = {type: 'line', showSymbol: false, silent: true, lineStyle: {opacity: 0}, stackStrategy: 'all', tooltip: {show: false}, color: BAND};
    const marks = saveLine();
    marks.data = [...marks.data, ...gateMarks(meta, e)];
    const series = [
      {...hidden, name: '2.5-97.5 %', stack: 'outer', data: Q.q025.map((v, j) => [X[j], v])},
      {...hidden, name: '2.5-97.5 %', stack: 'outer', color: BAND, areaStyle: {color: BAND, opacity: 0.16}, data: diff(Q.q025, Q.q975).map((v, j) => [X[j], v])},
      {...hidden, name: '16-84 %', stack: 'inner', data: Q.q16.map((v, j) => [X[j], v])},
      {...hidden, name: '16-84 %', stack: 'inner', color: BAND, areaStyle: {color: BAND, opacity: 0.38}, data: diff(Q.q16, Q.q84).map((v, j) => [X[j], v])},
      {type: 'line', name: isCountry(S.k) ? 'World median' : 'Median', showSymbol: false, color: INK, lineStyle: {width: 2.5}, data: Q.q50.map((v, j) => [X[j], v]), markLine: marks},
    ];
    if (own) series.push({type: 'line', name: scope(S.k).name, showSymbol: false, color: '#e34948', lineStyle: {width: 2.5}, data: own.map((v, j) => [X[j], v])});
    const tip = ps => {
      const j = ps[0] ? ps[0].dataIndex : 0;
      let h = `<b>${esc(IX.saves[j].label)}</b><br>median ${fmt(Q.q50[j])}<br>16-84 %: ${fmt(Q.q16[j])} to ${fmt(Q.q84[j])}<br>2.5-97.5 %: ${fmt(Q.q025[j])} to ${fmt(Q.q975[j])}`;
      if (own && own[j] != null) h += `<br>${esc(scope(S.k).name)}: ${fmt(own[j])}`;
      return h;
    };
    const gates = gateMarks(meta, e).map(g => g.yAxis);
    el.setOption({
      backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, formatter: tip},
      legend: {top: 0, left: 0, right: 0, textStyle: {color: INK}, data: [{name: 'Median'}, {name: 'World median'}, {name: '16-84 %', icon: 'rect', itemStyle: {color: BAND, opacity: 0.6}},
        {name: '2.5-97.5 %', icon: 'rect', itemStyle: {color: BAND, opacity: 0.25}}, {name: scope(S.k).name}]},
      grid: GRID, xAxis: timeAxis(),
      yAxis: {type: 'value', min: meta.min != null ? meta.min : undefined, scale: meta.min == null,
              max: meta.max != null ? meta.max : niceMax([tailTop(Q), ...(gates.length ? [gates[Math.floor(gates.length / 2)]] : [])]),
              axisLabel: {formatter: v => fmt(v)}},
      series,
    }, true);
  }

  // ---------------------------------------------------------------- overview: every estate at the save, every estate over the run
  function glance() {
    const ms = GLANCE.map(([id, short]) => ({...IX.measures.find(m => m.id === id), short})).filter(m => m.id);
    const cell = (e, m) => {
      const key = keyOf(e, m.id), fmt = fmtOf(m);
      if (isCountry(S.k)) { const own = ownOf(S.k, key); return own ? fmt(own[S.s]) : '–'; }
      const Q = bandOf(S.k, key);
      if (!Q) return '–';
      if (m.kind === 'mean') return fmt(Q.mean[S.s]);
      return Q.q50[S.s] == null ? '–' : `${fmt(Q.q50[S.s])}<br><span class=muted>${fmt(Q.q16[S.s])} to ${fmt(Q.q84[S.s])}</span>`;
    };
    return `<table class=gt><thead><tr><th>Estate</th>${ms.map(m => `<th class=num title="${esc(m.name)}">${esc(m.short)}</th>`).join('')}</tr></thead><tbody>` +
      PEOPLED.map(e => `<tr class="grp flat"><td class=lead style="white-space:nowrap"><i class=dot style="background:${IX.estates[e].color}"></i>${esc(IX.estates[e].name)}</td>${ms.map(m => `<td class=num>${cell(e, m)}</td>`).join('')}</tr>`).join('') +
      '</tbody></table>';
  }
  function overview() {
    const m = IX.measures[S.m];
    const el = chart('allest');
    const X = xs(), fmt = fmtOf(m);
    const lines = [];
    const series = PEOPLED.map(e => {
      const key = keyOf(e, m.id);
      const line = isCountry(S.k) ? ownOf(S.k, key) : (bandOf(S.k, key) || {})[m.kind === 'mean' ? 'mean' : 'q50'];
      if (!line) return null;
      lines.push(...line);
      return {type: 'line', name: IX.estates[e].name, showSymbol: false, color: IX.estates[e].color, lineStyle: {width: 2.2}, data: line.map((v, j) => [X[j], v])};
    }).filter(Boolean);
    if (!series.length) { empty(el, 'No estate has this measure here'); return; }
    series[0].markLine = saveLine();
    el.setOption({backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: v => fmt(v), order: 'valueDesc'},
      legend: {type: 'scroll', top: 0, left: 0, right: 0, textStyle: {color: INK}}, grid: GRID, xAxis: timeAxis(),
      yAxis: {type: 'value', min: m.min != null ? m.min : undefined, max: m.max != null ? m.max : niceMax(lines), scale: m.min == null, axisLabel: {formatter: v => fmt(v)}}, series}, true);
  }

  // ---------------------------------------------------------------- one card per measure
  function measureCards() {
    $('#measures').innerHTML = BLOCKS.map(([block, title, caption]) => `<div class=blockhead><h2>${esc(title)}</h2><p class=caption>${esc(caption)} Line: the median of the countries with the estate; dark band: 16 % to 84 % of them (about one sigma); light band: 2.5 % to 97.5 % (about two sigma); dashed: the chosen save.</p></div><div class=cols2>` +
      IX.measures.map((m, i) => m.block !== block ? '' : `<section class=card id="card-m${i}"><header><h3>${esc(m.name)}</h3><span id="seg-m${i}"></span></header><div id="ch-m${i}" class=chart style="height:300px"></div></section>`).join('') + '</div>').join('');
    IX.measures.forEach((m, i) => { renderers['m' + i] = () => { $('#seg-m' + i).innerHTML = seg('m' + i, PEOPLED); band('ch-m' + i, m, estateOf('m' + i)); }; renderers['m' + i](); });
  }

  // ---------------------------------------------------------------- the ledger over the run, summed over the scope
  function ledger() {
    const e = estateOf('led');
    $('#seg-led').innerHTML = seg('led', PEOPLED);
    const T = ((SUM.sums[String(S.k)] || {})[String(e)]) || null;
    const X = xs();
    const per = S.per === 'h';
    const scale = j => per ? (T.people[j] > 0 ? 1 / T.people[j] : null) : 1;
    for (const [id, fields] of [['ledin', IX.in], ['ledout', IX.out]]) {
      const el = chart(id);
      if (!T) { empty(el, 'No such estate here'); continue; }
      const series = fields.map((f, i) => ({type: 'line', name: LEDGER[f] || f, stack: 'all', showSymbol: false, areaStyle: {opacity: 0.85}, lineStyle: {width: 0},
        color: PALETTE[i % PALETTE.length], data: (T[f] || []).map((v, j) => [X[j], v == null || scale(j) == null ? null : v * scale(j)])}))
        .filter(s => s.data.some(p => p[1]));
      if (series.length) series[0].markLine = saveLine();
      el.setOption({backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: v => num(v), order: 'valueDesc'},
        legend: {type: 'scroll', top: 0, left: 0, right: 0, textStyle: {color: INK}}, grid: {...GRID, top: 52}, xAxis: timeAxis(),
        yAxis: {type: 'value', name: per ? 'gold a month per 1,000 of its people' : 'gold a month', nameTextStyle: {color: MUTED, align: 'left'}, axisLabel: {formatter: v => big(v)}}, series}, true);
    }
    const el = chart('ledgold');
    if (!T) { empty(el, 'No such estate here'); return; }
    el.setOption({backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, valueFormatter: v => big(v)},
      legend: {top: 0, left: 0, textStyle: {color: INK}}, grid: {...GRID, top: 44}, xAxis: timeAxis(),
      yAxis: [{type: 'value', name: per ? 'gold per 1,000 of its people' : 'gold', nameTextStyle: {color: MUTED, align: 'left'}, axisLabel: {formatter: v => big(v)}},
              {type: 'value', name: 'its people', nameTextStyle: {color: MUTED, align: 'right'}, axisLabel: {formatter: v => big(v * 1000)}, splitLine: {show: false}}],
      series: [{type: 'line', name: 'Gold held', showSymbol: false, color: '#c9a227', lineStyle: {width: 2.5}, data: T.gold.map((v, j) => [X[j], v == null || scale(j) == null ? null : v * scale(j)]), markLine: saveLine()},
               {type: 'line', name: 'Its people', yAxisIndex: 1, showSymbol: false, color: MUTED, lineStyle: {width: 1.5, type: 'dashed'}, data: T.people.map((v, j) => [X[j], v])}]}, true);
  }

  // ---------------------------------------------------------------- what it builds
  async function builds() {
    const e = estateOf('build');
    $('#seg-build').innerHTML = seg('build', [...PEOPLED, ...(CROWN >= 0 ? [CROWN] : [])]);
    document.querySelectorAll('#bview button').forEach(b => b.classList.toggle('on', b.dataset.v === S.bv));
    const B = ((SUM.build[String(S.k)] || {})[String(e)]) || null;
    const X = xs();
    const el = chart('build');
    const gold = S.bv === 'g';
    const by = B ? (gold ? B.gold : B.n) : null;
    if (!by || !Object.keys(by).length) { empty(el, 'No construction of this estate running in any save here'); }
    else {
      const ids = Object.keys(by).sort((a, b) => Number(a) - Number(b));
      const series = ids.map(c => ({type: 'line', name: IX.categories[c].name, stack: 'all', showSymbol: false, areaStyle: {opacity: 0.88}, lineStyle: {width: 0.6},
        color: IX.categories[c].color, emphasis: {focus: 'series'}, data: by[c].map((v, j) => [X[j], v])}));
      series[0].markLine = saveLine();
      const tip = ps => {
        const j = ps[0] ? ps[0].dataIndex : 0;
        const items = ps.filter(p => p.value && p.value[1]).sort((a, b) => b.value[1] - a.value[1]);
        const total = items.reduce((a, p) => a + p.value[1], 0);
        return `<b>${esc(IX.saves[j].label)}</b> · ${gold ? big(total) + ' gold a month' : Math.round(total) + ' constructions'}<br>` +
          items.map(p => `${p.marker}${esc(p.seriesName)}: ${gold ? big(p.value[1]) : Math.round(p.value[1])} <span style="color:${MUTED}">(${(p.value[1] / total * 100).toFixed(0)} %)</span>`).join('<br>');
      };
      el.setOption({backgroundColor: 'transparent', animation: false, tooltip: {trigger: 'axis', confine: true, formatter: tip},
        legend: {type: 'scroll', bottom: 0, left: 0, right: 0, textStyle: {color: INK}}, grid: {left: 8, right: 18, top: 30, bottom: 40, containLabel: true}, xAxis: timeAxis(),
        yAxis: {type: 'value', name: gold ? 'gold a month' : 'constructions running at the save', nameTextStyle: {color: MUTED, align: 'left'}, axisLabel: {formatter: v => gold ? big(v) : String(v)}}, series}, true);
    }
    // the buildings it built most over the run
    const top = B ? B.top || [] : [];
    const tel = chart('buildtop');
    tel.getDom().style.height = Math.max(160, 30 + top.length * 22) + 'px';
    tel.resize();
    if (!top.length) empty(tel, 'Nothing built here');
    else tel.setOption({backgroundColor: 'transparent', animation: false,
      tooltip: {trigger: 'item', confine: true, formatter: p => `${esc(p.name)}<br>${esc((IX.categories[top[p.dataIndex][1]] || {}).name || '')}<br>${Math.round(p.value)} constructions seen at the saves`},
      grid: {left: 8, right: 40, top: 6, bottom: 6, containLabel: true},
      xAxis: {type: 'value', axisLabel: {formatter: v => String(v)}, splitLine: {lineStyle: {opacity: 0.4}}},
      yAxis: {type: 'category', inverse: true, data: top.map(r => r[0]), axisTick: {show: false}, axisLabel: {color: INK, width: 220, overflow: 'truncate'}},
      series: [{type: 'bar', barMaxWidth: 16, label: {show: true, position: 'right', color: MUTED, formatter: p => Math.round(p.value)},
        data: top.map(r => ({value: r[2], itemStyle: {color: (IX.categories[r[1]] || {}).color || '#9a9a96'}}))}]}, true);
    // under way at the chosen save
    const D = await loadSave(S.s);
    const rows = ((D.underway || {})[atScope()] || {})[String(e)] || [];
    const total = rows.reduce((a, r) => a + r[2], 0);
    $('#underway').innerHTML = !rows.length ? '<div class=empty>Nothing under construction.</div>' :
      `<table class=gt><thead><tr><th>Building</th><th>Kind</th><th class=num>Constructions</th><th class=num>Share</th></tr></thead><tbody>` +
      rows.map(r => { const c = IX.categories[IX.categoryIndex[r[1]]] || {name: r[1], color: '#9a9a96'};
        return `<tr class="grp flat"><td>${esc(r[0])}</td><td><i class=dot style="background:${c.color}"></i>${esc(c.name)}</td><td class=num>${r[2]}</td><td class=num>${(r[2] / total * 100).toFixed(0)}%</td></tr>`; }).join('') + '</tbody></table>';
    $('#underwaynote').textContent = `Constructions the ${IX.estates[e].name.toLowerCase()} have running in ${whereText()} in ${IX.saves[S.s].label}${scope(S.k).kind === 'size' || isCountry(S.k) ? ' (the world: this table is kept for the world and its regions only)' : ''}.`;
  }

  // ---------------------------------------------------------------- at the chosen save: privileges, plans, wealth gates
  async function atSave() {
    const e = estateOf('save');
    $('#seg-save').innerHTML = seg('save', PEOPLED);
    const est = IX.estates[e];
    const D = await loadSave(S.s);
    const sc = scope(S.k);
    const at = atScope();
    const priv = ((D.privileges || {})[at] || {})[String(e)] || [];
    $('#privnote').textContent = `Held by the ${est.name.toLowerCase()} of ${whereText()} in ${IX.saves[S.s].label}${sc.kind === 'size' || sc.kind === 'country' ? ' (the world: privileges are summed for the world and its regions only)' : ''}.`;
    $('#priv').innerHTML = !priv.length ? '<div class=empty>No privileges held.</div>' :
      `<table class=gt><thead><tr><th>Privilege</th><th class=num>Countries</th><th class=num title="of the countries with this estate">Share</th><th class=num title="of the people of the countries with this estate">People</th></tr></thead><tbody>` +
      priv.map(r => `<tr class="grp flat"><td>${esc(r[0])}</td><td class=num>${r[1]}</td><td class=num>${num(r[2])}%</td><td class=num>${num(r[3])}%</td></tr>`).join('') + '</tbody></table>';
    const plans = ((D.plans || {})[at] || {})[String(e)] || [];
    $('#plannote').textContent = `The building each estate plans next, ${whereText()}, ${IX.saves[S.s].label}.`;
    $('#plans').innerHTML = !plans.length ? '<div class=empty>No plans.</div>' :
      `<table class=gt><thead><tr><th>Building</th><th class=num>Estates planning it</th></tr></thead><tbody>` +
      plans.map(r => `<tr class="grp flat"><td>${esc(r[0])}</td><td class=num>${r[1]}</td></tr>`).join('') + '</tbody></table>';
    const g = est.gates || [];
    const wcol = 5 + IX.measures.findIndex(m => m.id === 'wealth_impact');
    const rows = D.rows.filter(r => r[4] === e && r[wcol] != null).filter(r => sc.kind === 'region' ? r[2] === S.k : sc.kind === 'size' ? r[3] === S.k : sc.kind === 'country' ? r[0] === S.k : true);
    const weight = r => S.w === 'w' ? r[1] : 1;
    const total = rows.reduce((a, r) => a + weight(r), 0);
    $('#gatenote').textContent = est.popName ? `Goods gated for ${est.popName.toLowerCase()} (the ${est.name.toLowerCase()}' largest pop type), with the share of ${sc.kind === 'country' ? 'this country' : 'the countries'} whose ${est.name.toLowerCase()} reach the gate in ${IX.saves[S.s].label}.` : '';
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
  function writeHash() {
    const cards = Object.entries(S.cards).map(([c, e]) => `${c}.${encodeURIComponent(IX.estates[e].id)}`).join(',');
    const h = `#k=${encodeURIComponent(scope(S.k).id)}&s=${S.s}&w=${S.w}&p=${S.per}&m=${encodeURIComponent(IX.measures[S.m].id)}&b=${S.bv}${cards ? '&e=' + cards : ''}`;
    if (location.hash !== h) history.replaceState(null, '', h);
  }
  function readHash() {
    const p = new URLSearchParams(location.hash.slice(1));
    if (p.has('k') && scopeIndex.has(p.get('k'))) S.k = scopeIndex.get(p.get('k'));
    if (p.has('s')) { const s = Number(p.get('s')); if (s >= 0 && s < IX.saves.length) S.s = s; }
    if (['w', 'n'].includes(p.get('w'))) S.w = p.get('w');
    if (['t', 'h'].includes(p.get('p'))) S.per = p.get('p');
    if (['g', 'n'].includes(p.get('b'))) S.bv = p.get('b');
    if (p.has('m')) { const m = IX.measures.findIndex(x => x.id === p.get('m')); if (m >= 0) S.m = m; }
    if (p.has('e')) for (const part of p.get('e').split(',')) { const [c, id] = part.split('.'); const e = IX.estates.findIndex(x => x.id === decodeURIComponent(id || '')); if (c && e >= 0) S.cards[c] = e; }
  }
  async function render() {
    writeHash();
    $('#save').value = String(S.s);
    $('#msel').value = String(S.m);
    document.querySelectorAll('#weight button').forEach(b => b.classList.toggle('on', b.dataset.w === S.w));
    document.querySelectorAll('#per button').forEach(b => b.classList.toggle('on', b.dataset.p === S.per));
    buildList();
    document.title = `${scope(S.k).name} · Estates · ${IX.run}`;
    $('#head').innerHTML = `<div class=ghead><div><h1>Estates · ${esc(scope(S.k).name)}</h1><div class=muted>${S.w === 'w' ? 'countries weighted by their people' : 'every country counts once'} · save ${esc(IX.saves[S.s].label)}${isCountry(S.k) ? ' · its own values against the world' : ''}</div></div></div>`;
    $('#glance').innerHTML = glance();
    overview();
    measureCards();
    ledger();
    await builds();
    await atSave();
  }
  async function init() {
    try { IX = await loadData('estates/index.js'); SUM = await loadData('estates/summary.js'); }
    catch (err) { $('#head').innerHTML = '<div class=empty>The estates data did not load. Open the page from the published site or over a local web server.</div>'; return; }
    IX.scopes.forEach((s, i) => scopeIndex.set(s.id, i));
    CROWN = IX.estates.findIndex(e => e.id === 'crown_estate');
    PEOPLED = IX.estates.map((e, i) => i).filter(i => i !== CROWN);
    S.s = IX.saves.length - 1;
    readHash();
    renderers.led = ledger; renderers.build = builds; renderers.save = atSave;
    $('#runname').textContent = `${IX.run} · ${IX.years[0]}–${IX.years[1]}`;
    $('#save').innerHTML = IX.saves.map((s, i) => `<option value="${i}">${esc(s.label)}</option>`).join('');
    $('#msel').innerHTML = IX.measures.map((m, i) => `<option value="${i}">${esc(m.name)}</option>`).join('');
    $('#save').addEventListener('change', e => { S.s = Number(e.target.value); render(); });
    $('#msel').addEventListener('change', e => { S.m = Number(e.target.value); writeHash(); overview(); });
    $('#prev').addEventListener('click', () => { if (S.s > 0) { S.s--; render(); } });
    $('#next').addEventListener('click', () => { if (S.s < IX.saves.length - 1) { S.s++; render(); } });
    document.querySelectorAll('#weight button').forEach(b => b.addEventListener('click', () => { S.w = b.dataset.w; render(); }));
    document.querySelectorAll('#per button').forEach(b => b.addEventListener('click', () => { S.per = b.dataset.p; writeHash(); document.querySelectorAll('#per button').forEach(x => x.classList.toggle('on', x.dataset.p === S.per)); ledger(); }));
    document.querySelectorAll('#bview button').forEach(b => b.addEventListener('click', () => { S.bv = b.dataset.v; writeHash(); builds(); }));
    $('#search').addEventListener('input', () => buildList());
    document.addEventListener('click', e => {
      const a = e.target.closest('.klist a[data-k]');
      if (a) { e.preventDefault(); S.k = Number(a.dataset.k); render(); window.scrollTo({top: 0}); return; }
      const b = e.target.closest('button[data-card]');
      if (b) { S.cards[b.dataset.card] = Number(b.dataset.e); writeHash(); (renderers[b.dataset.card] || render)(); }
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
  <section id=head></section>
  <section class=card><header><h3>The estates at the chosen save</h3></header><div class=table-wrap id=glance></div>
    <p class=caption>Every estate with people: the median of the countries that have it and, below, the range holding the middle 68 % of them
    (16 % to 84 %, about one sigma); a country: its own values. Land owners only; an estate without people in a country is left out there.
    Estate power is not written to the save (the game works it out when it shows it), so the estate's share of all estate income in its
    country stands for its weight.</p></section>
  <section class=card><header><h3>Every estate over the run</h3><select id=msel class=msel aria-label="Measure"></select></header>
    <div id=allest class=chart style="height:360px"></div>
    <p class=caption>The median of each estate for the measure picked (a country: its own values; a yes / no measure: its share).</p></section>
  <div id=measures></div>
  <div class=blockhead><h2>Money and building</h2></div>
  <section class=card><header><h3>Ledger over the run</h3><span id=seg-led></span><span class=seg id=per><button type=button data-p=t>Total</button><button type=button data-p=h>Per 1,000 of its people</button></span></header>
    <div class=cols2><div id=ledin class=chart style="height:360px"></div><div id=ledout class=chart style="height:360px"></div></div>
    <div id=ledgold class=chart style="height:280px"></div>
    <p class=caption>Last month's income (left) and spending (right) of the estate summed over the scope, in gold a month, stacked by line, and
    the gold it holds with its people. Taxable income is what its land and buildings earn under the crown's control; the untaxed income is
    what it earns where the crown has no control. Constructions and roads: what it pays for building (with the estates' own price
    multiplier); the upkeep of its buildings is a flat charge per building it owns.</p></section>
  <section class=card><header><h3>What it builds</h3><span id=seg-build></span><span class=seg id=bview><button type=button data-v=g>Gold a month</button><button type=button data-v=n>Constructions</button></span></header>
    <div id=build class=chart style="height:400px"></div>
    <p class=caption>By kind of building (the building's category in the game; roads, RGO expansions and settlement ranks on their own).
    Gold a month: an estate's ledger lines for constructions and roads and for investment in buildings (what it really paid, its price
    multiplier included), split in proportion to the constructions it has running at the save; the crown: the gold its running constructions
    paid, spread over their build time. Constructions: those running at each save. Saves are five years apart and a construction takes about
    a year, so these are samples of the building going on, not every level built. What an estate paid towards the crown's own
    buildings is not in its ledger; it is on the <a href="incentives.html">Incentives</a> page.</p>
    <h4>Built most over the run</h4><div id=buildtop class=chart style="height:300px"></div>
    <p class=caption>Constructions of each building seen running at the saves, summed over the run; colour: its kind.</p>
    <h4>Under construction at the chosen save</h4><div class=table-wrap id=underway></div><p class=caption id=underwaynote></p></section>
  <section class=card><header><h3>At the chosen save</h3><span id=seg-save></span></header>
    <div class=cols2>
      <div><h4>Privileges</h4><div class=table-wrap id=priv></div><p class=caption id=privnote></p></div>
      <div><h4>Planned next</h4><div class=table-wrap id=plans></div><p class=caption id=plannote></p></div>
    </div>
    <h4>Wealth gates</h4><div class=table-wrap id=gates></div><p class=caption id=gatenote></p></section>
</div>
</div>
<script src="{ECHARTS_URL}"></script>
<script>{LOADER_JS}{ESTATES_JS}</script>
</body></html>
"""
