/* Best Ball Bag Check - renders docs/data/site.json. No external libraries. */
'use strict';

const $ = (id) => document.getElementById(id);
const NS = 'http://www.w3.org/2000/svg';
let D = null;
const rendered = {};

// ------------------------------------------------------------------ formatting
const isNum = (v) => typeof v === 'number' && isFinite(v);
const f1 = (v) => (isNum(v) ? v.toFixed(1) : '–');
const f0 = (v) => (isNum(v) ? Math.round(v).toLocaleString() : '–');
const pct = (v, d = 1) => (isNum(v) ? v.toFixed(d) + '%' : '–');
const sgn = (v, d = 1) => (isNum(v) ? (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v).toFixed(d) : '–');
const money = (v) => (isNum(v) ? '$' + Math.round(v).toLocaleString() : '–');
const cssVar = (n) => getComputedStyle(document.documentElement).getPropertyValue(n).trim();

function el(tag, attrs = {}, kids = []) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (v == null) continue;
    if (k === 'text') e.textContent = v;
    else if (k === 'cls') e.className = v;
    else if (k.startsWith('on')) e.addEventListener(k.slice(2), v);
    else e.setAttribute(k, v);
  }
  for (const c of [].concat(kids)) if (c != null) e.append(c instanceof Node ? c : document.createTextNode(String(c)));
  return e;
}
// a caption that keeps its method detail folded: the short text, then "How this was worked out"
function capMore(target, short, more) {
  const box = typeof target === 'string' ? $(target) : target;
  box.replaceChildren(short + ' ', el('details', { cls: 'more' }, [el('summary', { text: 'How this was worked out' }), el('span', { cls: 'more-body', text: more })]));
  return box;
}
function svg(tag, attrs = {}, parent) {
  const e = document.createElementNS(NS, tag);
  for (const [k, v] of Object.entries(attrs)) if (v != null) e.setAttribute(k, v);
  if (parent) parent.append(e);
  return e;
}
function text(parent, x, y, s, attrs = {}) {
  const t = svg('text', Object.assign({ x, y }, attrs), parent);
  t.textContent = s;
  return t;
}

// ------------------------------------------------------------------ tooltip
const tip = () => $('tip');
function showTip(evt, title, rows) {
  const t = tip();
  t.replaceChildren();
  if (title) t.append(el('div', { cls: 't-title', text: title }));
  for (const r of rows) {
    const row = el('div', { cls: 't-row' });
    if (r.color) { const k = el('span', { cls: 't-key' }); k.style.background = r.color; row.append(k); }
    row.append(el('b', { text: r.value }));
    if (r.label) row.append(el('span', { text: r.label }));
    t.append(row);
  }
  t.style.display = 'block';
  const pad = 14;
  let x = evt.clientX + pad, y = evt.clientY + pad;
  const w = t.offsetWidth, h = t.offsetHeight;
  if (x + w > window.innerWidth - 8) x = evt.clientX - w - pad;
  if (y + h > window.innerHeight - 8) y = evt.clientY - h - pad;
  t.style.left = x + 'px';
  t.style.top = y + 'px';
}
const hideTip = () => { tip().style.display = 'none'; };

function legend(id, items) {
  const L = $(id);
  if (!L) return;
  L.replaceChildren();
  for (const it of items) {
    const i = el('i', { cls: it.kind || '' });
    if (it.kind !== 'dash') i.style.background = it.color;
    L.append(el('span', {}, [i, it.name]));
  }
}

function niceTicks(lo, hi, n = 5) {
  const span = hi - lo || 1;
  const step0 = Math.pow(10, Math.floor(Math.log10(span / n)));
  const err = (span / n) / step0;
  const step = step0 * (err >= 7.5 ? 10 : err >= 3.5 ? 5 : err >= 1.5 ? 2 : 1);
  const out = [];
  for (let v = Math.ceil(lo / step) * step; v <= hi + 1e-9; v += step) out.push(+v.toFixed(10));
  return out;
}

// ------------------------------------------------------------------ charts
/* Horizontal grouped bars. opts: cats[], series[{name,color,values[]}], fmt, ref{value,label}, tip(ci) */
function hbars(container, o) {
  const box = typeof container === 'string' ? $(container) : container;
  box.replaceChildren();
  const W = Math.max(box.clientWidth, 320);
  const ns = o.series.length;
  const barH = o.barH || (ns > 2 ? 10 : 14);
  const gap = 2;
  const rowH = ns * barH + (ns - 1) * gap + 12;
  const labelW = Math.min(o.labelW || 170, W * 0.38);
  const right = 54;
  const top = 6;
  const H = top + o.cats.length * rowH + 22;
  const vals = o.series.flatMap((s) => s.values).filter(isNum);
  let lo = Math.min(0, ...vals, o.ref ? o.ref.value : 0);
  let hi = Math.max(0, ...vals, o.ref ? o.ref.value : 0);
  if (o.domain) { lo = o.domain[0]; hi = o.domain[1]; }
  const ticks = niceTicks(lo, hi, 4);
  lo = Math.min(lo, ticks[0]); hi = Math.max(hi, ticks[ticks.length - 1]);
  const neg = lo < 0 ? 48 : 0; // room for value labels left of negative bars
  const x = (v) => labelW + neg + ((v - lo) / (hi - lo)) * (W - labelW - neg - right);
  const s = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': o.aria || 'bar chart' });
  for (const t of ticks) {
    svg('line', { x1: x(t), x2: x(t), y1: top, y2: H - 20, class: 'grid' }, s);
    text(s, x(t), H - 6, o.tickFmt ? o.tickFmt(t) : t, { 'text-anchor': 'middle' });
  }
  o.cats.forEach((c, ci) => {
    const y0 = top + ci * rowH + 6;
    text(s, labelW - 8, y0 + (rowH - 12) / 2 + 4, c, { 'text-anchor': 'end', class: 'cat' });
    o.series.forEach((se, si) => {
      const v = se.values[ci];
      if (!isNum(v)) return;
      const y = y0 + si * (barH + gap);
      const a = x(0), b = x(v);
      const xL = Math.min(a, b), w = Math.max(Math.abs(b - a), 1);
      const r = Math.min(4, w / 2, barH / 2);
      // rounded data end, square at baseline
      const d = v >= 0
        ? `M${xL},${y}h${w - r}a${r},${r} 0 0 1 ${r},${r}v${barH - 2 * r}a${r},${r} 0 0 1 -${r},${r}h-${w - r}z`
        : `M${xL + w},${y}h-${w - r}a${r},${r} 0 0 0 -${r},${r}v${barH - 2 * r}a${r},${r} 0 0 0 ${r},${r}h${w - r}z`;
      const p = svg('path', { d, fill: se.color, class: 'mark' }, s);
      const lab = (o.fmt || f1)(v);
      text(s, v >= 0 ? b + 5 : b - 5, y + barH / 2 + 4, lab, { 'text-anchor': v >= 0 ? 'start' : 'end', class: 'val' });
      const hit = svg('rect', { x: labelW, y: y - 1, width: W - labelW, height: barH + 2, class: 'hit' }, s);
      const on = (e) => {
        p.classList.add('hl');
        const rows = o.series.map((ss) => ({ color: ss.color, value: (o.fmt || f1)(ss.values[ci]), label: ss.name }));
        showTip(e, c, rows.concat(o.tip ? o.tip(ci) : []));
      };
      hit.addEventListener('pointermove', on);
      hit.addEventListener('pointerleave', () => { p.classList.remove('hl'); hideTip(); });
    });
  });
  svg('line', { x1: x(0), x2: x(0), y1: top, y2: H - 20, class: 'axis' }, s);
  if (o.ref) {
    svg('line', { x1: x(o.ref.value), x2: x(o.ref.value), y1: top - 2, y2: H - 20, class: 'ref' }, s);
    text(s, x(o.ref.value) + 4, top + 8, o.ref.label, { class: 'ref-label' });
  }
  box.append(s);
}

/* Vertical columns (histograms). opts: cats[], series[{name,color,values}], refs[{at (index, fractional ok), label}], xLabel, xLabelShort */
function columns(container, o) {
  const box = typeof container === 'string' ? $(container) : container;
  box.replaceChildren();
  const W = Math.max(box.clientWidth, 320);
  const H = o.height || 240;
  const L = 44, R = 12, T = 20, B = 34;
  const ns = o.series.length;
  const n = o.cats.length;
  const band = (W - L - R) / n;
  const bw = Math.min(24, (band - 2 * ns) / ns);
  const vals = o.series.flatMap((s) => s.values).filter(isNum);
  const hi = Math.max(...vals, 0) * 1.08 || 1;
  const ticks = niceTicks(0, hi, 4);
  const top = Math.max(hi, ticks[ticks.length - 1]);
  const y = (v) => T + (1 - v / top) * (H - T - B);
  const s = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': o.aria || 'column chart' });
  for (const t of ticks) {
    svg('line', { x1: L, x2: W - R, y1: y(t), y2: y(t), class: 'grid' }, s);
    text(s, L - 6, y(t) + 4, o.yFmt ? o.yFmt(t) : t.toLocaleString(), { 'text-anchor': 'end' });
  }
  const every = Math.ceil(n / Math.floor((W - L - R) / 46));
  o.cats.forEach((c, i) => {
    const cx = L + band * i + band / 2;
    if (i % every === 0) text(s, cx, H - B + 16, c, { 'text-anchor': 'middle' });
    o.series.forEach((se, si) => {
      const v = se.values[i];
      if (!isNum(v) || v <= 0) return;
      const x0 = cx - (ns * bw + (ns - 1) * 2) / 2 + si * (bw + 2);
      const h = y(0) - y(v);
      const r = Math.min(4, bw / 2, h);
      svg('path', { d: `M${x0},${y(0)}v-${h - r}a${r},${r} 0 0 1 ${r},-${r}h${bw - 2 * r}a${r},${r} 0 0 1 ${r},${r}v${h - r}z`, fill: se.color, class: 'mark' }, s);
    });
    const hit = svg('rect', { x: L + band * i, y: T, width: band, height: H - T - B, class: 'hit' }, s);
    hit.addEventListener('pointermove', (e) => showTip(e, o.tipTitle ? o.tipTitle(i) : c,
      o.series.map((se) => ({ color: se.color, value: (o.fmt || f0)(se.values[i]), label: se.name }))));
    hit.addEventListener('pointerleave', hideTip);
  });
  svg('line', { x1: L, x2: W - R, y1: y(0), y2: y(0), class: 'axis' }, s);
  (o.refs || []).forEach((rf, k) => {
    const xx = L + band * rf.at + band / 2;
    svg('line', { x1: xx, x2: xx, y1: T - 6, y2: y(0), class: 'ref' }, s);
    text(s, xx + (rf.left ? -4 : 4), T - 8 + k * 14, rf.label, { class: 'ref-label', 'text-anchor': rf.left ? 'end' : 'start' });
  });
  // o.xLabelShort: the label for a narrow chart (a phone), where the long one would be cut off
  const xl = o.xLabelShort && W < 560 ? o.xLabelShort : o.xLabel;
  if (xl) text(s, (L + W - R) / 2, H - 2, xl, { 'text-anchor': 'middle' });
  box.append(s);
}

/* Lines with crosshair. opts: x[], series[{name,color,values}], ref{value,label}, yFmt, fmt */
function lines(container, o) {
  const box = typeof container === 'string' ? $(container) : container;
  box.replaceChildren();
  const W = Math.max(box.clientWidth, 320);
  const H = o.height || 240;
  const L = 46, R = o.endLabels ? 96 : 16, T = 14, B = 30;
  const vals = o.series.flatMap((s) => s.values).filter(isNum).concat(o.ref ? [o.ref.value] : []);
  let lo = o.yMin != null ? o.yMin : Math.min(...vals);
  let hi = o.yMax != null ? o.yMax : Math.max(...vals);
  const pad = (hi - lo) * 0.08 || 1;
  if (o.yMin == null) lo -= pad;
  if (o.yMax == null) hi += pad;
  const ticks = niceTicks(lo, hi, 4);
  lo = Math.min(lo, ticks[0]);
  const xs = o.x;
  const x = (i) => L + (i / (xs.length - 1)) * (W - L - R);
  // invert: small values at the top (a place in a standings table)
  const y = (v) => T + (o.invert ? (v - lo) / (hi - lo) : 1 - (v - lo) / (hi - lo)) * (H - T - B);
  const s = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': o.aria || 'line chart' });
  for (const t of ticks) {
    if (t < lo || t > hi) continue;
    svg('line', { x1: L, x2: W - R, y1: y(t), y2: y(t), class: 'grid' }, s);
    text(s, L - 6, y(t) + 4, o.yFmt ? o.yFmt(t) : t, { 'text-anchor': 'end' });
  }
  xs.forEach((v, i) => text(s, x(i), H - 10, v, { 'text-anchor': 'middle' }));
  if (o.ref) {
    svg('line', { x1: L, x2: W - R, y1: y(o.ref.value), y2: y(o.ref.value), class: 'ref' }, s);
    text(s, L + 4, y(o.ref.value) - 5, o.ref.label, { class: 'ref-label' });
  }
  for (const se of o.series) {
    let d = '';
    se.values.forEach((v, i) => { if (isNum(v)) d += (d ? 'L' : 'M') + x(i) + ',' + y(v); });
    svg('path', { d, fill: 'none', stroke: se.color, 'stroke-width': 2, 'stroke-linejoin': 'round', 'stroke-linecap': 'round' }, s);
    const li = se.values.map(isNum).lastIndexOf(true);
    if (li >= 0) {
      svg('circle', { cx: x(li), cy: y(se.values[li]), r: 4, fill: se.color, stroke: cssVar('--surface'), 'stroke-width': 2 }, s);
      if (o.endLabels) text(s, x(li) + 8, y(se.values[li]) + 4, se.name, { class: 'val' });
    }
  }
  const cross = svg('line', { y1: T, y2: H - B, class: 'axis', visibility: 'hidden' }, s);
  const hit = svg('rect', { x: L, y: T, width: W - L - R, height: H - T - B, class: 'hit' }, s);
  hit.addEventListener('pointermove', (e) => {
    const rect = s.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * W;
    const i = Math.max(0, Math.min(xs.length - 1, Math.round(((px - L) / (W - L - R)) * (xs.length - 1))));
    cross.setAttribute('x1', x(i)); cross.setAttribute('x2', x(i)); cross.setAttribute('visibility', 'visible');
    showTip(e, (o.xName || '') + xs[i], o.series.map((se) => ({ color: se.color, value: (o.fmt || f1)(se.values[i]), label: se.name })));
  });
  hit.addEventListener('pointerleave', () => { cross.setAttribute('visibility', 'hidden'); hideTip(); });
  box.append(s);
}

/* Scatter with nearest-point hover. opts: points[{x,y,label,rows[]}], xLabel, yLabel, refX, refY */
function scatter(container, o) {
  const box = typeof container === 'string' ? $(container) : container;
  box.replaceChildren();
  const W = Math.max(box.clientWidth, 320);
  const H = o.height || 300;
  const L = 46, R = 14, T = o.yLabel ? 24 : 12, B = 40;
  const xsV = o.points.map((p) => p.x), ysV = o.points.map((p) => p.y);
  const xt = niceTicks(Math.min(...xsV, 0), Math.max(...xsV, 0), 5);
  const yt = niceTicks(Math.min(...ysV, 0), Math.max(...ysV, 0), 5);
  const [x0, x1] = [Math.min(xt[0], ...xsV), Math.max(xt[xt.length - 1], ...xsV)];
  const [y0, y1] = [Math.min(yt[0], ...ysV), Math.max(yt[yt.length - 1], ...ysV)];
  const x = (v) => L + ((v - x0) / (x1 - x0)) * (W - L - R);
  const y = (v) => T + (1 - (v - y0) / (y1 - y0)) * (H - T - B);
  const s = svg('svg', { viewBox: `0 0 ${W} ${H}`, role: 'img', 'aria-label': o.aria || 'scatter chart' });
  for (const t of xt) { svg('line', { x1: x(t), x2: x(t), y1: T, y2: H - B, class: 'grid' }, s); text(s, x(t), H - B + 16, (o.xFmt || String)(t), { 'text-anchor': 'middle' }); }
  for (const t of yt) { svg('line', { x1: L, x2: W - R, y1: y(t), y2: y(t), class: 'grid' }, s); text(s, L - 6, y(t) + 4, (o.yFmt || String)(t), { 'text-anchor': 'end' }); }
  svg('line', { x1: x(0), x2: x(0), y1: T, y2: H - B, class: 'axis' }, s);
  svg('line', { x1: L, x2: W - R, y1: y(0), y2: y(0), class: 'axis' }, s);
  text(s, (L + W - R) / 2, H - 4, o.xLabel, { 'text-anchor': 'middle' });
  if (o.yLabel) text(s, L - 40, 12, o.yLabel, {});
  const dots = o.points.map((p) => svg('circle', { cx: x(p.x), cy: y(p.y), r: 4.5, fill: p.color || cssVar('--s1'), stroke: cssVar('--surface'), 'stroke-width': 2, 'fill-opacity': 0.85 }, s));
  // direct labels: skip any that would collide with one already placed or run off the plot
  const placed = [];
  (o.labels || []).forEach((i) => {
    const p = o.points[i], lab = p.short || p.label;
    const w = lab.length * 6.2, h = 12;
    const cands = [[7, -6, 'start'], [-7, -6, 'end'], [7, 14, 'start'], [-7, 14, 'end']];
    for (const [dx, dy, anchor] of cands) {
      const tx = x(p.x) + dx, ty = y(p.y) + dy;
      const bx = anchor === 'end' ? tx - w : tx, by = ty - h + 2;
      if (bx < L || bx + w > W - R || by < T - 2 || by + h > H - B) continue;
      if (placed.some((q) => bx < q.x + q.w && bx + w > q.x && by < q.y + q.h && by + h > q.y)) continue;
      placed.push({ x: bx, y: by, w, h });
      text(s, tx, ty, lab, { class: 'val', 'text-anchor': anchor });
      break;
    }
  });
  const hit = svg('rect', { x: L, y: T, width: W - L - R, height: H - T - B, class: 'hit' }, s);
  let last = -1;
  hit.addEventListener('pointermove', (e) => {
    const rect = s.getBoundingClientRect();
    const px = ((e.clientX - rect.left) / rect.width) * W, py = ((e.clientY - rect.top) / rect.height) * H;
    let best = -1, bd = 1e9;
    o.points.forEach((p, i) => { const d = (x(p.x) - px) ** 2 + (y(p.y) - py) ** 2; if (d < bd) { bd = d; best = i; } });
    if (last >= 0) dots[last].setAttribute('r', 4.5);
    if (best >= 0 && bd < 40 * 40) { dots[best].setAttribute('r', 7); last = best; showTip(e, o.points[best].label, o.points[best].rows); }
    else { hideTip(); last = -1; }
  });
  hit.addEventListener('pointerleave', () => { if (last >= 0) dots[last].setAttribute('r', 4.5); hideTip(); });
  box.append(s);
}

// ------------------------------------------------------------------ tables
/* cols: [{k,label,fmt,num,title,cls(row)}]; o.pinLast(row): rows kept at the bottom whatever the sort (a total row) */
function table(container, o) {
  const box = typeof container === 'string' ? $(container) : container;
  const state = o._state || { key: o.sort, desc: o.desc !== false };
  o._state = state;
  const draw = () => {
    box.replaceChildren();
    let rows = o.pinLast ? o.rows.filter((r) => !o.pinLast(r)) : o.rows.slice();
    const pinned = o.pinLast ? o.rows.filter((r) => o.pinLast(r)) : [];
    if (state.key) {
      const col = o.cols.find((c) => c.k === state.key);
      const val = col && col.sortVal ? col.sortVal : (r) => r[state.key];
      rows.sort((a, b) => {
        const va = val(a), vb = val(b);
        if (va == null && vb == null) return 0;
        if (va == null) return 1;
        if (vb == null) return -1;
        return (va > vb ? 1 : va < vb ? -1 : 0) * (state.desc ? -1 : 1);
      });
    }
    const total = rows.length;
    if (o.limit && rows.length > o.limit) rows = rows.slice(0, o.limit);
    rows = rows.concat(pinned);
    const tbl = el('table', { cls: 'data' });
    const thead = el('thead');
    const htr = el('tr');
    for (const c of o.cols) {
      const th = el('th', { cls: c.num ? 'num' : '', title: c.title || null, text: c.label, scope: 'col' });
      if (state.key === c.k) th.setAttribute('aria-sort', state.desc ? 'descending' : 'ascending');
      th.addEventListener('click', () => {
        if (state.key === c.k) state.desc = !state.desc; else { state.key = c.k; state.desc = !!c.num; }
        draw();
      });
      htr.append(th);
    }
    thead.append(htr);
    const tb = el('tbody');
    for (const r of rows) {
      const tr = el('tr', { cls: (o.rowCls ? o.rowCls(r) : '') + (o.onRow ? ' clickable' : '') + (o.pinLast && o.pinLast(r) ? ' total' : '') });
      if (o.onRow) tr.addEventListener('click', () => o.onRow(r));
      for (const c of o.cols) {
        const v = c.fmt ? c.fmt(r[c.k], r) : r[c.k];
        const td = el('td', { cls: (c.num ? 'num ' : '') + (c.cls ? c.cls(r) : '') });
        if (v instanceof Node) td.append(v); else td.textContent = v == null ? '–' : v;
        tr.append(td);
      }
      tb.append(tr);
    }
    tbl.append(thead, tb);
    const wrap = el('div', { cls: 'tbl-wrap' }, tbl);
    if (o.maxH) wrap.style.maxHeight = o.maxH + 'px';
    box.append(wrap);
    if (o.limit && total > o.limit) box.append(el('div', { cls: 'tbl-foot', text: `Showing ${o.limit} of ${total} rows. Use search or sort to find others.` }));
    else if (o.foot) box.append(el('div', { cls: 'tbl-foot', text: o.foot }));
  };
  draw();
  return { redraw: (rows) => { if (rows) o.rows = rows; draw(); } };
}
const advCell = (v) => el('span', { cls: v ? 'adv-yes' : 'adv-no', text: v ? '✓ Advanced' : '✗ Out' });
const signCell = (v, d = 1) => el('span', { cls: isNum(v) ? (v > 0 ? 'up' : v < 0 ? 'down' : '') : '', text: sgn(v, d) });
// a team code (P053-01, U045) as a link to its page on the Teams tab; plain text when the code has no page
// (earlier seasons' D25- / U25- codes). Clicking it never also fires the row's own click.
function teamCodeLink(code, label) {
  if (!code) return '–';
  if (!teamCodeLink.codes && typeof teamList === 'function' && D) teamCodeLink.codes = new Set(teamList().map((t) => t.code));
  if (!teamCodeLink.codes || !teamCodeLink.codes.has(code)) return label || code;
  return el('a', { href: '#teams/' + code, cls: 'team-link', text: label || code, title: 'Open this team\'s page',
    onclick: (e) => { if (e && e.preventDefault) e.preventDefault(); if (e && e.stopPropagation) e.stopPropagation(); pushHash('#teams/' + code); openTeam(code); } });
}
// a link (not a tab button) adds a step to the browser history, so Back returns to where you clicked it
// a tab's address. The 2026 season's own page is #2026: #overview was the page's own address on every visit until
// 2026-12-24, so a link or bookmark to it takes the landing rule instead (tabOfHash gives '')
const HASH = { overview: '2026' };
const hashOf = (t) => '#' + (HASH[t] || t);
const tabOfHash = (h) => Object.keys(HASH).find((t) => HASH[t] === h) || (HASH[h] ? '' : h);
// open a tab as a step Back can return to (in-page links; the tab row itself only replaces the address)
function openTab(t) { pushHash(hashOf(t)); activate(t); }
function pushHash(h) {
  if (typeof history !== 'undefined' && history.pushState && typeof location !== 'undefined' && location.hash !== h) history.pushState(null, '', h);
}
// open a tab, then scroll to one of its parts once it has drawn (some tabs load their data first)
function goTo(tab, id) {
  activate(tab);
  if (!id) return;
  let n = 0;
  const go = () => { const t = $(id); if (t && t.scrollIntoView) t.scrollIntoView({ behavior: 'smooth', block: 'start' }); else if (!t && ++n < 40) setTimeout(go, 100); };
  go();
}
// "On this tab": links to each part of a long tab, built from the page once it is drawn. Groups start at each
// h2.site-head (the first group is o.first); a card links by its h3 title, a section of its own by its h3.sub-head.
// o: { first, short: {title: shorter name}, ids: {title: id}, prefix (for new ids), tab, label(title) }
function sectionNav(nav, box, o = {}) {
  const short = o.short || {}, ids = o.ids || {}, pre = o.prefix || 'sec';
  const groups = [{ label: o.first || '', links: [] }];
  let g = groups[0], n = 0;
  for (const node of box.children) {
    if (node === nav || !node.matches) continue;
    if (node.matches('h2.site-head')) { g = { label: node.textContent, links: [] }; groups.push(g); continue; }
    const card = node.matches('div.card');
    const h = card ? node.querySelector('h3') : node.querySelector ? node.querySelector('h3.sub-head') : null;
    if (!h || !h.textContent) continue;
    const target = card ? node : h;
    if (!target.id) target.id = ids[h.textContent] || `${pre}-${++n}`;
    const t = o.label ? o.label(h.textContent) : h.textContent;
    g.links.push([short[t] || t, target.id]);
  }
  nav.replaceChildren(...groups.filter((x) => x.links.length).map((x) => el('div', { cls: 'jump' }, [x.label ? el('span', { cls: 'jump-k', text: x.label }) : null,
    ...x.links.map(([t, id]) => el('a', { href: o.tab ? hashOf(o.tab) : '#', 'data-jump': id, text: t }))])));
  return nav;
}
// a link with data-jump="id" scrolls to that part of the page (it opens a folded section on the way)
if (document.addEventListener) {
  document.addEventListener('click', (e) => {
    const a = e.target && e.target.closest ? e.target.closest('a[data-jump]') : null;
    if (!a) return;
    e.preventDefault();
    const t = $(a.getAttribute('data-jump'));
    if (!t) return;
    const f = t.closest ? t.closest('details') : null;
    if (f && !f.open) f.open = true;
    if (t.scrollIntoView) t.scrollIntoView({ behavior: 'smooth', block: 'start' });
  });
}
// an in-page link to a tab (and a part of it)
const tabLink = (tab, textOrKids, id, cls) => el('a', { href: hashOf(tab), cls: cls || null, onclick: (e) => { if (e && e.preventDefault) e.preventDefault(); pushHash(hashOf(tab)); goTo(tab, id); } }, textOrKids);

function searchBox(container, placeholder, onInput, extra = []) {
  const c = $(container);
  c.replaceChildren();
  const inp = el('input', { type: 'search', placeholder, 'aria-label': placeholder });
  inp.addEventListener('input', () => onInput());
  c.append(inp, ...extra);
  return inp;
}
function posSelect(onChange) {
  const s = el('select', { 'aria-label': 'Position' }, ['All', 'QB', 'RB', 'WR', 'TE'].map((p) => el('option', { value: p, text: p === 'All' ? 'All positions' : p })));
  s.addEventListener('change', onChange);
  return s;
}
const norm = (s) => String(s || '').toLowerCase().normalize('NFKD').replace(/[^\w\s-]/g, '').replace(/-/g, ' ')
  .replace(/\b(jr|sr|ii|iii|iv|v)\b/g, '').replace(/\s+/g, ' ').trim();

// ------------------------------------------------------------------ tabs
const TABS = {};
// The site's three parts and their tabs, in the order of each part's tab row (index.html's nav.tabs .tab-set lists the
// same; the smoke test checks they agree). Sweat: this year's playoff weeks. 2026 season: how the year got there.
// History: every season since 2024. The first tab of a part is where its button lands (Sweat: the newest week shown).
const SECTIONS = {
  sweat: ['w17', 'w16', 'w15'],
  season: ['overview', 'teams', 'why', 'field', 'expected', 'season', 'exposures', 'pods', 'ud'],
  history: ['history', 'seasons', 'fame', 'playoffs'],
  about: ['method'],
};
const SECTION_NAME = { sweat: 'Sweat', season: '2026 season', history: 'History', about: 'Method' };
const sectionOf = (tab) => Object.keys(SECTIONS).find((s) => SECTIONS[s].includes(tab)) || 'season';
const secLast = {};     // the tab last open in each part, so its button returns there
const tabShown = (t) => { const b = document.querySelector && document.querySelector(`nav.tabs button[data-tab="${t}"]`); return !b || !b.hidden; };
const sectionFirst = (sec) => SECTIONS[sec].find((t) => TABS[t] && tabShown(t)) || SECTIONS[sec][0];
// the header for a tab: its part pressed, its row showing, the tab selected
function markTab(name) {
  showSection(sectionOf(name));
  document.querySelectorAll('nav.tabs button').forEach((b) => b.setAttribute('aria-selected', b.dataset.tab === name ? 'true' : 'false'));
}
function showSection(sec) {
  document.querySelectorAll('button.sec-btn').forEach((b) => b.setAttribute('aria-pressed', b.dataset.sec === sec ? 'true' : 'false'));
  document.querySelectorAll('nav.tabs .tab-set').forEach((s) => { s.hidden = s.dataset.sec !== sec; });
}
// a tab row wider than the screen scrolls sideways: keep the open tab in view, and fade the edge while more is to the right
function tabRowView() {
  const nav = document.querySelector('nav.tabs');
  if (!nav || typeof nav.scrollWidth !== 'number' || !nav.getBoundingClientRect) return;
  const b = [...nav.querySelectorAll('button')].find((x) => x.getAttribute('aria-selected') === 'true');
  if (b && nav.scrollWidth > nav.clientWidth) {
    const dx = b.getBoundingClientRect().left - nav.getBoundingClientRect().left;
    if (dx < 0 || dx + b.offsetWidth > nav.clientWidth) nav.scrollLeft += dx - 16;
  }
  nav.classList.toggle('more', nav.scrollLeft + nav.clientWidth < nav.scrollWidth - 4);
}
const tabTitle = (name) => {
  const b = document.querySelector && document.querySelector(`nav.tabs button[data-tab="${name}"]`);
  const t = b && b.textContent ? b.textContent.trim() : '';
  const sec = SECTION_NAME[sectionOf(name)];
  return (t && t !== 'At a glance' ? t : sec) + ' · Best Ball Bag Check';
};
const tabScroll = {};   // where each tab was scrolled to, so switching back returns there
// the tabs keep their own scroll (above); the browser's restore on Back would land on another tab's spot
if (typeof history !== 'undefined' && 'scrollRestoration' in history) history.scrollRestoration = 'manual';
// o.keepUrl: leave the address alone (the landing tab, so a bookmark of the bare address keeps landing by the rule)
function activate(name, o = {}) {
  const was = document.querySelector('section.tab.active');
  const from = was ? was.id.slice(4) : null;
  const moving = from !== name && typeof window.scrollY === 'number';
  if (moving && from) tabScroll[from] = window.scrollY;
  secLast[sectionOf(name)] = name;
  markTab(name);
  document.querySelectorAll('section.tab').forEach((s) => s.classList.toggle('active', s.id === 'tab-' + name));
  // a tab opened before site.json is in is drawn by boot() once it is
  if (!rendered[name] && TABS[name] && D) { TABS[name](); rendered[name] = true; }
  // keep a deeper link (#teams/P053-01) that the tab just set
  if (!o.keepUrl && !String(location.hash).startsWith(hashOf(name) + '/')) history.replaceState(null, '', hashOf(name));
  if (typeof document.title === 'string') document.title = tabTitle(name);
  setHdr();
  tabRowView();
  if (moving && typeof window.scrollTo === 'function') window.scrollTo(0, tabScroll[name] || 0);
}
// the sticky header's height (it changes with the part: the 2026 row can wrap), for the scroll offsets in style.css
function setHdr() {
  const h = document.querySelector('header.top'), t = document.querySelector('.title-row'), r = document.documentElement;
  if (!h || !h.offsetHeight || !r.style || typeof r.style.setProperty !== 'function') return;
  const away = t && t.offsetHeight ? t.offsetHeight + (t.offsetTop || 0) : 0;   // the title row scrolls away; the parts and tabs stay
  r.style.setProperty('--hdr-top', -away + 'px');
  r.style.setProperty('--hdr', (h.offsetHeight - away) + 'px');
}
// a part's button: back to the tab last open in it, else its first tab
function openSection(sec) {
  const cur = document.querySelector('section.tab.active');
  if (cur && sectionOf(cur.id.slice(4)) === sec && tabShown(cur.id.slice(4))) return;
  const t = secLast[sec] && tabShown(secLast[sec]) ? secLast[sec] : sectionFirst(sec);
  openTab(t);
}
// a tab that isn't showing (Week 17 before week17.json exists) opens its part's first tab instead
const shownOr = (t) => (tabShown(t) ? t : sectionFirst(sectionOf(t)));
// where the page opens with no address: the Sweat part's newest week while this year's playoffs are on (w16.js
// lateLanding), else the 2026 season
let LANDING = 'overview';
// redraw the charts when the page gets wider or narrower; phones also fire resize when the address bar
// slides in and out while scrolling, which must not redraw (and reset) the tab
let resizeT = null, resizeW = typeof window.innerWidth === 'number' ? window.innerWidth : null;
window.addEventListener('resize', () => {
  clearTimeout(resizeT);
  resizeT = setTimeout(() => {
    setHdr();
    tabRowView();
    if (window.innerWidth === resizeW) return;
    resizeW = window.innerWidth;
    const active = document.querySelector('section.tab.active');
    if (!active) return;
    const name = active.id.slice(4);
    if (TABS[name]) TABS[name]();
  }, 200);
});
// links written as #tab or #teams/CODE anywhere on the page (or typed into the address bar) open that tab
window.addEventListener('hashchange', () => {
  if (!D) return;
  const [raw, code] = String(location.hash).slice(1).split('/');
  const tab = tabOfHash(raw);
  if (tab === 'teams' && code && typeof openTeam === 'function') openTeam(code);
  else if (!tab) activate(LANDING, { keepUrl: true });
  else if (TABS[tab]) activate(shownOr(tab));
});

// ------------------------------------------------------------------ OVERVIEW
TABS.overview = () => {
  const h = D.head;
  const C = { me: cssVar('--s1'), field: cssVar('--s2'), exp: cssVar('--s3') };
  // where to go: the round being played first, then the rest of the site
  const sh = $('start-here');
  if (sh) {
    const shown = (t) => [...document.querySelectorAll('nav.tabs button')].some((b) => b.dataset.tab === t && !b.hidden);
    const wk = shown('w17') ? 'w17' : 'w16';
    const live = [...document.querySelectorAll('nav.tabs button')].some((b) => b.dataset.tab === wk && b.classList.contains('ql-live'));
    const item = (tab, title, what, id, cls) => tabLink(tab, [el('b', { text: title }), what], id, cls);
    sh.replaceChildren(...[
      item(wk, `Sweat: week ${wk.slice(1)}${live ? ', live' : ''}`, el('span', { text: 'Your teams still alive, their chances, and who to root for in the games left.' }), null, live ? 'live' : null),
      item('teams', 'Teams', el('span', { text: 'Any team\'s season week by week: roster, pod, who carried it. Advancers show their entry ids.' })),
      item('why', 'Why we advanced', el('span', { text: 'Who carried your 2026 advances, and whose busts cost you.' })),
      item('field', 'Vs the field', el('span', { text: 'Your scores, builds, stacks and draft timing against the teams in your own pods.' })),
      item('season', 'Season story', el('span', { text: 'Round 1 week by week: when you pulled ahead, the close calls, who filled your lineups.' })),
      item('ud', 'Underdog', el('span', { text: 'Your real Underdog pods, round 1 and week 15, against the field.' })),
    ]);
    if (typeof drawSeasonGlance === 'function') drawSeasonGlance($('season-glance'));
  }
  const nWild = (D.my_teams || []).filter((t) => t.wild).length;
  const hero = $('hero');
  hero.replaceChildren(
    el('div', {}, [el('div', { cls: 'big', text: pct(h.my_rate) }), el('div', { cls: 'big-label', text: `${h.my_adv} of ${h.n_my} DraftKings teams advanced` })]),
    el('div', { cls: 'note' }, [
      nWild ? el('div', { text: `Advanced = top 2 of the pod. ${nWild} more went on as 3rd-place wildcards, so ${h.my_adv + nWild} played week 15.` }) : null,
      el('div', { text: `Field in the same pods: ${pct(h.field_rate)}. Random: 16.7%.` }),
      el('div', { text: `Draft-day expectation: ${pct(h.my_xadv)} (${f1(h.exp_adv)} teams), calibrated ${pct(h.my_xadv_cal)} (${f1(h.exp_adv_cal)}).` }),
      el('div', { text: `${sgn(h.adv_over_exp)} advances above the model, more than in ${pct(h.adv_pctile, 0)} of its simulated seasons.` }),
    ]));
  const tiles = [
    ['Expected advance rate', pct(h.my_xadv), `calibrated ${pct(h.my_xadv_cal)} · field ${pct(h.field_xadv)}`],
    ['Advances above expectation', sgn(h.adv_over_exp), `${h.my_adv} actual vs ${f1(h.exp_adv)} expected`],
    ['Avg points, weeks 1-14', f0(h.my_pts), `field ${f0(h.field_pts)} · expected ${f0(h.my_exp)}`],
    // the week 15 projection, while week 15 is played (after that the 2026 summary above has who is alive)
    h.w15_pending.length ? ['Week 15: expected pod wins', f1(h.exp_w15_wins), `of ${h.my_adv} advancers · top 2: ${f1(h.exp_w15_top2)}`] : null,
    h.ud_known ? ['Underdog: reached week 15', pct(h.ud_known_rate), `${h.ud_known_adv} of ${h.ud_known} exported teams` +
      (h.ud_alive_not_export ? ` (+${h.ud_alive_not_export} not exported = ${h.ud_alive})` : '') + ` · field ${pct(h.ud_base_rate)}`]
      : ['Underdog (estimated)', pct(h.ud_est_rate), `${f1(h.ud_est_adv)} of ${h.ud_teams} teams`],
    ['Entry fees (known)', money(h.fees), `${h.fees_known} of ${h.n_my} DraftKings teams`],
  ];
  const T = $('tiles');
  T.replaceChildren(...tiles.filter(Boolean).map(([l, v, d]) => el('div', { cls: 'tile' },
    [el('div', { cls: 'label', text: l }), el('div', { cls: 'value', text: v }), el('div', { cls: 'delta', text: d })])));

  // simulated distribution
  const dist = D.adv_dist;
  const lo = Math.max(0, h.adv_p5 - 15), hi = Math.min(dist.length - 1, Math.max(h.adv_p95 + 15, h.my_adv + 8));
  const cats = [], vals = [];
  const total = dist.reduce((a, b) => a + b, 0);
  const BIN = 4;
  const start = lo - (lo % BIN);
  for (let a = start; a <= hi; a += BIN) {
    let sv = 0;
    for (let i = a; i < a + BIN; i++) sv += dist[i] || 0;
    cats.push(String(a)); vals.push(100 * sv / total);
  }
  const at = (v) => (v - start) / BIN - 0.5;
  columns('ch-advdist', {
    cats, series: [{ name: 'share of simulated seasons', color: C.me, values: vals }], fmt: (v) => pct(v, 1), yFmt: (v) => v + '%',
    refs: [{ at: at(h.exp_adv), label: `model avg ${f1(h.exp_adv)}`, left: true }, { at: at(h.my_adv), label: `actual ${h.my_adv}` }],
    xLabel: 'DraftKings teams advanced (bins of 4)', tipTitle: (i) => `${cats[i]}-${+cats[i] + BIN - 1} teams advance`, height: 230,
  });

  // findings
  const P = D.players.filter((p) => p.my_n > 0);
  const carried = P.slice().sort((a, b) => b.pivotal - a.pivotal).slice(0, 4);
  const cost = P.slice().sort((a, b) => b.rescue - a.rescue).slice(0, 4);
  const fam = D.by.family.filter((r) => r.n >= 20).sort((a, b) => b.rate - a.rate);
  const bm = D.by.build.mine, bf = D.by.build.field;
  const gaps = bm.filter((r) => r.n >= 30).map((r) => ({ r, f: bf.find((x) => x.key === r.key) })).filter((x) => x.f)
    .sort((a, b) => (b.r.rate - b.f.rate) - (a.r.rate - a.f.rate));
  const wk = D.weekly.filter((w) => w.my_top2 != null);
  let jump = null;
  for (let i = 1; i < wk.length; i++) { const d = wk[i].my_top2 - wk[i - 1].my_top2; if (!jump || d > jump.d) jump = { w: wk[i].week, d }; }
  const F = $('findings');
  const li = (parts) => el('li', {}, parts);
  F.replaceChildren(
    li([el('b', { text: 'The draft got you part of the way. ' }), `On draft day the model had your teams at ${pct(h.my_xadv)} (${pct(h.my_xadv_cal)} calibrated), against ${pct(h.field_xadv)} for the field: an edge of about ${f1(h.my_xadv_cal - 16.7)}-${f1(h.my_xadv - 16.7)} points from value and builds. The season delivered the rest, up to ${pct(h.my_rate)}.`]),
    li([el('b', { text: 'Who carried you: ' }), carried.map((p) => `${p.name} (${p.pivotal} advances; your ${p.my_n} teams with him advanced ${pct(p.my_rate, 0)})`).join(', ') + '.']),
    li([el('b', { text: 'What cost you: ' }), cost.map((p) => `${p.name} (${p.rescue} teams, ${sgn(p.over, 0)} pts vs ADP)`).join(', ') + '.']),
    gaps.length ? li([el('b', { text: 'Best build vs the field: ' }), `${gaps[0].r.key}: you ${pct(gaps[0].r.rate)} on ${gaps[0].r.n} teams vs the field's ${pct(gaps[0].f.rate)} on ${gaps[0].f.n}.`]) : null,
    fam.length ? li([el('b', { text: 'By contest: ' }), `best ${fam[0].key} ${pct(fam[0].rate)} (${fam[0].adv}/${fam[0].n}), weakest ${fam[fam.length - 1].key} ${pct(fam[fam.length - 1].rate)} (${fam[fam.length - 1].adv}/${fam[fam.length - 1].n}).`]) : null,
    jump ? li([el('b', { text: 'When it happened: ' }), `${pct(wk[3].my_top2, 0)} of your teams were in an advancing spot after week 4, ${pct(wk[8].my_top2, 0)} after week 9, ${pct(wk[13].my_top2, 0)} at the end. The biggest one-week gain came in week ${jump.w} (${sgn(jump.d)} percentage points).`]) : null,
    el('li', { id: 'find-w15' }, [el('b', { text: 'Week 15: ' }), `${h.my_adv} teams alive. Against the advancers from your own pods they project ${f1(h.exp_w15_wins)} pod wins (${f1(h.exp_w15_top2)} top-2 finishes) once ${h.w15_pending.length ? h.w15_pending.join(' / ') + ' finish Monday' : 'the week ends'}.`]),
  );
  // week 15 is over: the real results (data/week15.json, read by w15_results.js) replace the projection
  if (!h.w15_pending.length && typeof loadW15Results === 'function') {
    loadW15Results().then((J) => {
      if (!J || !J.dk) return;
      const k = J.dk.head, u = J.ud ? J.ud.head : null;
      const f = $('find-w15');
      if (f) f.replaceChildren(el('b', { text: 'Week 15 (final): ' }),
        `your ${k.n} DraftKings teams won ${k.wins} groups and finished 2nd in ${k.seconds} (the page had projected ${f1(h.exp_w15_wins)} wins and ${f1(h.exp_w15_top2)} top-2 finishes). ` +
        `${k.adv} go on to week 16 (${k.wins} group wins + ${k.adv_second} 2nd-place tickets)` + (k.mill_wins ? '.' : ', none from the Millionaire.') +
        (u ? ` Underdog: ${u.adv} of ${u.n}.` : '') + ' ',
        el('a', { href: '#w15', text: 'Week 15 tab', onclick: (e) => { e.preventDefault(); openTab('w15'); } }), '.');
    });
  }

  // contest family
  const fr = D.by.family.slice().sort((a, b) => b.n - a.n);
  legend('lg-family', [{ name: 'Your actual advance rate', color: C.me }, { name: 'Draft-day expectation (xAdv)', color: C.exp }, { name: 'Random 16.7%', kind: 'dash' }]);
  hbars('ch-family', {
    cats: fr.map((r) => `${r.key} (${r.n})`), labelW: 300,
    series: [{ name: 'actual', color: C.me, values: fr.map((r) => r.rate) }, { name: 'xAdv', color: C.exp, values: fr.map((r) => r.xadv) }],
    fmt: (v) => pct(v), tickFmt: (v) => v + '%', ref: { value: 16.7, label: '16.7%' },
    tip: (i) => [{ value: `${fr[i].adv} of ${fr[i].n}`, label: 'advanced' }, { value: money(fr[i].fees), label: 'fees' }],
  });
  table('tb-family', {
    rows: fr, sort: 'n', cols: [
      { k: 'key', label: 'Contest family' }, { k: 'n', label: 'Teams', num: true }, { k: 'adv', label: 'Advanced', num: true },
      { k: 'rate', label: 'Adv %', num: true, fmt: (v) => pct(v) }, { k: 'xadv', label: 'xAdv %', num: true, fmt: (v) => pct(v) },
      { k: 'pts', label: 'Avg pts', num: true, fmt: f0 }, { k: 'over', label: 'Pts vs exp', num: true, fmt: (v) => signCell(v, 0) },
      { k: 'fees', label: 'Fees', num: true, fmt: money }],
  });
};

// ------------------------------------------------------------------ WHY
TABS.why = () => {
  const C = { me: cssVar('--s1'), field: cssVar('--s2'), exp: cssVar('--s3'), s4: cssVar('--s4'), bad: cssVar('--bad') };
  const P = D.players.filter((p) => p.my_n > 0);
  const top = P.filter((p) => p.pivotal > 0).sort((a, b) => b.pivotal - a.pivotal).slice(0, 15);
  hbars('ch-carried', {
    cats: top.map((p) => `${p.name} (${p.pos})`), series: [{ name: 'advances carried', color: C.me, values: top.map((p) => p.pivotal) }],
    fmt: f0, labelW: 190,
    tip: (i) => [{ value: `${top[i].my_adv}/${top[i].my_n}`, label: 'your teams with him advanced' }, { value: sgn(top[i].over, 0), label: 'pts vs ADP, wks 1-14' }],
  });
  const bot = P.filter((p) => p.rescue > 0).sort((a, b) => b.rescue - a.rescue).slice(0, 15);
  hbars('ch-cost', {
    cats: bot.map((p) => `${p.name} (${p.pos})`), series: [{ name: 'advances cost', color: C.field, values: bot.map((p) => p.rescue) }],
    fmt: f0, labelW: 190,
    tip: (i) => [{ value: `${bot[i].my_adv}/${bot[i].my_n}`, label: 'your teams with him advanced' }, { value: sgn(bot[i].over, 0), label: 'pts vs ADP, wks 1-14' }],
  });
  const groups = ['My advancers', 'My other teams', 'Field advancers', 'Field other teams'];
  const gcol = [C.me, C.field, C.exp, C.s4];
  const surplusChart = (dim, id, lg, order) => {
    const rows = D.surplus[dim];
    const keys = order || [...new Set(rows.map((r) => r.key))];
    legend(lg, groups.map((g, i) => ({ name: g, color: gcol[i] })));
    hbars(id, {
      cats: keys, labelW: 90,
      series: groups.map((g, i) => ({ name: g, color: gcol[i], values: keys.map((k) => (rows.find((r) => r.group === g && r.key === k) || {}).over) })),
      fmt: (v) => sgn(v, 0), tickFmt: (v) => (v > 0 ? '+' : '') + v,
    });
  };
  surplusChart('pos', 'ch-surplus-pos', 'lg-surplus', ['QB', 'RB', 'WR', 'TE']);
  surplusChart('band', 'ch-surplus-band', 'lg-surplus2', ['Picks 1-4', '5-8', '9-12', '13-16', '17-20']);

  const myRate = D.head.my_rate;
  let posF = 'All';
  const rowsFor = () => {
    const q = norm(inp.value);
    return P.filter((p) => (posF === 'All' || p.pos === posF) && (!q || norm(p.name).includes(q)))
      .map((p) => Object.assign({ lift: isNum(p.my_rate) && isNum(p.my_rate_wo) ? p.my_rate - p.my_rate_wo : null, net: p.pivotal - p.rescue }, p));
  };
  const ps = posSelect(() => { posF = ps.value; t.redraw(rowsFor()); });
  const inp = searchBox('ctl-why', 'Search players', () => t.redraw(rowsFor()), [ps]);
  const t = table('tb-why', {
    rows: rowsFor(), sort: 'my_n', cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' },
      { k: 'adp', label: 'ADP', num: true, fmt: f1, title: 'Average draft-day ADP across your pods' },
      { k: 'my_n', label: 'Your teams', num: true },
      { k: 'my_rate', label: 'Your adv %', num: true, fmt: (v) => pct(v), title: 'Advance rate of your teams holding him' },
      { k: 'lift', label: 'Lift', num: true, fmt: (v) => signCell(v), title: 'Your advance rate with him minus without him' },
      { k: 'field_rate', label: 'Field adv %', num: true, fmt: (v) => pct(v), title: 'Advance rate of field teams in your pods holding him' },
      { k: 'my_xadv', label: 'xAdv %', num: true, fmt: (v) => pct(v), title: 'Draft-day expected advance rate of your teams holding him' },
      { k: 'pts', label: 'Pts 1-14', num: true, fmt: f1 }, { k: 'exp', label: 'Exp', num: true, fmt: f1, title: 'ADP expectation' },
      { k: 'over', label: 'vs exp', num: true, fmt: (v) => signCell(v) },
      { k: 'my_counted', label: 'Counted/team', num: true, fmt: f1, title: 'Average points he scored inside your lineups (weeks 1-14)' },
      { k: 'pivotal', label: 'Carried', num: true, title: 'Your advancing teams that needed his surplus' },
      { k: 'rescue', label: 'Cost', num: true, title: 'Your non-advancing teams that advance if he hits his ADP' },
      { k: 'net', label: 'Net', num: true, fmt: (v) => signCell(v, 0) }],
    foot: `Your overall advance rate: ${pct(myRate)}.`,
  });
};

// ------------------------------------------------------------------ FIELD
TABS.field = () => {
  const C = { me: cssVar('--s1'), field: cssVar('--s2'), exp: cssVar('--s3') };
  const W = D.weekly;
  legend('lg-weekly', [{ name: 'Your teams', color: C.me, kind: 'line' }, { name: 'Field', color: C.field, kind: 'line' }]);
  lines('ch-weekly', { x: W.map((w) => w.week), xName: 'Week ', series: [{ name: 'Your teams', color: C.me, values: W.map((w) => w.my_avg) }, { name: 'Field', color: C.field, values: W.map((w) => w.field_avg) }] });
  const w14 = W.filter((w) => w.my_top2 != null);
  lines('ch-top2', { x: w14.map((w) => w.week), xName: 'After week ', series: [{ name: 'Your teams in the top 2', color: C.me, values: w14.map((w) => w.my_top2) }], ref: { value: 16.7, label: 'random 16.7%' }, yFmt: (v) => v + '%', fmt: (v) => pct(v), yMin: 0 });

  const dims = { build: 'RB build (first 6 picks by ADP)', stack: 'QB stack', qbs: 'Number of QBs', tes: 'Number of TEs', early_qb: 'Early QB', early_te: 'Early TE', shape: 'Roster shape (QB-RB-WR-TE)' };
  let cur = 'build';
  const seg = el('div', { cls: 'seg' }, Object.entries(dims).map(([k, v]) => el('button', { type: 'button', 'aria-pressed': k === cur ? 'true' : 'false', 'data-v': k, text: v.split(' (')[0] })));
  $('ctl-build').replaceChildren(seg);
  const drawBuild = () => {
    seg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.v === cur ? 'true' : 'false'));
    $('cap-build').textContent = dims[cur] + '. Bars show actual advance rates; the tooltip and table add the draft-day expectation.';
    const mine = D.by[cur].mine, field = D.by[cur].field;
    let keys = [...new Set(mine.map((r) => r.key).concat(field.map((r) => r.key)))];
    if (cur === 'shape') keys = mine.slice().sort((a, b) => b.n - a.n).slice(0, 12).map((r) => r.key);
    else keys.sort();
    const g = (arr, k) => arr.find((r) => r.key === k) || {};
    legend('lg-build', [{ name: 'Your teams', color: C.me }, { name: 'Field', color: C.field }, { name: 'Random 16.7%', kind: 'dash' }]);
    hbars('ch-build', {
      cats: keys.map((k) => `${k} (${g(mine, k).n || 0} / ${g(field, k).n || 0})`), labelW: 230,
      series: [{ name: 'Your teams', color: C.me, values: keys.map((k) => g(mine, k).rate) }, { name: 'Field', color: C.field, values: keys.map((k) => g(field, k).rate) }],
      fmt: (v) => pct(v), tickFmt: (v) => v + '%', ref: { value: 16.7, label: '16.7%' },
      tip: (i) => [{ value: pct(g(mine, keys[i]).xadv), label: 'your xAdv' }, { value: pct(g(field, keys[i]).xadv), label: 'field xAdv' }],
    });
    const rows = keys.map((k) => ({ key: k, mn: g(mine, k).n, mr: g(mine, k).rate, mx: g(mine, k).xadv, fn: g(field, k).n, fr: g(field, k).rate, fx: g(field, k).xadv }));
    table('tb-build', {
      rows, sort: 'mn', cols: [{ k: 'key', label: 'Group' }, { k: 'mn', label: 'Your teams', num: true }, { k: 'mr', label: 'Your adv %', num: true, fmt: (v) => pct(v) },
        { k: 'mx', label: 'Your xAdv %', num: true, fmt: (v) => pct(v) }, { k: 'fn', label: 'Field teams', num: true },
        { k: 'fr', label: 'Field adv %', num: true, fmt: (v) => pct(v) }, { k: 'fx', label: 'Field xAdv %', num: true, fmt: (v) => pct(v) }],
    });
  };
  seg.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => { cur = b.dataset.v; drawBuild(); }));
  drawBuild();

  // leverage scatter
  const pts = D.players.filter((p) => p.my_n >= 5).map((p) => ({
    x: p.my_exp - p.field_exp, y: p.all_rate - 16.67, label: `${p.name} (${p.pos}, ${p.team})`, p,
    rows: [{ value: `${pct(p.my_exp)} vs ${pct(p.field_exp)}`, label: 'your exposure vs field' }, { value: pct(p.all_rate), label: `advance rate of the ${p.all_n} teams holding him` },
      { value: isNum(p.my_rate) ? pct(p.my_rate) : '–', label: 'your teams with him' }, { value: sgn(p.over, 0), label: 'pts vs ADP' }],
  }));
  const lab = pts.map((p, i) => [i, Math.abs(p.x) * Math.abs(p.y)]).sort((a, b) => b[1] - a[1]).slice(0, 7).map((x) => x[0]);
  pts.forEach((p) => { p.short = p.p.name; });
  scatter('ch-lev', { points: pts, labels: lab, xLabel: 'Your exposure minus field exposure (pts)', yLabel: 'Advance rate vs 16.7% (pts)', xFmt: (v) => (v > 0 ? '+' : '') + v, yFmt: (v) => (v > 0 ? '+' : '') + v, height: 320 });

  // month
  const mm = D.by.month.mine, mf = D.by.month.field;
  const months = mm.map((r) => r.key);
  const g = (arr, k) => arr.find((r) => r.key === k) || {};
  legend('lg-month', [{ name: 'Your teams', color: C.me }, { name: 'Field', color: C.field }, { name: 'Random 16.7%', kind: 'dash' }]);
  hbars('ch-month', {
    cats: months.map((k) => `${k} (${g(mm, k).n})`), labelW: 110,
    series: [{ name: 'Your teams', color: C.me, values: months.map((k) => g(mm, k).rate) }, { name: 'Field', color: C.field, values: months.map((k) => g(mf, k).rate) }],
    fmt: (v) => pct(v), tickFmt: (v) => v + '%', ref: { value: 16.7, label: '16.7%' },
    tip: (i) => [{ value: pct(g(mm, months[i]).xadv), label: 'your xAdv' }],
  });
  table('tb-month', {
    rows: months.map((k) => ({ key: k, n: g(mm, k).n, r: g(mm, k).rate, x: g(mm, k).xadv, fr: g(mf, k).rate, fx: g(mf, k).xadv })), sort: 'key', desc: false,
    cols: [{ k: 'key', label: 'Month' }, { k: 'n', label: 'Your teams', num: true }, { k: 'r', label: 'Your adv %', num: true, fmt: (v) => pct(v) }, { k: 'x', label: 'Your xAdv %', num: true, fmt: (v) => pct(v) },
      { k: 'fr', label: 'Field adv %', num: true, fmt: (v) => pct(v) }, { k: 'fx', label: 'Field xAdv %', num: true, fmt: (v) => pct(v) }],
  });
  // seat
  const seat = D.by.seat.slice().sort((a, b) => +a.key - +b.key);
  hbars('ch-seat', {
    cats: seat.map((r) => `Seat ${r.key} (${r.n})`), labelW: 100, series: [{ name: 'Your adv %', color: C.me, values: seat.map((r) => r.rate) }],
    fmt: (v) => pct(v), tickFmt: (v) => v + '%', ref: { value: 16.7, label: '16.7%' }, tip: (i) => [{ value: pct(seat[i].xadv), label: 'xAdv' }],
  });
  const sm = D.by.stack_team.mine, sf = D.by.stack_team.field;
  table('tb-stack', {
    rows: sm.map((r) => ({ key: r.key, n: r.n, rate: r.rate, xadv: r.xadv, fn: g(sf, r.key).n, fr: g(sf, r.key).rate })), sort: 'n', maxH: 330,
    cols: [{ k: 'key', label: 'QB team' }, { k: 'n', label: 'Your stacks', num: true }, { k: 'rate', label: 'Your adv %', num: true, fmt: (v) => pct(v) },
      { k: 'xadv', label: 'xAdv %', num: true, fmt: (v) => pct(v) }, { k: 'fn', label: 'Field stacks', num: true }, { k: 'fr', label: 'Field adv %', num: true, fmt: (v) => pct(v) }],
  });
};

// ------------------------------------------------------------------ EXPECTED
TABS.expected = () => {
  const h = D.head;
  const C = { me: cssVar('--s1'), field: cssVar('--s2'), exp: cssVar('--s3') };
  const tiles = [
    ['Your xAdv (draft-day model)', pct(h.my_xadv), `${f1(h.exp_adv)} expected advances`],
    ['Your xAdv, calibrated', pct(h.my_xadv_cal), `${f1(h.exp_adv_cal)} expected · slope ${h.cal_slope}`],
    ['Field xAdv', pct(h.field_xadv), `calibrated ${pct(h.field_xadv_cal)}`],
    ['Actual', pct(h.my_rate), `${h.my_adv} advances`],
    ['Your points vs expectation', sgn(h.my_pts - h.my_exp, 1), `per team, weeks 1-14`],
    ['Field points vs expectation', sgn(h.field_pts - h.field_exp, 1), 'per team, weeks 1-14'],
  ];
  $('tiles-exp').replaceChildren(...tiles.map(([l, v, d]) => el('div', { cls: 'tile' }, [el('div', { cls: 'label', text: l }), el('div', { cls: 'value', text: v }), el('div', { cls: 'delta', text: d })])));
  const cb = D.calib.filter((c) => c.n >= 20);
  legend('lg-calib', [{ name: 'Model said', color: C.exp }, { name: 'Actually advanced', color: C.me }]);
  hbars('ch-calib', {
    cats: cb.map((c) => `xAdv ${c.bin} (${c.n})`), labelW: 140,
    series: [{ name: 'Model said', color: C.exp, values: cb.map((c) => c.xadv) }, { name: 'Actually advanced', color: C.me, values: cb.map((c) => c.actual) }],
    fmt: (v) => pct(v), tickFmt: (v) => v + '%', tip: (i) => [{ value: String(cb[i].mine_n), label: 'of them yours' }],
  });
  const ho = D.hist_over;
  const cats = ho.edges.slice(0, -1).map((e) => (e > 0 ? '+' : '') + e);
  const sm = ho.mine.reduce((a, b) => a + b, 0), sf = ho.field.reduce((a, b) => a + b, 0);
  legend('lg-over', [{ name: 'Your teams', color: C.me }, { name: 'Field', color: C.field }]);
  columns('ch-over', {
    cats, series: [{ name: 'Your teams', color: C.me, values: ho.mine.map((v) => 100 * v / sm) }, { name: 'Field', color: C.field, values: ho.field.map((v) => 100 * v / sf) }],
    fmt: (v) => pct(v), yFmt: (v) => v + '%', xLabel: 'Points over expectation (bins of 50)',
    tipTitle: (i) => `${ho.edges[i]} to ${ho.edges[i + 1]} pts`, refs: [{ at: ho.edges.indexOf(0) - 0.5, label: 'expected' }],
  });
  let posF = 'All', mineOnly = true;
  const rowsFor = () => {
    const q = norm(inp.value);
    return D.players.filter((p) => (posF === 'All' || p.pos === posF) && (!mineOnly || p.my_n > 0) && (!q || norm(p.name).includes(q)));
  };
  const ps = posSelect(() => { posF = ps.value; t.redraw(rowsFor()); });
  const cbx = el('input', { type: 'checkbox', checked: 'checked' });
  cbx.addEventListener('change', () => { mineOnly = cbx.checked; t.redraw(rowsFor()); });
  const inp = searchBox('ctl-ou', 'Search players', () => t.redraw(rowsFor()), [ps, el('label', {}, [cbx, 'Only players on my teams'])]);
  const t = table('tb-ou', {
    rows: rowsFor(), sort: 'over', cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' }, { k: 'adp', label: 'ADP', num: true, fmt: f1 },
      { k: 'pts', label: 'Pts 1-14', num: true, fmt: f1 }, { k: 'exp', label: 'Expected', num: true, fmt: f1 }, { k: 'over', label: 'Over / under', num: true, fmt: (v) => signCell(v) },
      { k: 'counted', label: 'Counted/team', num: true, fmt: f1, title: 'Average points inside the lineups of all teams holding him' },
      { k: 'my_exp', label: 'Your %', num: true, fmt: (v) => pct(v) }, { k: 'field_exp', label: 'Field %', num: true, fmt: (v) => pct(v) },
      { k: 'all_rate', label: 'Adv % (all teams)', num: true, fmt: (v) => pct(v) }],
  });
};

// ------------------------------------------------------------------ WEEK 15
TABS.w15 = () => {
  const h = D.head, w = D.w15;
  const C = { me: cssVar('--s1'), field: cssVar('--s2') };
  $('w15-warn').replaceChildren(
    el('b', { text: 'Real DraftKings week 15 pods are not public. ' }),
    `DraftKings shows round 2 groups only inside your account, and neither the exports nor public sites carry them. Below, each advancing team is compared with the ${w.n_field_adv + h.my_adv} advancers from your own pods, a sample of the same week 15 field. ` +
    (w.pending.length ? `Stats run through Sunday; ${w.pending.join(' and ')} play Monday night, so their players count at their ADP expectation for now.` : 'Week 15 is complete.'));
  const udBox = $('w15-ud');
  if (h.ud_alive) {
    udBox.style.display = '';
    udBox.replaceChildren(el('b', { text: 'Underdog week 15 pods are real. ' }),
      w.pending.length ? `bbmdb has every Underdog pod: ${h.ud_alive} of your teams are alive, ${h.ud_now} hold an advancing spot right now, and bbmdb expects ${f1(h.ud_w15_exp)} to advance (expected payout ${money(h.ud_ev)}). `
        : `bbmdb has every Underdog pod: ${h.ud_now} of your ${h.ud_alive} week 15 teams went on to week 16 (bbmdb had expected ${f1(h.ud_w15_exp)}). `,
      el('a', { href: '#ud', text: 'Open them on the Underdog tab', onclick: (e) => { e.preventDefault(); openTab('ud'); } }), '.');
  } else udBox.style.display = 'none';
  const tiles = [
    ['Teams alive in week 15', String(h.my_adv), `${pct(h.my_rate)} of ${h.n_my}`],
    ['Expected pod wins', f1(h.exp_w15_wins), '12-team pods, 1 advances'],
    ['Expected top-2 finishes', f1(h.exp_w15_top2), 'if 2 of 12 advance'],
    ['Avg week 15 score (projected)', f1(w.rows.reduce((a, r) => a + r.w15_proj, 0) / Math.max(w.rows.length, 1)), 'your advancers'],
  ];
  $('tiles-w15').replaceChildren(...tiles.map(([l, v, d]) => el('div', { cls: 'tile' }, [el('div', { cls: 'label', text: l }), el('div', { cls: 'value', text: v }), el('div', { cls: 'delta', text: d })])));
  const hh = w.hist;
  const sm = hh.mine.reduce((a, b) => a + b, 0) || 1, sf = hh.field.reduce((a, b) => a + b, 0) || 1;
  legend('lg-w15', [{ name: 'Your advancers', color: C.me }, { name: 'Field advancers', color: C.field }]);
  columns('ch-w15', {
    cats: hh.edges.slice(0, -1).map(String), series: [{ name: 'Your advancers', color: C.me, values: hh.mine.map((v) => 100 * v / sm) }, { name: 'Field advancers', color: C.field, values: hh.field.map((v) => 100 * v / sf) }],
    fmt: (v) => pct(v), yFmt: (v) => v + '%', xLabel: 'Week 15 points (projected)', tipTitle: (i) => `${hh.edges[i]}-${hh.edges[i + 1]} pts`,
  });
  table('tb-w15p', {
    rows: w.players.filter((p) => p.n >= 3), sort: 'n', maxH: 420, cols: [
      { k: 'name', label: 'Player', fmt: (v, r) => v + (r.pending ? ' *' : '') }, { k: 'pos', label: 'Pos' },
      { k: 'n', label: 'Your advancers', num: true }, { k: 'my_pct', label: 'Your %', num: true, fmt: (v) => pct(v, 0) }, { k: 'field_pct', label: 'Field %', num: true, fmt: (v) => pct(v, 0) },
      { k: 'w15', label: 'Wk 15 pts', num: true, fmt: f1 }, { k: 'bbm7_rate', label: 'BBM VII wk15 adv %', num: true, fmt: (v) => pct(v) }],
    foot: w.pending.length ? `* plays Monday (${w.pending.join(', ')}); week 15 points so far are 0.` : null,
  });
  table('tb-w15', {
    rows: w.rows, sort: 'p_win', onRow: (r) => openPod(r.pod, r.team), cols: [
      { k: 'team', label: 'Team', fmt: (v) => teamCodeLink(v) }, { k: 'contest', label: 'Contest' }, { k: 'w15', label: 'Wk 15 so far', num: true, fmt: f1 },
      { k: 'pending', label: 'Still to play', num: true }, { k: 'w15_proj', label: 'Projected', num: true, fmt: f1 },
      { k: 'pct', label: 'Beats % of advancers', num: true, fmt: (v) => pct(v, 0) }, { k: 'p_win', label: 'Win pod %', num: true, fmt: (v) => pct(v) },
      { k: 'p_top2', label: 'Top 2 %', num: true, fmt: (v) => pct(v) }, { k: 'top', label: 'Top scorers', fmt: (v) => v.join(', ') }],
  });
  drawSweat();
};

// who to root for in the games still to play (build/sweat.py)
function drawSweat() {
  const S = D.sweat, card = $('card-sweat');
  if (!card) return;
  if (!S || !S.games || !S.games.length) { card.style.display = 'none'; return; }
  card.style.display = '';
  const pr = S.props;
  $('cap-sweat').textContent = `${S.games.join(', ')}: still to play when this was built (${(S.built || '').replace('T', ' ').replace('Z', ' UTC')}). ` +
    `Every finished game is fixed; each player still to play gets a projection ` +
    (pr ? `from sportsbook props (median of the books, ${pr.updated.replace('T', ' ').slice(0, 16)} UTC, converted the FF Starters way; a player with no props is treated as inactive)` : 'from his 2026 points per game') +
    `, and ${S.n_sim.toLocaleString()} simulated finishes (teammates correlated) re-settle every pod. "Effect" is how much one standard deviation more from that player, everyone else unchanged, moves your expected advances (Underdog, real week 15 pods) ` +
    'and expected group wins (DraftKings, against the other advancers from your pods). Positive: root for him. Negative: your opponents have more of him than you do.';
  $('tiles-sweat').replaceChildren(...[
    ['Underdog: expected to advance', f1(S.ud_expected), `10-90% range ${f0(S.ud_p10)}-${f0(S.ud_p90)}`],
    ['DraftKings: expected group wins', f1(S.dk_expected), `10-90% range ${f1(S.dk_p10)}-${f1(S.dk_p90)}`],
  ].map(([l, v, d]) => el('div', { cls: 'tile' }, [el('div', { cls: 'label', text: l }), el('div', { cls: 'value', text: v }), el('div', { cls: 'delta', text: d })])));
  const rows = S.players.filter((x) => x.ud_mine + x.ud_opp + x.dk_mine + x.dk_field > 0)
    .map((x) => Object.assign({ root: Math.abs(x.total) < 0.02 ? '–' : x.total > 0 ? 'for' : 'against', abs: Math.abs(x.total) }, x));
  table('tb-sweat', {
    rows, sort: 'abs', maxH: 460,
    cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' },
      { k: 'src', label: 'Projection from', fmt: (v) => ({ props: 'props', season: '2026 avg', out: 'ruled out' }[v] || v) },
      { k: 'm_ud', label: 'Proj UD', num: true, fmt: f1 }, { k: 'root', label: 'Root' },
      { k: 'ud_mine', label: 'Your UD teams', num: true }, { k: 'ud_opp', label: 'UD opp teams', num: true },
      { k: 'ud_lev', label: 'UD effect', num: true, fmt: (v) => signCell(v, 2), title: 'Change in expected Underdog advances per +1 SD from him' },
      { k: 'dk_mine', label: 'Your DK teams', num: true }, { k: 'dk_field', label: 'DK field teams', num: true },
      { k: 'dk_lev', label: 'DK effect', num: true, fmt: (v) => signCell(v, 2), title: 'Change in expected DraftKings group wins per +1 SD from him' },
      { k: 'abs', label: 'Size', num: true, fmt: (v) => (isNum(v) ? v.toFixed(2) : '–'), title: 'Both effects together, ignoring sign: how much this player matters to you', sortVal: (r) => r.abs }],
  });
  $('cap-sweat-pods').textContent = 'Your Underdog week 15 pods that the rest of the week can swing, most uncertain first: your chance now and the players who move it most (positive = root for him).';
  table('tb-sweat-pods', {
    rows: S.ud_pods.map((x) => Object.assign({ swing: x.p_adv * (1 - x.p_adv), who: x.sweat.map(([n, v]) => `${n} ${v > 0 ? '+' : '−'}${Math.abs(100 * v).toFixed(0)}`).join(', ') }, x)),
    sort: 'swing', maxH: 360,
    cols: [{ k: 't', label: 'Tournament' }, { k: 'k', label: 'Spots', num: true }, { k: 'pts', label: 'Your pts', num: true, fmt: f1 },
      { k: 'line', label: 'Line now', num: true, fmt: f1 }, { k: 'p_adv', label: 'Your chance', num: true, fmt: (v) => pct(100 * v, 0) },
      { k: 'bbmdb_adv', label: 'bbmdb said', num: true, fmt: (v) => pct(100 * v, 0) }, { k: 'my_pending', label: 'Yours to play', fmt: (v) => v.join(', ') },
      { k: 'who', label: 'Swing players (pts of chance per +1 SD)' }, { k: 'swing', label: 'Swing', num: true, fmt: (v) => f1(100 * v) }],
  });
}

// ------------------------------------------------------------------ EXPOSURES
TABS.exposures = () => {
  let mode = 'dk', posF = 'All';
  const seg = $('seg-exp');
  const udBy = new Map(D.ud.players.map((p) => [norm(p.name), p]));
  const dkBy = new Map(D.players.filter((p) => p.my_n > 0).map((p) => [norm(p.name), p]));
  const nDK = D.head.n_my, nUD = D.head.ud_teams;
  const combined = () => {
    const keys = new Set([...dkBy.keys(), ...udBy.keys()]);
    return [...keys].map((k) => {
      const a = dkBy.get(k), b = udBy.get(k);
      const n = (a ? a.my_n : 0) + (b ? b.n : 0);
      return { name: (a || b).name, pos: (a || b).pos, team: (a || b).team, dk: a ? a.my_n : 0, ud: b ? b.n : 0, n, all_pct: 100 * n / (nDK + nUD), dk_pct: a ? a.my_exp : 0, ud_pct: b ? b.exp : 0 };
    });
  };
  const cfg = {
    dk: () => ({ rows: D.players.filter((p) => p.my_n > 0).map((p) => Object.assign({ diff: p.my_exp - p.field_exp }, p)), sort: 'my_n', cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' }, { k: 'my_n', label: 'Teams', num: true },
      { k: 'my_exp', label: 'Your %', num: true, fmt: (v) => pct(v) }, { k: 'field_exp', label: 'Field %', num: true, fmt: (v) => pct(v) },
      { k: 'diff', label: 'vs field', num: true, fmt: (v) => signCell(v) },
      { k: 'my_pick', label: 'Avg pick', num: true, fmt: f1, title: 'Your average pick (teams in the Sep 3 roster export)' },
      { k: 'adp', label: 'ADP', num: true, fmt: f1, title: 'Average draft-day ADP across your pods' },
      { k: 'my_value', label: 'Value', num: true, fmt: (v) => signCell(v), title: 'ADP minus your pick: + means you took him later than ADP' },
      { k: 'pts', label: 'Pts 1-14', num: true, fmt: f1 }, { k: 'over', label: 'vs exp', num: true, fmt: (v) => signCell(v) },
      { k: 'my_rate', label: 'Your adv %', num: true, fmt: (v) => pct(v) }, { k: 'field_rate', label: 'Field adv %', num: true, fmt: (v) => pct(v) }] }),
    ud: () => ({ rows: D.ud.players, sort: 'n', cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' }, { k: 'n', label: 'Teams', num: true },
      { k: 'exp', label: 'Your %', num: true, fmt: (v) => pct(v) }, { k: 'pick', label: 'Avg pick', num: true, fmt: f1 },
      { k: 'pts', label: 'UD pts 1-14', num: true, fmt: f1 }, { k: 'counted', label: 'Counted/team', num: true, fmt: f1 },
      { k: 'est', label: 'Est. adv %', num: true, fmt: (v) => pct(v), title: 'Average estimated advance chance of your UD teams holding him' },
      { k: 'dk_exp', label: 'DK %', num: true, fmt: (v) => pct(v) }, { k: 'bbm7_rate', label: 'BBM VII wk15 adv %', num: true, fmt: (v) => pct(v) }] }),
    all: () => ({ rows: combined(), sort: 'n', cols: [
      { k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' }, { k: 'n', label: 'Teams', num: true },
      { k: 'all_pct', label: `% of ${nDK + nUD}`, num: true, fmt: (v) => pct(v) }, { k: 'dk', label: 'DK teams', num: true }, { k: 'dk_pct', label: 'DK %', num: true, fmt: (v) => pct(v) },
      { k: 'ud', label: 'UD teams', num: true }, { k: 'ud_pct', label: 'UD %', num: true, fmt: (v) => pct(v) }] }),
  };
  let t = null, base = null;
  const rowsFor = () => {
    const q = norm(inp.value);
    return base.rows.filter((p) => (posF === 'All' || p.pos === posF) && (!q || norm(p.name).includes(q)));
  };
  const ps = posSelect(() => { posF = ps.value; t.redraw(rowsFor()); });
  const inp = searchBox('ctl-exp', 'Search players', () => t.redraw(rowsFor()), [ps]);
  const draw = () => {
    seg.querySelectorAll('button').forEach((b) => b.setAttribute('aria-pressed', b.dataset.v === mode ? 'true' : 'false'));
    base = cfg[mode]();
    t = table('tb-exp', { rows: rowsFor(), sort: base.sort, cols: base.cols });
  };
  seg.querySelectorAll('button').forEach((b) => b.addEventListener('click', () => { mode = b.dataset.v; draw(); }));
  draw();
};

// ------------------------------------------------------------------ PODS
const LINEUP = { Q: 1, R: 2, W: 3, T: 1 };
function bestBall(pts, pos) { // pts[], pos chars -> used bool[]
  const used = pts.map(() => false);
  const order = pts.map((_, i) => i).sort((a, b) => pts[b] - pts[a]);
  const take = { Q: 0, R: 0, W: 0, T: 0 };
  for (const i of order) { const p = pos[i]; if (LINEUP[p] && take[p] < LINEUP[p]) { take[p]++; used[i] = true; } }
  for (const i of order) { if (!used[i] && 'RWT'.includes(pos[i])) { used[i] = true; break; } }
  return used;
}
let podIndex = null;
function openPod(podId, teamId) {
  openTab('pods');   // from Week 15 or the Season story: a step Back returns to
  const sel = $('pod-select');
  sel.value = podId;
  drawPod(podId, teamId);
  $('pod-card').scrollIntoView({ behavior: 'smooth', block: 'start' });
}
function teamLabel(pod, t) {
  if (t.me) return 'You';
  const others = pod.teams.filter((x) => !x.me);
  return 'Opponent ' + (others.indexOf(t) + 1);
}
function drawPod(podId, teamId) {
  const C = { me: cssVar('--s1') };
  const pod = podIndex.get(podId);
  if (!pod) return;
  $('pod-meta').textContent = `${pod.contest} · drafted ${pod.date}` + (pod.seat ? ` · your seat ${pod.seat}` : '') + (pod.fee != null ? ` · $${pod.fee}` : '') + ` · ADP as of ${pod.adp_snapshot}`;
  const rows = pod.teams.map((t) => ({ t, label: teamLabel(pod, t), tot: t.tot, exp: t.exp, over: t.tot - t.exp, xadv: t.xadv, rank: t.rank, adv: t.adv, build: t.build, w15: t.w[14] }));
  table('tb-pod', {
    rows, sort: 'rank', desc: false, rowCls: (r) => (r.t.me ? 'me' : ''), onRow: (r) => { $('team-select').value = r.t.id; drawRoster(pod, r.t.id); },
    cols: [{ k: 'rank', label: '#', num: true }, { k: 'label', label: 'Team' }, { k: 'tot', label: 'Pts', num: true, fmt: f1 }, { k: 'exp', label: 'Exp', num: true, fmt: f0 },
      { k: 'over', label: 'vs exp', num: true, fmt: (v) => signCell(v, 0) }, { k: 'xadv', label: 'xAdv', num: true, fmt: (v) => pct(v, 0) },
      { k: 'adv', label: 'Result', fmt: advCell }, { k: 'build', label: 'Build' }, { k: 'w15', label: 'Wk 15', num: true, fmt: (v, r) => (r.adv ? f1(v) : '–') }],
  });
  // race vs cut line
  const me = pod.teams.find((t) => t.me);
  const cum = pod.teams.map((t) => { let s = 0; return t.w.slice(0, 14).map((v) => (s += v)); });
  const mi = pod.teams.indexOf(me);
  const margin = [];
  for (let k = 0; k < 14; k++) {
    const others = cum.filter((_, i) => i !== mi).map((c) => c[k]).sort((a, b) => b - a);
    margin.push(cum[mi][k] - others[1]);
  }
  legend('lg-race', [{ name: 'You minus the 2nd-best other team', color: C.me, kind: 'line' }]);
  lines('ch-race', { x: margin.map((_, i) => i + 1), xName: 'After week ', series: [{ name: 'margin', color: C.me, values: margin }], ref: { value: 0, label: 'cut line' }, fmt: (v) => sgn(v), height: 220 });
  const ts = $('team-select');
  ts.replaceChildren(...pod.teams.slice().sort((a, b) => a.rank - b.rank).map((t) => el('option', { value: t.id, text: `${teamLabel(pod, t)} (#${t.rank})` })));
  ts.value = teamId || me.id;
  ts.onchange = () => drawRoster(pod, ts.value);
  drawRoster(pod, ts.value);
}
function drawRoster(pod, teamId) {
  const t = pod.teams.find((x) => x.id === teamId);
  const P = t.p.map((i) => D.players[i]);
  const used = [];
  for (let k = 0; k < 15; k++) used.push(bestBall(P.map((p) => p.wk[k] || 0), t.pos.split('')));
  const rows = P.map((p, j) => {
    const r = { name: p.name, pos: p.pos, team: p.team, adp: p.adp, bye: p.bye };
    let tot = 0, cnt = 0, ex = 0;
    for (let k = 0; k < 15; k++) { r['w' + k] = p.wk[k]; r['u' + k] = used[k][j]; if (k < 14) { tot += p.wk[k] || 0; ex += p.xwk[k] || 0; if (used[k][j]) cnt += p.wk[k] || 0; } }
    Object.assign(r, { tot, cnt, ex, over: tot - ex });
    return r;
  });
  const wcols = [];
  for (let k = 0; k < 15; k++) {
    wcols.push({ k: 'w' + k, label: 'W' + (k + 1), num: true, fmt: (v, r) => (r.bye === k + 1 ? 'bye' : isNum(v) ? v.toFixed(1) : '–'),
      cls: (r) => (r.bye === k + 1 ? 'bye' : r['u' + k] ? 'counted' : 'bench') });
  }
  table('tb-roster', {
    rows, sort: 'adp', desc: false, maxH: 640,
    cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' }, { k: 'adp', label: 'ADP', num: true, fmt: f1 }]
      .concat(wcols, [{ k: 'tot', label: 'Pts 1-14', num: true, fmt: f1 }, { k: 'cnt', label: 'Counted', num: true, fmt: f1 },
        { k: 'ex', label: 'Exp', num: true, fmt: f1 }, { k: 'over', label: 'vs exp', num: true, fmt: (v) => signCell(v) }]),
    foot: 'Bold = in that week\'s best-ball lineup (QB, 2 RB, 3 WR, TE, FLEX). Week 15 counts only for advancing teams.',
  });
}
TABS.pods = () => {
  if (!podIndex) podIndex = new Map(D.pods.map((p) => [p.id, p]));
  let famF = 'All', advF = 'All';
  const rowsFor = () => {
    const q = (inp.value || '').toLowerCase();
    return D.my_teams.filter((t) => (famF === 'All' || t.family === famF) && (advF === 'All' || (advF === 'Advanced') === t.adv) &&
      (!q || (t.contest || '').toLowerCase().includes(q) || t.pod.toLowerCase().includes(q) || (t.stack || '').toLowerCase().includes(q)));
  };
  const fams = ['All', ...new Set(D.my_teams.map((t) => t.family))];
  const fs = el('select', { 'aria-label': 'Contest family' }, fams.map((f) => el('option', { value: f, text: f === 'All' ? 'All contests' : f })));
  fs.addEventListener('change', () => { famF = fs.value; t.redraw(rowsFor()); });
  const as = el('select', { 'aria-label': 'Result' }, ['All', 'Advanced', 'Out'].map((f) => el('option', { value: f, text: f === 'All' ? 'All results' : f })));
  as.addEventListener('change', () => { advF = as.value; t.redraw(rowsFor()); });
  const inp = searchBox('ctl-teams', 'Search contest, pod or stack team', () => t.redraw(rowsFor()), [fs, as]);
  const t = table('tb-teams', {
    rows: rowsFor(), sort: 'margin', maxH: 460, onRow: (r) => openPod(r.pod, r.team),
    cols: [{ k: 'team', label: 'Team', fmt: (v) => teamCodeLink(v), title: 'The team code is its pod (P330) and its number in the pod. Click the code for the team\'s page, the row for the pod' },
      { k: 'contest', label: 'Contest' }, { k: 'date', label: 'Drafted' }, { k: 'fee', label: 'Fee', num: true, fmt: money },
      { k: 'seat', label: 'Seat', num: true }, { k: 'tot', label: 'Pts', num: true, fmt: f1 }, { k: 'exp', label: 'Exp', num: true, fmt: f0 },
      { k: 'over', label: 'vs exp', num: true, fmt: (v) => signCell(v, 0) }, { k: 'rank', label: 'Rank', num: true }, { k: 'adv', label: 'Result', fmt: advCell },
      { k: 'margin', label: 'vs cut', num: true, fmt: (v) => signCell(v), title: 'Points above 3rd place (advancers) or behind 2nd place (others)' },
      { k: 'xadv', label: 'xAdv', num: true, fmt: (v) => pct(v, 0) }, { k: 'build', label: 'Build' },
      { k: 'stack', label: 'Stack', fmt: (v, r) => (v ? `${v} +${r.stack_n}` : '–') }, { k: 'weeks_top2', label: 'Wks in top 2', num: true },
      { k: 'w15_proj', label: 'Wk 15 proj', num: true, fmt: f1 }],
  });
  const sel = $('pod-select');
  if (!sel.options.length) {
    const mt = new Map(D.my_teams.map((t) => [t.pod, t]));
    sel.replaceChildren(...D.pods.map((p) => { const m = mt.get(p.id); return el('option', { value: p.id, text: `${p.id} · ${p.contest} · ${m.adv ? 'advanced' : 'rank ' + m.rank}` }); }));
    sel.addEventListener('change', () => drawPod(sel.value));
    const firstAdv = D.my_teams.find((t) => t.adv);
    sel.value = firstAdv ? firstAdv.pod : D.pods[0].id;
  }
  drawPod(sel.value, $('team-select').value || null);
};

// ------------------------------------------------------------------ UNDERDOG
TABS.ud = () => {
  const h = D.head, U = D.ud, R = U.real;
  const C = { me: cssVar('--s1'), field: cssVar('--s2'), exp: cssVar('--s3') };
  const tile = ([l, v, d]) => el('div', { cls: 'tile' }, [el('div', { cls: 'label', text: l }), el('div', { cls: 'value', text: v }), el('div', { cls: 'delta', text: d })]);
  const done = !h.w15_pending.length;        // week 15's games are all played
  if (R) {
    $('ud-lead').textContent = `Real Underdog results from bbmdb.com (fetched ${R.fetched.replace('T', ' ').replace('Z', ' UTC')}): ` +
      (done ? `your ${h.ud_alive} teams that played the week 15 round (${h.ud_now} went on to week 16), ` : `your ${h.ud_alive} teams still alive in the week 15 round, `) +
      'with their real pods, plus the round 1 result for every exported team. Underdog doesn\'t show pods in its exports, so before this the page could only estimate them.';
    $('tiles-ud').replaceChildren(...[
      [done ? 'Played week 15' : 'Alive in week 15', String(h.ud_alive), `${h.ud_alive - h.ud_alive_not_export} in your exposure exports, ${h.ud_alive_not_export} from other slates`],
      ['Reached week 15 (exported teams)', pct(h.ud_known_rate), `${h.ud_known_adv} of ${h.ud_known} · field in the same tournaments ${pct(h.ud_base_rate)}`],
      ['Above the field', sgn(h.ud_base_adv - h.ud_base_exp), `${h.ud_base_adv} vs ${f1(h.ud_base_exp)} at the field's rate`],
      done ? ['Reached week 16', String(h.ud_now), `of ${h.ud_alive} · bbmdb expected ${f1(h.ud_w15_exp)}`]
        : ['Advancing right now (wk 15)', String(h.ud_now), `of ${h.ud_alive} · bbmdb expects ${f1(h.ud_w15_exp)}`],
      [done ? 'Expected payout (bbmdb)' : 'Week 15 expected payout', money(h.ud_ev), done ? 'bbmdb\'s value of your teams at its last week 15 read' : 'bbmdb EV, summed over alive teams'],
      ['Round 1 in your real pods', `${h.ud_pod_adv} of ${h.ud_pod_known}`, `advanced (${pct(100 * h.ud_pod_adv / Math.max(h.ud_pod_known, 1))}) · opponents in the same pods ${pct(h.ud_opp_rate)}`],
    ].map(tile));
    drawUdW15(R);
    // round 1 calibration
    const cb = R.calib.filter((c) => c.n >= 5);
    legend('lg-udcal', [{ name: 'Estimate said', color: C.exp }, { name: 'Actually advanced', color: C.me }]);
    hbars('ch-udcal', {
      cats: cb.map((c) => `est ${c.b.replace(/[[\])]/g, '').split(', ').map((x) => Math.round(100 * x)).join('-')}% (${c.n})`), labelW: 130,
      series: [{ name: 'Estimate said', color: C.exp, values: cb.map((c) => 100 * c.est) }, { name: 'Actually advanced', color: C.me, values: cb.map((c) => 100 * c.real) }],
      fmt: (v) => pct(v), tickFmt: (v) => v + '%',
    });
    $('cap-udr1').textContent = `Your ${h.ud_known} exported teams, grouped by the estimate made before bbmdb's results: each team's weeks 1-14 score against stand-in opponents, with the number advancing per pod taken from bbmdb (it varies from 2 to 4 of 12). ` +
      `"Field %" is the share of all entries in the tournament that reached week 15.`;
  } else {
    $('ud-lead').textContent = 'The Underdog exports have your rosters but not your pods, so advance chances here are estimates.';
    $('tiles-ud').replaceChildren(...[
      ['Underdog teams (exposure exports)', String(h.ud_teams), '2026 Season + pre-NFL-draft slates'],
      ['Estimated advance rate', pct(h.ud_est_rate), `${f1(h.ud_est_adv)} estimated advances`],
      ['Round 1 in your real pods', `${h.ud_pod_adv} of ${h.ud_pod_known}`, `advanced (${pct(100 * h.ud_pod_adv / Math.max(h.ud_pod_known, 1))}) · opponents in the same pods ${pct(h.ud_opp_rate)}`],
    ].map(tile));
    ['card-udw15', 'card-udexp'].forEach((id) => { $(id).style.display = 'none'; });
  }
  table('tb-udt', {
    rows: U.by_tournament.map((x) => Object.assign({ rate: x.known ? 100 * x.adv / x.known : null }, x)), sort: 'n', maxH: 360,
    cols: [{ k: 'tournament', label: 'Tournament' }, { k: 'n', label: 'Teams', num: true }, { k: 'fee', label: 'Fee', num: true, fmt: money },
      { k: 'k', label: 'Adv / 12', num: true, title: 'Teams per 12-team pod that reach week 15 (from bbmdb)' },
      { k: 'adv', label: 'Reached', num: true }, { k: 'rate', label: 'Your %', num: true, fmt: (v) => pct(v) }, { k: 'base', label: 'Field %', num: true, fmt: (v) => pct(v) },
      { k: 'est', label: 'Estimate', num: true, fmt: f1 }],
  });
  // players on exported teams
  let posF = 'All';
  const inp = searchBox('udpl-ctl', 'Search players', () => drawPl(), [posSelect((e) => { posF = e.target.value; drawPl(); })]);
  if (R) {
    capMore('cap-udpl', `Your ${h.ud_teams} exported teams. "Adv %" is how often your teams with the player reached week 15 (your overall rate ${pct(h.ud_known_rate)}); "Lift" is that minus your rate without him.`,
      `"Adv %" counts the ${h.ud_known} teams with a known result. "Carried" counts your teams that advanced only because of him: without his points (lineups re-picked) they would have finished outside the advancing spots. ` +
      '"Opp %" and "Opp adv %" are the same player on the other 11 teams of your pods.');
  } else $('cap-udpl').textContent = 'Your exported Underdog teams.';
  const drawPl = () => {
    const q = norm(inp.value);
    table('tb-udpl', {
      rows: U.players.filter((p) => (posF === 'All' || p.pos === posF) && (!q || norm(p.name).includes(q))), sort: 'n', maxH: 420,
      cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' }, { k: 'n', label: 'Teams', num: true },
        { k: 'exp', label: 'UD %', num: true, fmt: (v) => pct(v) }, { k: 'dk_exp', label: 'DK %', num: true, fmt: (v) => pct(v) },
        { k: 'n_adv', label: 'Advanced', num: true }, { k: 'rate', label: 'Adv %', num: true, fmt: (v) => pct(v) },
        { k: 'lift', label: 'Lift', num: true, fmt: (v) => signCell(v) }, { k: 'carried', label: 'Carried', num: true, title: 'Your teams that would have missed without him' },
        { k: 'opp_pct', label: 'Opp %', num: true, fmt: (v) => pct(v), title: 'Share of opponent teams in your pods with him' },
        { k: 'opp_rate', label: 'Opp adv %', num: true, fmt: (v) => pct(v), title: 'Round 1 rate of opponent teams with him' },
        { k: 'est', label: 'Est. %', num: true, fmt: (v) => pct(v) }],
    });
  };
  drawPl();
  const bs = $('bb-select');
  const names = Object.keys(D.bbmdb);
  if (!bs.options.length) bs.replaceChildren(...names.map((n) => el('option', { value: n, text: `${n} (round ${D.bbmdb[n].stage})` })));
  const myUD = new Map(U.players.map((p) => [norm(p.name), p]));
  const drawBB = () => {
    const tb = D.bbmdb[bs.value];
    if (!tb) return;
    table('tb-bb', {
      rows: tb.rows.map((r) => Object.assign({ mine: (myUD.get(norm(r.name)) || {}).exp }, r)), sort: 'n', maxH: 420,
      cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'n', label: 'Teams in round', num: true, fmt: f0 }, { k: 'rate', label: 'Advancing %', num: true, fmt: (v) => pct(v) },
        { k: 'base', label: 'Base %', num: true, fmt: (v) => pct(v) }, { k: 'adp', label: 'Closing ADP', num: true, fmt: f1 }, { k: 'mine', label: 'Your UD %', num: true, fmt: (v) => pct(v) }],
      foot: `bbmdb fetched ${D.meta.bbmdb_fetched}. ` + (tb.stage <= 15 && !h.w15_pending.length ? `Week ${tb.stage} is over: this is bbmdb's last read of it.` : `Round ${tb.stage} results are provisional until the week ends.`),
    });
  };
  bs.onchange = drawBB;
  drawBB();
  const m = D.meta;
  capMore('cap-udpods', `Every one of your ${h.ud_pods} Underdog teams with its whole 12-team pod. "Cut line" is the score you had to beat (the k-th best of the other 11); "Margin" is your total minus it. Click a pod for its board.`,
    `The pods come from the Milly Metrics book. Scoring is checked against Underdog's own totals through week ${m.ud_check_weeks}: ${m.ud_check} match to the cent (the other ${m.ud_check_off} are 0.1 off, all from one Bo Nix stat correction). ` +
    'Each pod is settled with its tournament\'s real number of advancing spots, and bbmdb\'s week 15 list agrees team by team.');
  let podMode = 'all';
  const inpP = searchBox('udpods-ctl', 'Search tournament', () => drawPods(), [
    el('select', { 'aria-label': 'Filter pods', onchange: (e) => { podMode = e.target.value; drawPods(); } },
      [['all', 'All pods'], ['adv', 'Advanced'], ['out', 'Missed'], ['close', 'Within 25 points of the cut']].map(([v, t]) => el('option', { value: v, text: t }))),
  ]);
  const drawPods = () => {
    const q = norm(inpP.value);
    const keep = (p) => (!q || norm(p.contest).includes(q)) && (podMode === 'all' || (podMode === 'adv' && p.adv === true) || (podMode === 'out' && p.adv === false) ||
      (podMode === 'close' && isNum(p.margin) && Math.abs(p.margin) < 25));
    table('tb-udpods', {
      rows: U.pods.filter(keep).map((p) => Object.assign({ place: `${p.rank} of 12`, on15: isNum(p.alive) ? 'alive' : '–' }, p)), sort: 'date', desc: false, maxH: 460,
      onRow: (r) => drawUdPod(r),
      cols: [{ k: 'id', label: 'Team', fmt: (v) => teamCodeLink(v) }, { k: 'contest', label: 'Tournament' }, { k: 'fmt', label: 'Format' }, { k: 'date', label: 'Drafted' }, { k: 'seat', label: 'Seat', num: true },
        { k: 'tot', label: 'Your pts 1-14', num: true, fmt: f1 }, { k: 'place', label: 'Place', sortVal: (r) => r.rank },
        { k: 'k', label: 'Spots', num: true, title: 'Advancing spots per pod in this tournament' }, { k: 'cut', label: 'Cut line', num: true, fmt: f1 },
        { k: 'margin', label: 'Margin', num: true, fmt: (v) => signCell(v) },
        { k: 'adv', label: 'Result', fmt: (v, r) => (v == null ? '–' : el('span', {}, [advCell(v), r.src === 'bbmdb' ? ' (bbmdb)' : ''])), sortVal: (r) => (r.adv == null ? null : +r.adv) },
        { k: 'w15', label: 'Wk 15', num: true, fmt: f1 }, { k: 'on15', label: 'Week 15' }],
    });
  };
  drawPods();
  $('cap-udteams').textContent = R
    ? '"Result" is real: settled in the team\'s own pod and confirmed by bbmdb. "Margin" is points over (or under) the cut line. "Est. adv %" is the estimate made before the pods were available. Click a team: alive teams open their week 15 pod, the rest their round 1 pod.'
    : '"Est. adv %" is estimated against stand-in opponents.';
  table('tb-udteams', {
    rows: U.teams, sort: 'tot', maxH: 460,
    onRow: (r) => {
      if (R && isNum(r.alive)) { openUdW15(R, r.alive); const cw = $('card-udw15'); if (cw.scrollIntoView) cw.scrollIntoView({ behavior: 'smooth' }); return; }
      const p = r.pod && U.pods.find((x) => x.id === r.pod);
      if (p) { drawUdPod(p); const b = $('ud-pod-detail'); if (b.scrollIntoView) b.scrollIntoView({ behavior: 'smooth' }); }
    },
    cols: [{ k: 'pod', label: 'Team', fmt: (v) => teamCodeLink(v) }, { k: 'tournament', label: 'Tournament' }, { k: 'slate', label: 'Slate' }, { k: 'date', label: 'Drafted' }, { k: 'fee', label: 'Fee', num: true, fmt: money },
      { k: 'seat', label: 'Seat', num: true }, { k: 'tot', label: 'Pts 1-14', num: true, fmt: f1 }, { k: 'pctile', label: 'Beats % of field', num: true, fmt: (v) => pct(v, 0) },
      { k: 'adv', label: 'Result', fmt: (v) => (v == null ? '–' : advCell(v)), sortVal: (r) => (r.adv == null ? null : +r.adv) },
      { k: 'margin', label: 'Margin', num: true, fmt: (v) => signCell(v) },
      { k: 'est', label: 'Est. adv %', num: true, fmt: (v) => pct(v) }, { k: 'w15', label: 'Wk 15', num: true, fmt: f1 }],
  });
};

function drawUdW15(R) {
  const h = D.head;
  const done = !h.w15_pending.length;
  $('cap-udw15').textContent = `${h.ud_alive} teams in ${new Set(R.teams.map((t) => t.t)).size} tournaments. "Adv %" is bbmdb's chance the team wins an advancing spot in its pod, "EV" its expected payout, "Behind" ` +
    'its points behind the advancing line (negative = its lead over the first team out). ' +
    (done ? 'Week 15 is over: these are bbmdb\'s final points, and "Now" is the result. ' : 'Points are live; Monday night is still to play. ') + 'Click a row for the pod.';
  let mode = 'all';
  const inp = searchBox('udw15-ctl', 'Search tournament or player', () => draw(), [
    el('select', { 'aria-label': 'Filter', onchange: (e) => { mode = e.target.value; draw(); } },
      (done ? [['all', 'All week 15 teams'], ['now', 'Went on to week 16'], ['out', 'Out in week 15']]
        : [['all', 'All alive teams'], ['now', 'Advancing right now'], ['out', 'Not advancing right now']]).map(([v, t]) => el('option', { value: v, text: t }))),
  ]);
  const codeOf = new Map(D.ud.pods.filter((p) => isNum(p.alive)).map((p) => [p.alive, p.id]));
  const rows = R.teams.map((t, i) => Object.assign({ i, code: codeOf.get(i) || null, place: t.rank ? `${t.rank} of ${t.size}` : '–', spots: t.slots }, t));
  const draw = () => {
    const q = norm(inp.value);
    const hit = (t) => !q || norm(t.t).includes(q) || (isNum(t.pod) && R.pods[t.pod].cards.some((c) => c.me && c.p.some((p) => norm(p[0]).includes(q))));
    table('tb-udw15', {
      rows: rows.filter((t) => hit(t) && (mode === 'all' || (mode === 'now') === t.now)), sort: 'adv', maxH: 460, onRow: (r) => openUdW15(R, r.i),
      cols: [{ k: 'code', label: 'Team', fmt: (v) => teamCodeLink(v) }, { k: 't', label: 'Tournament' }, { k: 'd', label: 'Drafted' }, { k: 'pts', label: 'Wk 15 pts', num: true, fmt: f1 },
        { k: 'place', label: 'Place', sortVal: (r) => r.rank }, { k: 'spots', label: 'Spots', num: true, title: 'Advancing spots in the pod (inferred)' },
        { k: 'now', label: 'Now', fmt: (v) => el('span', { cls: v ? 'adv-yes' : 'adv-no', text: v ? '✓ in' : '✗ out' }), sortVal: (r) => +r.now },
        { k: 'adv', label: 'Adv %', num: true, fmt: (v) => pct(v, 0) }, { k: 'exp', label: 'Exp pts', num: true, fmt: f1 },
        { k: 'ev', label: 'EV', num: true, fmt: money }, { k: 'behind', label: 'Behind', num: true, fmt: (v) => sgn(v, 1) },
        { k: 'in_export', label: 'In export', fmt: (v) => (v ? 'yes' : 'no') }],
    });
  };
  draw();
  // exposure vs opponents
  const ex = R.exposures;
  const fin = !D.head.w15_pending.length;
  $('cap-udexp').textContent = `Across your ${ex.total} ${fin ? 'week 15' : 'alive'} teams and the ${ex.opp} opponent teams in their pods (bbmdb). "Your %" and "Opp %" are shares of those teams; ` +
    (fin ? '"Adv" is how many of your teams with him went on to week 16.' : '"Adv now" is how many of your teams with him are in an advancing spot right now.');
  let posF = 'All';
  const inp2 = searchBox('udexp-ctl', 'Search players', () => drawEx(), [posSelect((e) => { posF = e.target.value; drawEx(); })]);
  const drawEx = () => {
    const q = norm(inp2.value);
    table('tb-udexp', {
      rows: ex.rows.filter((x) => (posF === 'All' || x.pos === posF) && (!q || norm(x.name).includes(q))).map((x) => Object.assign({ edge: x.pct - x.opp_pct }, x)),
      sort: 'n', maxH: 420,
      cols: [{ k: 'name', label: 'Player' }, { k: 'pos', label: 'Pos' }, { k: 'team', label: 'Team' }, { k: 'n', label: 'Your teams', num: true },
        { k: 'pct', label: 'Your %', num: true, fmt: (v) => pct(v) }, { k: 'opp_pct', label: 'Opp %', num: true, fmt: (v) => pct(v) },
        { k: 'edge', label: 'You − opp', num: true, fmt: (v) => signCell(v) }, { k: 'adv', label: fin ? 'Adv' : 'Adv now', num: true },
        { k: 'adv_pct', label: fin ? 'Adv %' : 'Adv now %', num: true, fmt: (v) => pct(v, 0) }],
    });
  };
  drawEx();
}

function openUdW15(R, i) {
  const t = R.teams[i];
  const box = $('udw15-pod');
  box.replaceChildren();
  if (!isNum(t.pod)) { box.append(el('p', { cls: 'cap', text: 'No pod data for this team.' })); return; }
  const pod = R.pods[t.pod];
  box.append(el('h3', { text: `${t.t} · drafted ${t.d} · week 15 pod (${t.size} teams, ${t.slots} advancing)`, style: 'margin-top:14px' }));
  const grid = el('div', { cls: 'pod-grid' });
  pod.cards.forEach((c, k) => {
    const card = el('div', { cls: 'pod-card' + (c.sel ? ' me' : c.me ? ' mine' : '') + (k < t.slots ? ' adv' : '') });
    card.append(el('div', { cls: 'pod-head' }, [
      el('b', { text: `${k + 1}. ${c.sel ? 'You' : c.me ? 'You (another team)' : c.label}` }),
      el('span', { text: `${f1(c.pts)} pts · exp ${f1(c.exp)} · ${pct(c.adv, 0)}` }),
    ]));
    const ul = el('ul', { cls: 'pod-roster' });
    for (const [name, pos, pts, used, out, st] of c.p) {
      const li = el('li', { cls: (used ? 'used' : '') + (out ? ' out' : '') + (st !== 'final' && st !== 'nogame' ? ' pending' : '') });
      li.append(el('span', { text: `${name}${pos ? ' ' + pos : ''}` }), el('span', { cls: 'num', text: st === 'nogame' ? '–' : f1(pts), title: st === 'final' ? 'final' : st === 'nogame' ? 'no game' : `to play: ${st}` }));
      ul.append(li);
    }
    card.append(ul);
    grid.append(card);
  });
  box.append(grid, el('p', { cls: 'cap', text: 'Bold = counted in the best-ball lineup now. Dimmed = no game this week. Underlined = game still to play. Cards are in order of points now; shaded cards hold an advancing spot.' }));
}

let UDB = null;   // docs/data/ud_pods.json: every Underdog pod's 12 boards, loaded on first use
function loadUdBoards() {
  if (!UDB) UDB = fetch('data/ud_pods.json', { cache: 'no-cache' }).then((r) => r.json()).then((j) => { UDB = j; return j; });
  return Promise.resolve(UDB);
}
function drawUdPod(p) {
  const box = $('ud-pod-detail');
  box.replaceChildren(el('h3', { text: `${p.contest} · drafted ${p.date} · ${p.fmt} · seat ${p.seat}` + (p.k ? ` · ${p.k} of 12 advance` : ''), style: 'margin-top:14px' }),
    el('p', { cls: 'cap', text: 'Loading the pod…' }));
  return loadUdBoards().then((B) => drawUdBoard(p, B)).catch((e) => { box.replaceChildren(el('p', { cls: 'cap', text: 'Could not load the pod boards (' + e.message + ').' })); });
}
function drawUdBoard(p, B) {
  const box = $('ud-pod-detail');
  const teams = B.pods[p.id];
  if (!teams) { box.replaceChildren(el('p', { cls: 'cap', text: 'No board for this pod.' })); return; }
  const nm = (i) => B.names[i];
  box.replaceChildren(el('h3', { text: `${p.contest} · drafted ${p.date} · ${p.fmt} · seat ${p.seat}` + (p.k ? ` · ${p.k} of 12 advance` : ''), style: 'margin-top:14px' }));
  const holder = el('div');
  box.append(holder);
  let opp = 0;
  const rows = teams.map((t) => {
    const top = t.p.filter((x) => x[5] > 0).sort((a, b) => b[5] - a[5]).slice(0, 3).map((x) => `${nm(x[0])} ${f0(x[5])}`).join(', ');
    return { label: t.me ? 'You' : `Opponent ${++opp} (seat ${t.seat})`, rank: t.rank, tot: t.tot, vs: isNum(p.cut) ? t.tot - p.cut : null, adv: t.adv, w15: t.w15, top, me: t.me, wk: t.wk };
  });
  table(holder, {
    rows, sort: 'rank', desc: false, rowCls: (r) => (r.me ? 'me' : ''),
    cols: [{ k: 'rank', label: '#', num: true }, { k: 'label', label: 'Team' }, { k: 'tot', label: 'Pts 1-14', num: true, fmt: f1 },
      { k: 'adv', label: 'Result', fmt: (v) => (v == null ? '–' : advCell(v)), sortVal: (r) => (r.adv == null ? null : +r.adv) },
      { k: 'w15', label: 'Wk 15', num: true, fmt: f1 }, { k: 'top', label: 'Top scorers (counted pts)' }],
  });
  // your place in the pod after each week
  const cum = teams.map((t) => t.wk.reduce((a, v, i) => { a.push((a[i - 1] || 0) + (v || 0)); return a; }, []));
  const meI = teams.findIndex((t) => t.me);
  const place = cum[meI].map((_, w) => 1 + cum.filter((c, j) => j !== meI && c[w] > cum[meI][w]).length);
  const pl = el('div', { cls: 'chart', id: 'ch-udpod-place' });
  box.append(el('p', { cls: 'cap', style: 'margin-top:10px', text: `Your place in the pod after each week (1 = first${p.k ? `; places 1-${p.k} advance` : ''}).` }), pl);
  lines(pl, {
    x: place.map((_, i) => i + 1), xName: 'After week ', series: [{ name: 'Your place', color: cssVar('--s1'), values: place }], yMin: 1, yMax: 12, invert: true,
    ref: p.k ? { value: p.k + 0.5, label: `advancing line (top ${p.k})` } : null, fmt: (v) => `place ${v}`, yFmt: (v) => String(v), height: 180,
    aria: 'your place in the pod after each week',
  });
  const me = teams[meI];
  const h2 = el('div', { style: 'margin-top:10px' });
  box.append(h2);
  table(h2, {
    rows: me.p.map((x) => ({ name: nm(x[0]), pos: x[1], pick: x[2], adp: x[3], pts: x[4], cnt: x[5], car: x[6] })), sort: 'pick', desc: false, maxH: 420,
    cols: [{ k: 'pick', label: 'Pick', num: true }, { k: 'name', label: 'Your player' }, { k: 'pos', label: 'Pos' }, { k: 'adp', label: 'UD ADP', num: true, fmt: f1 },
      { k: 'pts', label: 'Pts 1-14', num: true, fmt: f1 }, { k: 'cnt', label: 'Counted', num: true, fmt: f1 },
      { k: 'car', label: 'Carried you?', fmt: (v) => (v == null ? '–' : v ? 'yes: you miss without him' : ''), sortVal: (r) => r.car }],
  });
}

// ------------------------------------------------------------------ METHOD
TABS.method = () => {
  const m = D.meta, h = D.head;
  $('m-auc').textContent = String(h.auc);
  $('method-checks').replaceChildren(
    el('div', { cls: 'ok-box' }, [el('b', { text: 'Scoring check, DraftKings: ' }), `week 1 best-ball points recomputed from nflverse match DraftKings' own week 1 score for ${pct(m.week1_check)} of all ${h.n_my + h.n_field} teams, to the cent. That checks the scoring rules, the lineup and every player-name match.`]),
    el('div', { cls: 'ok-box' }, [el('b', { text: 'Scoring check, Underdog: ' }), `cumulative points through week ${m.ud_check_weeks} match Underdog's own totals for ${m.ud_check} of your Underdog teams, to the cent (the other ${m.ud_check_off} are 0.1 off from one Bo Nix stat correction). That includes the full-PPR and TE-premium tournaments and fumbles lost on returns, which nflverse files separately. Settled in each real pod with the tournament's number of advancing spots, every round 1 result matches bbmdb's list of teams alive in week 15.`]),
    ...(h.ud_known ? [el('div', { cls: h.ud_known_est > 0 ? 'ok-box' : 'warn-box' }, [el('b', { text: 'Underdog estimate vs bbmdb: ' }), `with the number advancing per pod taken from bbmdb (2 to 4 of 12 depending on the tournament), the estimate expected ${f1(h.ud_known_est)} of your ${h.ud_known} exported teams to reach week 15; ${h.ud_known_adv} did. The Underdog tab shows the real results.`])] : []),
    el('div', { cls: 'warn-box' }, [el('b', { text: 'Expectation model: ' }), `across the ${h.n_my + h.n_field - h.n_empty} completed teams in your pods it ranks teams better than chance (AUC ${h.auc}) but is over-confident: a calibration slope of ${h.cal_slope} means real differences between teams were about ${Math.round(h.cal_slope * 100)}% as large as the model predicted. Brier score ${h.brier} vs ${h.brier_base} for a flat 16.7%. That's why the calibrated rate is shown beside it.`]),
  );
};

// ------------------------------------------------------------------ boot
function setTheme(t) {
  if (t) document.documentElement.setAttribute('data-theme', t); else document.documentElement.removeAttribute('data-theme');
  try { localStorage.setItem('bbc-theme', t || ''); } catch (e) { /* private mode */ }
  for (const k of Object.keys(rendered)) rendered[k] = false;
  const active = document.querySelector('section.tab.active');
  if (active && D) { const n = active.id.slice(4); TABS[n](); rendered[n] = true; }
}
async function boot() {
  try { const t = localStorage.getItem('bbc-theme'); if (t) document.documentElement.setAttribute('data-theme', t); } catch (e) { /* ignore */ }
  $('theme').addEventListener('click', () => {
    const cur = document.documentElement.getAttribute('data-theme') || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    setTheme(cur === 'dark' ? 'light' : 'dark');
  });
  document.querySelectorAll('nav.tabs button').forEach((b) => b.addEventListener('click', () => activate(b.dataset.tab)));
  document.querySelectorAll('button.sec-btn').forEach((b) => b.addEventListener('click', () => openSection(b.dataset.sec)));
  const tr = document.querySelector('nav.tabs');
  if (tr) tr.addEventListener('scroll', () => tr.classList.toggle('more', tr.scrollLeft + tr.clientWidth < tr.scrollWidth - 4), { passive: true });
  // "Top": back to the top of a long tab, shown once you have scrolled down
  const top = el('button', { id: 'to-top', type: 'button', text: '↑ Top', 'aria-label': 'Back to the top of the page',
    onclick: () => { if (typeof window.scrollTo === 'function') window.scrollTo({ top: 0, behavior: 'smooth' }); } });
  document.body.append(top);
  window.addEventListener('scroll', () => { top.classList.toggle('on', window.scrollY > 1400); }, { passive: true });
  const raw = (location.hash || '').slice(1).split('/')[0];   // #teams/P012-03 opens the Teams tab on that team
  const start = tabOfHash(raw);
  if (start && SECTIONS[sectionOf(start)].includes(start)) markTab(start);   // the header right while site.json loads
  const res = await fetch('data/site.json', { cache: 'no-cache' });
  D = await res.json();
  $('sub').textContent = `${D.head.n_my} DraftKings teams · ${D.head.ud_pods || D.head.ud_teams} Underdog teams · stats through ${D.meta.stats_through}`;
  $('foot').textContent = `Built ${D.meta.built}. Data: your DraftKings / Underdog exports and 2025 tracker sheet, Underdog's public pick files, nflverse, bbmdb.com. Opponents are shown anonymously.`;
  // every script has run (history.js, w16.js's lateLanding, teams.js) once the page has parsed
  if (document.readyState === 'loading') await new Promise((r) => document.addEventListener('DOMContentLoaded', r, { once: true }));
  // a tab clicked while site.json was loading: draw it now (and leave it open)
  const open = document.querySelector('section.tab.active');
  if (open) { activate(open.id.slice(4), { keepUrl: true }); return; }
  // Week 17's button shows once week17.json is found (w16.js)
  if (start === 'w17' && typeof qlW17 !== 'undefined') await Promise.race([qlW17, new Promise((r) => setTimeout(r, 4000))]);
  const landing = () => (typeof lateLanding === 'function' ? lateLanding().catch(() => null) : Promise.resolve(null));
  if (TABS[start]) {
    activate(shownOr(start));
    landing().then((late) => { LANDING = late || 'overview'; });   // where Back to the bare address goes
    return;
  }
  // no address, an unknown one, or the old #overview: the landing rule
  const late = await Promise.race([landing(), new Promise((r) => setTimeout(() => r(null), 4000))]);
  LANDING = late || 'overview';
  if (raw) history.replaceState(null, '', location.pathname + location.search);   // drop #overview or an unknown address
  // a tab clicked while the landing was being worked out stays open
  if (!document.querySelector('section.tab.active')) activate(LANDING, { keepUrl: true });   // the bare address keeps the rule
}
boot();
