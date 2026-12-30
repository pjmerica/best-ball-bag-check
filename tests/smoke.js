// Page smoke test: runs docs/app.js against docs/data/site.json in a small DOM
// stub, renders every tab, clicks every control, opens every pod, and exits 1
// on any exception or on a tab that renders nothing.
// Usage: node tests/smoke.js docs
'use strict';
const fs = require('fs'), path = require('path'), vm = require('vm');
const dir = process.argv[2] || 'docs';
const html = fs.readFileSync(path.join(dir, 'index.html'), 'utf8');
const data = JSON.parse(fs.readFileSync(path.join(dir, 'data', 'site.json'), 'utf8'));
const seasonPath = path.join(dir, 'data', 'season.json');
const season = fs.existsSync(seasonPath) ? JSON.parse(fs.readFileSync(seasonPath, 'utf8')) : null;
const udBoards = JSON.parse(fs.readFileSync(path.join(dir, 'data', 'ud_pods.json'), 'utf8'));
const teamIds = JSON.parse(fs.readFileSync(path.join(dir, 'data', 'team_ids.json'), 'utf8'));
const w15Path = path.join(dir, 'data', 'week15.json');
const week15 = fs.existsSync(w15Path) ? JSON.parse(fs.readFileSync(w15Path, 'utf8')) : null;
const seasPath = path.join(dir, 'data', 'seasons.json');
const seasons = fs.existsSync(seasPath) ? JSON.parse(fs.readFileSync(seasPath, 'utf8')) : null;
const udSeasPath = path.join(dir, 'data', 'ud_seasons.json');
const udSeasons = fs.existsSync(udSeasPath) ? JSON.parse(fs.readFileSync(udSeasPath, 'utf8')) : null;
const udmPath = path.join(dir, 'data', 'ud_money.json');
const udMoney = fs.existsSync(udmPath) ? JSON.parse(fs.readFileSync(udmPath, 'utf8')) : null;
const dk25Path = path.join(dir, 'data', 'dk_2025.json');
const dk25 = fs.existsSync(dk25Path) ? JSON.parse(fs.readFileSync(dk25Path, 'utf8')) : null;
const poPath = path.join(dir, 'data', 'playoffs.json');
const playoffs = fs.existsSync(poPath) ? JSON.parse(fs.readFileSync(poPath, 'utf8')) : null;
const w16Path = path.join(dir, 'data', 'week16.json');
const week16 = fs.existsSync(w16Path) ? JSON.parse(fs.readFileSync(w16Path, 'utf8')) : null;
const w17Path = path.join(dir, 'data', 'week17.json');
const week17 = fs.existsSync(w17Path) ? JSON.parse(fs.readFileSync(w17Path, 'utf8')) : null;

// every id in the page must be unique (two tabs sharing one id draw into the wrong tab)
{
  const seen = {}, dup = [];
  for (const m of html.matchAll(/\sid="([^"]+)"/g)) { if (seen[m[1]]) dup.push(m[1]); seen[m[1]] = 1; }
  if (dup.length) { console.error('duplicate ids in index.html: ' + [...new Set(dup)].join(', ')); process.exit(1); }
}

class Node_ {
  constructor(tag) {
    this.tagName = (tag || '').toUpperCase(); this.children = []; this.parent = null; this.attrs = {};
    this.listeners = {}; this.style = {}; this.dataset = {}; this._text = ''; this.value = ''; this.checked = false;
    const self = this;
    this.classList = {
      add: (c) => { const s = new Set(self.className.split(' ').filter(Boolean)); s.add(c); self.className = [...s].join(' '); },
      remove: (c) => { self.className = self.className.split(' ').filter((x) => x && x !== c).join(' '); },
      toggle: (c, on) => { if (on === undefined) on = !self.classList.contains(c); on ? self.classList.add(c) : self.classList.remove(c); },
      contains: (c) => self.className.split(' ').includes(c),
    };
  }
  get className() { return this.attrs.class || ''; }
  set className(v) { this.attrs.class = v; }
  get id() { return this.attrs.id || ''; }
  set id(v) { this.attrs.id = v; }
  get textContent() { return this._text + this.children.map((c) => c.textContent).join(''); }
  set textContent(v) { this.children = []; this._text = String(v); }
  get options() { return this.children.filter((c) => c.tagName === 'OPTION'); }
  get clientWidth() { return 900; }
  get offsetWidth() { return 200; }
  get offsetHeight() { return 80; }
  setAttribute(k, v) { this.attrs[k] = String(v); if (k.startsWith('data-')) this.dataset[k.slice(5)] = String(v); if (k === 'value') this.value = String(v); if (k === 'checked') this.checked = true; }
  getAttribute(k) { return k in this.attrs ? this.attrs[k] : null; }
  removeAttribute(k) { delete this.attrs[k]; }
  append(...kids) { for (const k of kids) { const n = typeof k === 'string' ? Object.assign(new Node_('#text'), { _text: k }) : k; n.parent = this; this.children.push(n); } }
  appendChild(n) { this.append(n); return n; }
  replaceChildren(...kids) { this.children = []; this._text = ''; this.append(...kids); }
  addEventListener(t, f) { (this.listeners[t] = this.listeners[t] || []).push(f); }
  removeEventListener() {}
  dispatch(t, ev = {}) { for (const f of this.listeners[t] || []) f(Object.assign({ clientX: 10, clientY: 10, target: this }, ev)); if (t === 'change' && this.onchange) this.onchange(ev); }
  click() { this.dispatch('click'); }
  getBoundingClientRect() { return { left: 0, top: 0, width: 900, height: 300 }; }
  scrollIntoView() {}
  remove() { if (this.parent) { this.parent.children = this.parent.children.filter((c) => c !== this); this.parent = null; } }
  after(n) { const p = this.parent; if (!p) return; const i = p.children.indexOf(this); n.parent = p; p.children.splice(i + 1, 0, n); }
  all() { const out = []; const walk = (n) => { for (const c of n.children) { out.push(c); walk(c); } }; walk(this); return out; }
  matches(sel) {
    const m = sel.match(/^([a-z0-9]*)((?:\.[\w-]+)*)((?:\[[\w-]+="[^"]*"\])*)$/i);
    if (!m) return false;
    if (m[1] && this.tagName !== m[1].toUpperCase()) return false;
    const cls = m[2].split('.').filter(Boolean);
    if (!cls.every((c) => this.classList.contains(c))) return false;
    return [...m[3].matchAll(/\[([\w-]+)="([^"]*)"\]/g)].every((a) => this.getAttribute(a[1]) === a[2]);
  }
  querySelectorAll(sel) {
    const parts = sel.trim().split(/\s+/);
    let set = [this];
    for (const p of parts) set = [...new Set(set.flatMap((n) => n.all().filter((x) => x.matches(p))))];
    return set;
  }
  querySelector(sel) { return this.querySelectorAll(sel)[0] || null; }
}

// build the static skeleton from index.html: every element with an id, plus nav buttons and sections
const body = new Node_('body');
const byId = {};
function mk(tag, attrs) { const n = new Node_(tag); for (const [k, v] of Object.entries(attrs)) n.setAttribute(k, v); return n; }
const secNav = mk('nav', { class: 'sections' });
body.append(secNav);
for (const m of html.matchAll(/<button type="button" data-sec="(\w+)"[^>]*>/g)) secNav.append(mk('button', { 'data-sec': m[1], class: 'sec-btn' }));
const nav = mk('nav', { class: 'tabs' });
body.append(nav);
const tabSets = {};   // part -> its tabs, in the order of index.html
for (const m of html.matchAll(/<span class="tab-set" data-sec="(\w+)"[^>]*>([\s\S]*?)<\/span>/g)) {
  const set = mk('span', { class: 'tab-set', 'data-sec': m[1] }); nav.append(set);
  const bs = [...m[2].matchAll(/<button role="tab" data-tab="(\w+)"([^>]*)>/g)];
  tabSets[m[1]] = bs.map((b) => b[1]);
  for (const b of bs) { const n = mk('button', { 'data-tab': b[1] }); if (/\bhidden\b/.test(b[2])) n.hidden = true; set.append(n); }
}
for (const m of html.matchAll(/<section class="tab[^"]*" id="([\w-]+)">([\s\S]*?)<\/section>/g)) {
  const s = mk('section', { class: 'tab', id: m[1] }); body.append(s); byId[m[1]] = s;
  for (const k of m[2].matchAll(/<(\w+)[^>]*\bid="([\w-]+)"/g)) {
    if (k[2] === 'seg-exp') continue;
    const n = mk(k[1] === 'select' ? 'select' : 'div', { id: k[2] }); byId[k[2]] = n; s.append(n);
  }
}
const segExp = mk('div', { id: 'seg-exp', class: 'seg' });
for (const v of ['dk', 'ud', 'all']) segExp.append(mk('button', { 'data-v': v }));
byId['seg-exp'] = segExp; byId['tab-exposures'].append(segExp);
for (const m of html.matchAll(/id="([\w-]+)"/g)) {
  if (!byId[m[1]]) { const n = mk(m[1].includes('select') ? 'select' : 'div', { id: m[1] }); byId[m[1]] = n; body.append(n); }
}
const document = {
  getElementById: (id) => byId[id] || null,
  querySelectorAll: (s) => body.querySelectorAll(s),
  querySelector: (s) => body.querySelector(s),
  createElement: (t) => new Node_(t),
  createElementNS: (ns, t) => new Node_(t),
  createTextNode: (s) => Object.assign(new Node_('#text'), { _text: s }),
  documentElement: new Node_('html'),
  body,
};
const errors = [];
// the stylesheet: every block closed (a merge once left a phone-only @media block open, which swallowed the rules after it)
{
  const css = fs.readFileSync(path.join(dir, 'style.css'), 'utf8').replace(/\/\*[\s\S]*?\*\//g, '').replace(/"[^"]*"/g, '""');
  let depth = 0, low = 0;
  for (const ch of css) { if (ch === '{') depth++; else if (ch === '}') { depth--; low = Math.min(low, depth); } }
  if (depth !== 0 || low < 0) errors.push(`style.css: braces do not balance (depth ${depth} at the end)`);
  if (/^(<{7}|={7}|>{7})/m.test(css)) errors.push('style.css: a merge conflict marker');
}
const ctx = {
  document, console, Node: Node_, JSON, Math, Date, Map, Set, Promise, Object, Array, String, Number, isFinite,
  localStorage: { getItem() { return null; }, setItem() {} },
  location: { hash: '' }, history: { replaceState() {} },
  getComputedStyle: () => ({ getPropertyValue: () => '#123456' }),
  matchMedia: () => ({ matches: false }),
  setTimeout: (f) => { f(); return 0; }, clearTimeout() {},
  innerWidth: 1200, innerHeight: 800, addEventListener() {},
  fetch: async (u) => ({ json: async () => (String(u).includes('playoffs.json') ? (playoffs || Promise.reject(new Error('no playoffs.json'))) : String(u).includes('week16.json') ? (week16 || Promise.reject(new Error('no week16.json'))) : String(u).includes('week17.json') ? (week17 || Promise.reject(new Error('no week17.json'))) : String(u).includes('ud_money.json') ? (udMoney || Promise.reject(new Error('no ud_money.json'))) : String(u).includes('dk_2025.json') ? (dk25 || Promise.reject(new Error('no dk_2025.json'))) : String(u).includes('ud_seasons.json') ? (udSeasons || Promise.reject(new Error('no ud_seasons.json'))) : String(u).includes('seasons.json') ? seasons : String(u).includes('season.json') ? season : String(u).includes('ud_pods.json') ? udBoards : String(u).includes('team_ids.json') ? teamIds : String(u).includes('week15.json') ? week15 : data) }),
};
ctx.window = ctx;
vm.createContext(ctx);
const src = fs.readFileSync(path.join(dir, 'app.js'), 'utf8');

(async () => {
  try { vm.runInContext(src + '\n;globalThis.__T = { TABS, activate, openPod, drawPod, drawUdPod, drawUdBoard, openUdW15, rendered, SECTIONS, sectionOf, openSection, sectionFirst, hashOf, tabOfHash, shownOr };', ctx, { filename: 'app.js' }); }
  catch (e) { errors.push('load: ' + e.stack.split('\n').slice(0, 3).join(' | ')); }
  try { vm.runInContext(fs.readFileSync(path.join(dir, 'dk_w15.js'), 'utf8') + '\n;globalThis.__DK = { openDkW15, drawDkW15 };', ctx, { filename: 'dk_w15.js' }); }
  catch (e) { errors.push('load dk_w15: ' + e.stack.split('\n').slice(0, 3).join(' | ')); }
  try { vm.runInContext(fs.readFileSync(path.join(dir, 'w15_results.js'), 'utf8') + '\n;globalThis.__W = { drawW15Results, lineupBox, loadW15Results };', ctx, { filename: 'w15_results.js' }); }
  catch (e) { errors.push('load w15_results: ' + e.stack.split('\n').slice(0, 3).join(' | ')); }
  try { vm.runInContext(fs.readFileSync(path.join(dir, 'teams.js'), 'utf8') + '\n;globalThis.__TM = { teamList, showTeam, drawDkTeam, drawUdTeam, drawIds, loadTeamIds };', ctx, { filename: 'teams.js' }); }
  catch (e) { errors.push('load teams.js: ' + e.stack.split('\n').slice(0, 3).join(' | ')); }
  if (fs.existsSync(path.join(dir, 'season.js'))) { try { vm.runInContext(fs.readFileSync(path.join(dir, 'season.js'), 'utf8'), ctx, { filename: 'season.js' }); } catch (e) { errors.push('load season.js: ' + e.stack.split('\n').slice(0, 3).join(' | ')); } }
  try { vm.runInContext(fs.readFileSync(path.join(dir, 'seasons.js'), 'utf8') + '\n;globalThis.__S = { loadSeasons, fameCard, drawSeasons, drawFame };', ctx, { filename: 'seasons.js' }); }
  catch (e) { errors.push('load seasons.js: ' + e.stack.split('\n').slice(0, 3).join(' | ')); }
  if (ctx.__S && seasons) await ctx.__S.loadSeasons();     // so the Seasons / Hall of fame tabs draw at once
  try { vm.runInContext(fs.readFileSync(path.join(dir, 'playoffs.js'), 'utf8') + '\n;globalThis.__PO = { loadPlayoffs, drawPlayoffs, poRoster, udRoster };', ctx, { filename: 'playoffs.js' }); }
  catch (e) { errors.push('load playoffs.js: ' + e.stack.split('\n').slice(0, 3).join(' | ')); }
  if (ctx.__PO && playoffs) await ctx.__PO.loadPlayoffs();
  try { vm.runInContext(fs.readFileSync(path.join(dir, 'w16.js'), 'utf8') + '\n;globalThis.__W16 = { loadW16, loadLate, drawW16, drawLate, drawPreview, w16Pod, w16Dk, qlRows, qlWindow, qlLive, qlRecent, lateLanding };', ctx, { filename: 'w16.js' }); }
  catch (e) { errors.push('load w16.js: ' + e.stack.split('\n').slice(0, 3).join(' | ')); }
  if (ctx.__W16 && week16) await ctx.__W16.loadW16();
  if (fs.existsSync(path.join(dir, 'history.js'))) {
    try { vm.runInContext(fs.readFileSync(path.join(dir, 'history.js'), 'utf8') + '\n;globalThis.__H = { loadGlance, roadOf, fameRows, drawSeasonGlance };', ctx, { filename: 'history.js' }); }
    catch (e) { errors.push('load history.js: ' + e.stack.split('\n').slice(0, 3).join(' | ')); }
    if (ctx.__H && seasons) await ctx.__H.loadGlance();
  } else if (html.includes('history.js')) errors.push('index.html loads history.js, which is missing');
  if (ctx.__W16 && week17) await ctx.__W16.loadLate(17);
  await new Promise((r) => setImmediate(r));
  await new Promise((r) => setImmediate(r));
  const T = ctx.__T;
  const counts = {};
  const run = (label, f) => { try { f(); } catch (e) { errors.push(label + ': ' + e.stack.split('\n').slice(0, 3).join(' | ')); } };
  if (T) {
    for (const name of Object.keys(T.TABS)) {
      run('tab ' + name, () => T.activate(name));
      run('tab rerender ' + name, () => T.TABS[name]());
      const sec = byId['tab-' + name];
      counts[name] = { nodes: sec.all().length, rows: sec.all().filter((n) => n.tagName === 'TR').length, svgs: sec.all().filter((n) => n.tagName === 'SVG').length };
      if (counts[name].nodes < (name === 'method' ? 5 : 20) && !(name === 'w17' && !week17)) errors.push(`tab ${name} rendered almost nothing (${counts[name].nodes} nodes)`);
      // click every table header and every button / hover every hit area
      run('interact ' + name, () => {
        for (const th of sec.all().filter((n) => n.tagName === 'TH').slice(0, 40)) th.click();
        for (const b of sec.all().filter((n) => n.tagName === 'BUTTON')) b.click();
        for (const r of sec.all().filter((n) => n.tagName === 'RECT').slice(0, 60)) { r.dispatch('pointermove'); r.dispatch('pointerleave'); }
        for (const s of sec.all().filter((n) => n.tagName === 'SELECT')) { if (s.options[1]) { s.value = s.options[1].value; s.dispatch('change'); } }
        for (const i of sec.all().filter((n) => n.tagName === 'INPUT')) { i.value = 'a'; i.dispatch('input'); i.value = ''; i.dispatch('input'); }
      });
    }
    for (const b of segExp.children) run('exposure mode ' + b.dataset.v, () => b.click());
    // open the first pod the way a link does (tab switch, Back step); draw the rest in place: a tab switch walks this
    // stub's whole DOM several times, which made this one step 4 of the test's 4.5 minutes
    run('all DK pods', () => { T.openPod(data.pods[0].id); for (const p of data.pods.slice(1)) T.drawPod(p.id); });
    run('all UD pods', () => { for (const p of data.ud.pods) T.drawUdBoard(p, udBoards); });
    if (data.ud.pods.some((p) => !udBoards.pods[p.id])) errors.push('a UD pod has no board');
    for (const [id, teams] of Object.entries(udBoards.pods)) if (teams.filter((t) => t.me).length !== 1) errors.push(`UD pod ${id}: ${teams.filter((t) => t.me).length} of your teams`);
    if (/entry|draft_id|user/i.test(Object.keys(udBoards.pods[data.ud.pods[0].id][0]).join(' '))) errors.push('UD boards carry an id');
    if (data.ud.real) {
      run('all UD week 15 pods', () => { data.ud.real.teams.forEach((t, i) => T.openUdW15(data.ud.real, i)); });
      const box = byId['udw15-pod'];
      if (data.ud.real.teams.some((t) => t.pod != null) && box && box.all().length < 20) errors.push('UD week 15 pod rendered almost nothing');
      // every pod must have exactly one selected card and no usernames
      data.ud.real.pods.forEach((p, i) => {
        if (p.cards.filter((c) => c.sel).length !== 1) errors.push(`UD pod ${i}: ${p.cards.filter((c) => c.sel).length} selected cards`);
        for (const c of p.cards) if (Object.keys(c).some((k) => k === 'user')) errors.push(`UD pod ${i}: a card carries a username`);
      });
    }
    if (ctx.__TM) {
      const L = ctx.__TM.teamList();
      if (L.length !== data.my_teams.length + data.ud.pods.length) errors.push('team list is missing teams');
      const box = byId['team-detail'];
      run('every DK team page', () => L.filter((t) => t.site === 'DraftKings').forEach((t) => { box.replaceChildren(); ctx.__TM.drawDkTeam(t, box); if (box.all().length < 30) errors.push('team page ' + t.code + ' is almost empty'); }));
      run('every UD team page', () => L.filter((t) => t.site === 'Underdog').forEach((t) => { box.replaceChildren(); ctx.__TM.drawUdTeam(t, udBoards, box); if (box.all().length < 30) errors.push('team page ' + t.code + ' is almost empty'); }));
      run('team page navigation', () => { ctx.__TM.showTeam(L[0].code, true); ctx.__TM.showTeam(L[L.length - 1].code, false); });
      // ids: exactly the advancing teams, only the id fields, and each team page shows all of them
      const advCodes = L.filter((t) => t.adv === true).map((t) => t.code).sort();
      if (JSON.stringify(Object.keys(teamIds.teams).sort()) !== JSON.stringify(advCodes)) errors.push('team_ids.json does not list exactly the advancing teams');
      const okKeys = new Set(Object.values(teamIds.fields).flat().map(([k]) => k));
      for (const [code, x] of Object.entries(teamIds.teams)) for (const [k, v] of Object.entries(x)) {
        if (!okKeys.has(k)) errors.push(`team_ids.json ${code}: unexpected field ${k}`);
        if (!v) errors.push(`team_ids.json ${code}: empty ${k}`);
      }
      await ctx.__TM.loadTeamIds();
      for (const t of L.filter((x) => x.adv === true)) {
        const b = new Node_('div');
        ctx.__TM.drawIds(b, t);
        await new Promise((r) => setImmediate(r));
        const txt = b.textContent;
        for (const v of Object.values(teamIds.teams[t.code] || {})) if (!txt.includes(v)) errors.push(`team page ${t.code} does not show id ${v}`);
      }
      if (JSON.stringify(data).includes(Object.values(Object.values(teamIds.teams)[0])[0])) errors.push('site.json carries a team id');
    } else errors.push('teams.js did not load');
    // week 15 results: the section renders, every team's lineup opens, and the file carries no id
    if (week15 && ctx.__W) {
      run('week 15 results', () => T.TABS.w15());
      for (let k = 0; k < 4; k++) await new Promise((r) => setImmediate(r));
      const box = byId['w15-results'];
      const nRows = box.all().filter((n) => n.tagName === 'TR').length;
      if (nRows < week15.dk.teams.length + (week15.ud ? week15.ud.teams.length : 0)) errors.push(`week 15 results: only ${nRows} table rows`);
      if (!box.all().some((n) => n.tagName === 'SVG')) errors.push('week 15 results: no chart');
      run('every week 15 lineup', () => {
        const det = new Node_('div');
        for (const r of week15.dk.teams) { ctx.__W.lineupBox(det, r, 'DraftKings'); if (det.all().filter((n) => n.tagName === 'TR').length < 9) errors.push('week 15 lineup ' + r.team + ' is short'); }
        for (const r of (week15.ud ? week15.ud.teams : [])) ctx.__W.lineupBox(det, r, 'Underdog');
      });
      for (const th of box.all().filter((n) => n.tagName === 'TH').slice(0, 40)) run('week 15 sort', () => th.click());
      const s15 = JSON.stringify(week15);
      if (/\d{9,}/.test(s15)) errors.push('week15.json carries a 9+ digit number (an id?)');
      if (/entry_key|contest_key|draft_entry|"user"|userName/i.test(s15)) errors.push('week15.json carries an id field');
      for (const x of Object.values(teamIds.teams)) for (const v of Object.values(x)) if (s15.includes(v)) errors.push('week15.json carries team id ' + v);
      if (week15.dk.head.n !== week15.dk.teams.length) errors.push('week 15: DraftKings count does not match its rows');
      const wild = week15.dk.teams.filter((r) => r.r1 === 'wildcard').map((r) => r.team);
      for (const w of wild) if (!teamIds.teams[w]) errors.push('wildcard ' + w + ' has no ids');
      if (ctx.__TM) {
        const L = ctx.__TM.teamList();
        const t = L.find((x) => x.site === 'DraftKings' && x.adv);
        const b = byId['team-detail'];
        run('team page week 15 line', () => ctx.__TM.showTeam(t.code, false));
        for (let k = 0; k < 3; k++) await new Promise((r) => setImmediate(r));
        if (!/Week 15: (went on|out)/.test(b.textContent)) errors.push('team page has no week 15 result line');
      }
    } else if (!week15) errors.push('no week15.json');
    // seasons and the hall of fame: every season, every finalist with its whole roster, no ids
    if (seasons && ctx.__S) {
      const sb = byId['seasons-body'], fb = byId['fame-body'];
      if (!sb || !fb) errors.push('index.html lacks seasons-body / fame-body');
      else {
        if (sb.all().filter((n) => n.tagName === 'SVG').length < 3) errors.push('seasons tab: fewer than 3 charts');
        if (sb.all().filter((n) => n.tagName === 'TR').length < seasons.seasons.length * 2) errors.push('seasons tab: too few table rows');
        const cards = fb.all().filter((n) => n.matches('div.fame'));
        const udFinal = udSeasons ? udSeasons.teams.filter((t) => t.roster && t.known && t.known.reached === 17) : [];
        const paidFinals = udSeasons && udSeasons.paid_finals ? udSeasons.paid_finals : [];
        if (cards.length !== seasons.fame.length + udFinal.length + paidFinals.length)
          errors.push(`hall of fame: ${cards.length} cards for ${seasons.fame.length + udFinal.length + paidFinals.length} finals`);
        // a final found from the payments: every team that could be the one, each with its roster and a chance; the chances add to the seats
        for (const f of paidFinals) {
          const T = f.candidates.map((c) => udSeasons.teams.find((t) => t.code === c));
          if (!T.length || T.some((t) => !t || !t.roster || t.roster.length < 18 || !t.later || t.later.length !== 3 || !t.paid))
            errors.push(`hall of fame ${f.season} ${f.tournament}: a candidate team lacks its roster, weeks 15-17 or chance`);
          else if (T.reduce((a, t) => a + t.paid.p17, 0) > f.seats + 0.01 || T.reduce((a, t) => a + t.paid.p17, 0) < f.seats * 0.9)
            errors.push(`hall of fame ${f.season} ${f.tournament}: the candidates' chances add to ${T.reduce((a, t) => a + t.paid.p17, 0)}, not ${f.seats} seat(s)`);
          if (!T.every((t) => fb.textContent.includes(t.code))) errors.push(`hall of fame ${f.season} ${f.tournament}: a candidate is not shown`);
        }
        for (const t of udFinal) if (!/Reached the week 17 final/.test(fb.textContent) || t.roster.length < 18) errors.push(`hall of fame ${t.code}: Underdog finalist card incomplete`);
        if (udMoney) for (const t of udFinal) {
          const x = udMoney.tours.find((r) => r.kind === 'season' && r.season === t.season && r.tournament === t.tournament);
          const f = x && x.rounds.find((r) => r.round === 'Week 17 final');
          if (f && f.n === 1 && !fb.textContent.includes('won $' + f.won.toLocaleString(undefined, { minimumFractionDigits: 2, maximumFractionDigits: 2 })))
            errors.push(`hall of fame ${t.code}: the final's prize from the transactions is not shown`);
        }
        for (const f of seasons.fame) {
          const b = ctx.__S.fameCard(f);
          if (f.roster && b.all().filter((n) => n.tagName === 'TR').length < f.roster.length + 1) errors.push(`hall of fame ${f.season} ${f.contest}: roster rows missing`);
          if (f.roster && f.roster.length < 18) errors.push(`hall of fame ${f.season} ${f.contest}: only ${f.roster.length} players`);
          if (f.path && f.path.some((p) => p.missing)) errors.push(`hall of fame ${f.season} ${f.contest}: a round not found`);
          if (f.check_final === false) errors.push(`hall of fame ${f.season} ${f.contest}: week 17 score does not match DraftKings`);
        }
        for (const sel of sb.all().filter((n) => n.tagName === 'SELECT')) {
          for (const o of sel.options) run('seasons select ' + o.value, () => { sel.value = o.value; sel.dispatch('change'); });
        }
        // Underdog 2024-25: every team listed, the playoff contests too, and nothing that looks like an id
        if (udSeasons) {
          if (!/Underdog/.test(sb.textContent)) errors.push('seasons tab: no Underdog section');
          const usel = sb.all().filter((n) => n.tagName === 'SELECT').find((n) => n.getAttribute && n.getAttribute('aria-label') === 'Underdog season');
          if (!usel) errors.push('seasons tab: no Underdog season select');
          else for (const o of usel.options) {
            usel.value = o.value; usel.dispatch('change');
            const want = udSeasons.teams.filter((t) => `${t.season}${t.playoff ? 'p' : ''}` === o.value).length;
            const rows = sb.all().filter((n) => n.tagName === 'TR').length;
            if (rows < want) errors.push(`Underdog ${o.value}: ${rows} rows for ${want} teams`);
          }
          const us = JSON.stringify(udSeasons);
          if (/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}/i.test(us)) errors.push('ud_seasons.json carries an Underdog id');
          if (/username|user_id|draft_entry|"entry"/i.test(us)) errors.push('ud_seasons.json carries a user or entry field');
          for (const t of udSeasons.teams) if (!(t.p >= 0 && t.p <= 1) || !(t.pts >= 0)) { errors.push(`Underdog ${t.code}: bad chance or points`); break; }
          for (const s of udSeasons.seasons) if (s.known && s.known_adv > s.known) errors.push(`Underdog ${s.season}: more advanced than known`);
          for (const t of udSeasons.teams) if (t.known && t.known.src === 'tracker' && t.known.later.length !== t.known.reached - 14) { errors.push(`Underdog ${t.code}: later weeks do not match how far it went`); break; }
          // why: players and builds against the field, for every season in the picker
          if (udSeasons.why && usel) for (const o of usel.options) {
            usel.value = o.value; usel.dispatch('change');
            const w = udSeasons.why[o.value];
            if (w && !/Why: your players against the field/.test(sb.textContent)) errors.push(`Underdog ${o.value}: no players-against-the-field card`);
            if (w && !(w.pick_rate > 0 && w.pick_rate < 1 && w.matched > 0.95 * w.picks)) errors.push(`Underdog ${o.value}: bad field rates (${w.matched} of ${w.picks} picks found)`);
            if (w && w.players.filter((p) => p.n > 0).length < 20) errors.push(`Underdog ${o.value}: too few players`);
            if (w && w.my_known && !/Yours advanced/.test(sb.textContent)) errors.push(`Underdog ${o.value}: real results known but no "Yours advanced" column`);
          }
        }
        // Underdog money from the transactions file: results only (no banking, no ids), and the ledger adds up
        if (udMoney && udSeasons) {
          if (!/Money: every entry and prize/.test(sb.textContent)) errors.push('seasons tab: no Underdog money card');
          const ms = JSON.stringify(udMoney);
          if (/\d{9,}|[0-9a-f]{8}-[0-9a-f]{4}-|deposit|withdraw|balance|pjmerica/i.test(ms)) errors.push('ud_money.json carries an id or banking');
          const parts = udMoney.seasons.reduce((a, r) => a + r.net, 0) + udMoney.other.reduce((a, o) => a + o.net, 0);
          if (Math.abs(parts - udMoney.totals.all) > 0.05) errors.push(`ud_money: seasons and other games add to ${parts.toFixed(2)}, the total is ${udMoney.totals.all}`);
          for (const r of udMoney.seasons) if (Math.abs(r.won - r.paid.reduce((a, p) => a + p.won, 0)) > 0.05) { errors.push(`ud_money ${r.season} ${r.kind}: prizes by round do not add up`); break; }
          for (const r of udMoney.seasons) {
            const tw = udMoney.tours.filter((x) => x.season === r.season && x.kind === r.kind).reduce((a, x) => a + x.won, 0);
            if (Math.abs(tw - r.won) > 0.05) { errors.push(`ud_money ${r.season} ${r.kind}: tournaments add to ${tw}, the season won ${r.won}`); break; }
          }
        }
        // DraftKings 2025 from DraftKings' exposure exports: real results, no ids
        if (dk25) {
          if (!/your rosters, with their real results/.test(sb.textContent)) errors.push('seasons tab: no DraftKings 2025 roster section');
          const ds = JSON.stringify(dk25);
          if (/\d{9,}/.test(ds)) errors.push('dk_2025.json carries a 9+ digit number (a draft id?)');
          if (/"draft(_?id)?"|"entry(_?id|_key)?"|contest_?key|username|"user"/i.test(ds)) errors.push('dk_2025.json carries an id field');
          if (dk25.matched < 0.9 * dk25.complete) errors.push(`dk_2025: only ${dk25.matched} of ${dk25.complete} complete rosters matched`);
          for (const t of dk25.teams) if (t.found !== 14 || !(t.pts > 0)) { errors.push(`dk_2025 ${t.code}: not fully matched`); break; }
          if (Math.abs(dk25.adv - dk25.teams.reduce((a, t) => a + (t.adv || 0), 0)) > 0.01) errors.push('dk_2025: advance count does not add up');
          if (dk25.adv !== dk25.entries_adv && dk25.matched === dk25.entries) errors.push(`dk_2025: ${dk25.adv} reached week 15, the entry history has ${dk25.entries_adv}`);
        }
      }
      const ss = JSON.stringify(seasons);
      if (/\d{9,}/.test(ss)) errors.push('seasons.json carries a 9+ digit number (an id?)');
      if (/entry_key|contest_key|Entry_Key|Contest_Key|EntryName|EntryId|"user"/i.test(ss)) errors.push('seasons.json carries an id field');
      for (const s of seasons.seasons) if (s.r2.n > s.teams || s.r3.n > s.r2.n || s.r4.n > s.r3.n) errors.push(`season ${s.season}: rounds do not narrow`);
    } else if (!seasons) errors.push('no seasons.json');
    // playoff best ball: no ids, the numbers add up, every roster draws
    if (playoffs && ctx.__PO) {
      const ps = JSON.stringify(playoffs);
      if (/\d{9,}/.test(ps)) errors.push('playoffs.json carries a 9+ digit number (an id?)');
      if (/[0-9a-f]{8}-[0-9a-f]{4}-/i.test(ps) || /entry_key|contest_key|draft_?id|username|"user"/i.test(ps)) errors.push('playoffs.json carries an id');
      for (const s of playoffs.seasons) {
        const C = playoffs.contests.filter((c) => c.season === s.season);
        if (C.reduce((a, c) => a + c.lineups, 0) !== s.lineups) errors.push(`playoffs ${s.label}: tournaments do not add up to the lineups`);
        if (Math.abs(C.reduce((a, c) => a + c.fees, 0) - s.fees) > 0.01) errors.push(`playoffs ${s.label}: tournament fees do not add up`);
        const sp = seasons && (seasons.playoffs || []).find((x) => x.season === s.season);
        if (sp && (Math.abs(sp.fees - s.fees) > 0.01 || Math.abs(sp.cash - s.cash) > 0.01)) errors.push(`playoffs ${s.label}: money differs from the Seasons tab`);
      }
      for (const r of playoffs.rosters) {
        run('playoff roster ' + r.code, () => ctx.__PO.poRoster(r, playoffs.stage_names));
        if (r.matched === false) errors.push(`playoff roster ${r.code}: not found in the history`);
      }
      // Underdog teams found in its published results: each contest's count matches its teams, places fit, every roster draws
      const UP = playoffs.underdog || { contests: [], teams: [] };
      for (const c of UP.contests) {
        const T = UP.teams.filter((t) => t.season === c.season && t.tournament === c.contest);
        if (T.length !== c.yours) errors.push(`underdog ${c.contest} ${c.label}: ${c.yours} teams counted, ${T.length} listed`);
        c.rounds.forEach((r, i) => { if (r.yours !== T.filter((t) => t.path.length > i).length) errors.push(`underdog ${c.contest} ${c.label}: round ${i + 1} count`); });
      }
      for (const t of UP.teams) {
        if (t.path.some((p) => p.place < 1 || p.place > p.size)) errors.push(`underdog ${t.code}: a place outside its group`);
        if (t.path.slice(0, -1).some((p) => !p.advanced)) errors.push(`underdog ${t.code}: plays on after going out`);
        if (t.players.length < 8) errors.push(`underdog ${t.code}: only ${t.players.length} players`);
        run('underdog roster ' + t.code, () => ctx.__PO.udRoster({ code: t.code, pub: t }, playoffs.stage_names));
      }
      if (UP.points_check && UP.points_check[0] !== UP.points_check[1]) errors.push(`underdog playoff points: ${UP.points_check[0]} of ${UP.points_check[1]} equal nflverse`);
      // weeks 16 and 17: no ids or names, every pod and lineup draws, the tab has its tables
      for (const [wk, W] of [[16, week16], [17, week17]]) {
        if (!W || !ctx.__W16) continue;
        const sw = JSON.stringify(W);
        if (/\d{9,}/.test(sw)) errors.push(`week${wk}.json carries a 9+ digit number (an id?)`);
        if (/[0-9a-f]{8}-[0-9a-f]{4}-/i.test(sw) || /entry_?id|draft_?id|contest_?key|entry_?key|"user"|username|pjmerica/i.test(sw)) errors.push(`week${wk}.json carries an id or a user name`);
        if (W.week !== wk) errors.push(`week${wk}.json says week ${W.week}`);
        // Week 17 before bbmdb serves the finals (build/week17_preview.py): your finalists' rosters, the shared players
        if (W.preview && !W.ud && !W.dk) {
          const pb = byId[`tab-w${wk}`];
          const P = W.preview;
          if (!P.teams.length) errors.push(`week ${wk} preview: no finalists`);
          for (const t of P.teams) {
            if (t.players.length < 18) errors.push(`week ${wk} preview ${t.code}: ${t.players.length} players`);
            if (!(t.seat > 0 && t.seat < 100000)) errors.push(`week ${wk} preview ${t.code}: a seat worth ${t.seat}`);
            for (const r of t.players) if (!P.players[r.name]) errors.push(`week ${wk} preview ${t.code}: no week-17 line for ${r.name}`);
          }
          // the sweat (finals_value.py --sweat): the same finalists, sane chances, players both ways
          const S = P.sweat;
          if (S) {
            const codes = P.teams.map((t) => t.code).sort().join();
            if (Object.keys(S.teams).sort().join() !== codes) errors.push(`week ${wk} sweat: teams ${Object.keys(S.teams)} are not the finalists ${codes}`);
            if (!(S.total.ev > 0 && S.total.ev < 1e6)) errors.push(`week ${wk} sweat: expected ${S.total.ev}`);
            for (const [c, t] of Object.entries(S.teams)) if (!(t.p_first >= 0 && t.p_first < 1 && t.ev > 0)) errors.push(`week ${wk} sweat ${c}: chance of first ${t.p_first}, worth ${t.ev}`);
            if (!S.players.some((p) => p.eff > 0) || !S.players.some((p) => p.eff < 0)) errors.push(`week ${wk} sweat: no one to root for or against`);
            for (const p of S.players) if (p.mine.some((c) => !S.teams[c])) errors.push(`week ${wk} sweat: ${p.name} is on ${p.mine}, not all finalists`);
          }
          if (pb) {
            const n = pb.all().filter((x) => x.tagName === 'TR').length;
            const want = P.teams.reduce((s, t) => s + t.players.length + 1, 0) + (S ? P.teams.length + 1 + 2 * 2 : 0);
            if (n < want) errors.push(`week ${wk} preview: ${n} table rows, want at least ${want}`);
            if (!pb.all().some((x) => x.classList.contains('ql-status'))) errors.push(`week ${wk} preview: no status line`);
            if (S && !/The week 17 sweat/.test(pb.textContent)) errors.push(`week ${wk} preview: the sweat is in week17.json but not on the tab`);
            if (S && !/Root for: \d+ players/.test(pb.textContent)) errors.push(`week ${wk} preview: no root-for table`);
            // during the games (build/live.py on our own projection): the live line, points now, before-kickoff numbers
            if (W.live) {
              if (W.live.final + W.live.in_progress > 0) {
                if (!/Live: \d+ of \d+ games final/.test(pb.textContent)) errors.push(`week ${wk} preview: games started but no live status`);
                for (const t of P.teams) if (!(isFinite(t.now) && t.now >= 0 && t.now < 400)) errors.push(`week ${wk} preview ${t.code}: points now ${t.now}`);
                if (!/Points now/.test(pb.textContent)) errors.push(`week ${wk} preview: games started but no points now on the tab`);
                if (S && S.pre && !/Before kickoff/.test(pb.textContent)) errors.push(`week ${wk} preview: no before-kickoff numbers`);
              }
            }
          }
          continue;
        }
        for (const t of (W.ud ? W.ud.teams : [])) {
          run(`week ${wk} pod ` + t.code, () => ctx.__W16.w16Pod(t, W.ud.pods[t.pod], true, W));
          const pod = W.ud.pods[t.pod];
          if (!pod || pod.cards.filter((c) => c.sel).length !== 1) errors.push(`week ${wk} pod of ${t.code}: not exactly one selected team`);
          if (pod && pod.cards.some((c) => !c.me && !/^Opponent \d+$/.test(c.label))) errors.push(`week ${wk} pod of ${t.code}: an opponent is not anonymous`);
        }
        for (const t of (W.dk ? W.dk.teams : [])) {
          run(`week ${wk} lineup ` + t.code, () => ctx.__W16.w16Dk(t, W));
          if (t.roster.length < 18) errors.push(`week ${wk} lineup ${t.code}: only ${t.roster.length} players`);
          if (t.group && t.group.filter((c) => c.me).length !== 1) errors.push(`week ${wk} group of ${t.code}: not exactly one of your lineups`);
          if (t.group && t.group.some((c) => !c.me && !/^Opponent \d+$/.test(c.label))) errors.push(`week ${wk} group of ${t.code}: an opponent is not anonymous`);
          if (t.group && t.group.some((c) => c.p.length < 18)) errors.push(`week ${wk} group of ${t.code}: a card with under 18 players`);
          if (t.group && t.group.every((c) => isFinite(c.p_first)) && Math.abs(t.group.reduce((s, c) => s + c.p_first, 0) - 1) > 0.01) errors.push(`week ${wk} group of ${t.code}: chances to finish first don't add up to 1`);
        }
        const wb = byId[`tab-w${wk}`];
        if (wb && wb.all().filter((n) => n.tagName === 'TR').length < 20) errors.push(`week ${wk} tab: almost no table rows`);
        // the quick look at the top: one row per team still alive (each opens its pod or group), a status line, the games
        if (wb) {
          const rows = wb.all().filter((n) => n.tagName === 'BUTTON' && n.classList.contains('ql-row'));
          const want = (W.ud ? W.ud.teams.length : 0) + (W.dk ? W.dk.teams.length : 0);
          if (rows.length !== want) errors.push(`week ${wk} quick look: ${rows.length} team rows for ${want} teams`);
          if (!wb.all().some((n) => n.classList.contains('ql-status'))) errors.push(`week ${wk} quick look: no status line`);
          if ((W.games || []).length && (W.players || []).length && !wb.all().some((n) => n.classList.contains('ql-game'))) errors.push(`week ${wk} quick look: no games`);
          if ((W.games || []).length && (W.players || []).some((p) => Math.abs(p.total) >= 0.02) && !wb.all().some((n) => n.classList.contains('ql-rt-p'))) errors.push(`week ${wk} top line: no one to root for`);
          run(`week ${wk} quick look: open every team`, () => rows.forEach((b) => b.click()));
          // expected winnings (week 16): the tile, a worth on each team with a seat, the "most money first" order
          const hev = [W.ud && W.ud.head, W.dk && W.dk.head].filter((h) => h && isFinite(h.ev));
          if (hev.length) {
            const evSum = hev.reduce((s, h) => s + h.ev, 0);
            const want$ = '$' + Math.round(evSum).toLocaleString();
            if (!wb.textContent.includes(want$)) errors.push(`week ${wk}: expected winnings ${want$} not on the page`);
            const seats = [...(W.ud ? W.ud.teams : []), ...(W.dk ? W.dk.teams : [])].filter((t) => isFinite(t.seat)).length;
            const worths = wb.all().filter((n) => n.classList.contains('ql-worth')).length;
            if (seats && !worths) errors.push(`week ${wk} quick look: no team shows what it is worth`);
            const topN = wb.all().filter((n) => n.classList.contains('ql-top-c')).length;
            if (hev.length === 2 && W.ud && W.dk && topN !== 6) errors.push(`week ${wk} top line: ${topN} cells, want 6 (UD / DK / total advances and EV)`);
            // the order buttons are drawn only while games are left (a week with every game final has none)
            const mb = wb.all().find((n) => n.tagName === 'BUTTON' && n.textContent === 'Most money first');
            if (!mb && (W.games || []).length) errors.push(`week ${wk} quick look: no "Most money first" order`);
            else if (mb) run(`week ${wk} quick look: most money first`, () => mb.click());
            for (const t of [...(W.ud ? W.ud.teams : []), ...(W.dk ? W.dk.teams : [])]) {
              if (isFinite(t.seat) && !(t.seat > 0 && t.seat < 100000)) errors.push(`week ${wk} ${t.code}: a finals seat worth ${t.seat}`);
            }
          }
          if (W.schedule && W.schedule.length !== W.n_games) errors.push(`week ${wk}: ${W.schedule.length} games in the schedule, ${W.n_games} in the week`);
          const win = W.schedule ? ctx.__W16.qlWindow(W) : null;
          if (W.schedule && !(win && win[0] < win[1])) errors.push(`week ${wk}: no first kickoff / last game from the schedule`);
        }
      }
      // the page opens on the week's tab only between its first kickoff and the end of its last game
      if (ctx.__W16) {
        const at = (h) => new Date(Date.now() + h * 3600e3).toISOString();
        if (ctx.__W16.qlLive({ schedule: [{ kick: '2020-12-20T18:00:00Z' }], games: ['A at B'] })) errors.push('quick look: a 2020 week counts as being played');
        if (!ctx.__W16.qlLive({ schedule: [{ kick: at(-1) }, { kick: at(30) }], games: ['A at B'] })) errors.push('quick look: a week under way does not count as being played');
        if (ctx.__W16.qlLive({ schedule: [{ kick: at(2) }], games: ['A at B'] })) errors.push('quick look: a week before its first kickoff counts as being played');
        // with no address the page opens on the newest playoff week from before its kickoff to a week after its last game
        if (!ctx.__W16.qlRecent({ schedule: [{ kick: at(50) }], games: ['A at B'] })) errors.push('landing: a week before its kickoff does not open the page');
        if (!ctx.__W16.qlRecent({ schedule: [{ kick: at(-30) }], games: [], built: at(-25) })) errors.push('landing: a week that ended a day ago does not open the page');
        if (ctx.__W16.qlRecent({ schedule: [{ kick: '2020-12-20T18:00:00Z' }], games: [] })) errors.push('landing: a 2020 week opens the page');
      }
      // the quick look mid-week (made up: the first game final, the second on now with points in) and from an older file
      if (week16 && ctx.__W16 && byId['w16-body'] && week16.schedule && week16.schedule.length > 1) {
        const J = JSON.parse(JSON.stringify(week16)), S = J.schedule;
        // the real file may already have more games final: put every later game back to unplayed first
        for (const g of S.slice(1)) Object.assign(g, { final: false, status: null, away_score: null, home_score: null });
        Object.assign(S[0], { final: true, away_score: 24, home_score: 20 });
        Object.assign(S[1], { status: 'Q2 3:10', kick: new Date(Date.now() - 3600e3).toISOString(), away_score: 7, home_score: 3 });
        J.games = S.slice(1).map((g) => g.game);
        for (const p of J.players) if (p.team === S[1].away || p.team === S[1].home) Object.assign(p, { pts: 7.5, status: 'Q2 3:10' });
        if (J.ud) for (const pod of J.ud.pods) for (const c of pod.cards) c.pts = 10 + (c.exp || 0) / 10;
        for (const t of J.dk ? J.dk.teams : []) for (const c of t.group || []) c.now = 12.5;
        const body = byId['w16-body'];
        body.replaceChildren();
        run('week 16 quick look mid-week', () => ctx.__W16.drawLate(J));
        if (!/1 of \d+ games final/.test(body.textContent)) errors.push('week 16 mid-week: no "games final" status');
        // the game cards hang off the players to sweat: a file written after the last game has none left
        if ((J.players || []).length && !body.all().some((n) => n.classList.contains('ql-game') && n.classList.contains('on'))) errors.push('week 16 mid-week: no game on now');
        run('week 16 mid-week rows', () => body.all().filter((n) => n.tagName === 'BUTTON').forEach((b) => b.click()));
        const O = JSON.parse(JSON.stringify(week16));
        delete O.schedule;
        body.replaceChildren();
        run('week 16 from a file without the schedule', () => ctx.__W16.drawLate(O));
        if (body.all().filter((n) => n.tagName === 'BUTTON' && n.classList.contains('ql-row')).length < 1) errors.push('week 16 without a schedule: no quick look');
      }
      // the same page once the week is over, with results in (made up here: every game final, each lineup a result)
      if (week16 && ctx.__W16 && byId['tab-w16']) {
        const J = JSON.parse(JSON.stringify(week16));
        J.games = []; J.players = [];
        if (J.ud) { J.ud.final = true; J.ud.head.reached = J.ud.teams.filter((t) => t.now).length; }
        J.dk.teams.forEach((t, i) => { t.res = { place: i % 12 + 1, size: 12, pts: 150.5, cash: i ? 0 : 50, ticket: i ? 0 : 400, adv: !i, settled: true, how: i ? 'tournament' : 'exact' }; });
        Object.assign(J.dk.head, { results: J.dk.teams.length, settled: true, won: 1, cash: 50, tickets: 400 });
        J.dk.unlinked = [{ contest: '$300K Play-Action', place: 4, size: 12, pts: 140.1, cash: 0, ticket: 0, adv: false, settled: true, how: 'unresolved' }];
        const body = byId['w16-body'];
        if (body) body.replaceChildren();
        run('week 16 after the week, with results', () => ctx.__W16.drawLate(J));
        for (const t of J.dk.teams) run('week 16 lineup with a result ' + t.code, () => ctx.__W16.w16Dk(t, J));
        if (body && !body.all().some((n) => /Week 16 is over/.test(n.textContent || ''))) errors.push('week 16 after the week: no "Week 16 is over" status');
        if (body) { body.replaceChildren(); run('week 16 redraw', () => ctx.__W16.drawLate(week16)); }
      }
      if ((!week16 || !ctx.__W16) && byId['tab-w16']) errors.push('week 16 tab without week16.json or w16.js');
      const pb = byId['tab-playoffs'];
      if (pb && pb.all().filter((n) => n.tagName === 'TR').length < 20) errors.push('playoffs tab: almost no table rows');
    } else if (byId['tab-playoffs']) errors.push('playoffs tab without playoffs.json or playoffs.js');
    // the site's three parts: index.html's tab rows match app.js SECTIONS, every tab is in exactly one part, and each
    // part's button opens one of its own tabs with only its tab row showing
    if (T.SECTIONS) {
      const S = T.SECTIONS;
      for (const sec of Object.keys(S)) if (JSON.stringify(S[sec]) !== JSON.stringify(tabSets[sec] || [])) errors.push(`part ${sec}: app.js lists ${S[sec].join(',')}, index.html ${(tabSets[sec] || []).join(',')}`);
      for (const sec of Object.keys(tabSets)) if (!S[sec]) errors.push(`index.html has a tab row for ${sec}, which app.js SECTIONS does not list`);
      const all = Object.values(S).flat();
      if (new Set(all).size !== all.length) errors.push('a tab is in two parts');
      for (const name of Object.keys(T.TABS)) if (!all.includes(name)) errors.push(`tab ${name} is in no part`);
      for (const name of all) if (!T.TABS[name]) errors.push(`part lists ${name}, which has no tab`);
      for (const sec of Object.keys(S)) if (!secNav.children.some((b) => b.dataset.sec === sec)) errors.push(`no button for part ${sec}`);
      for (const b of secNav.children) {
        const sec = b.dataset.sec;
        run('part ' + sec, () => b.click());
        const act = body.querySelector('section.tab.active'), name = act ? act.id.slice(4) : null;
        if (!(S[sec] || []).includes(name)) errors.push(`part ${sec}: its button opened ${name}`);
        if (b.getAttribute('aria-pressed') !== 'true') errors.push(`part ${sec}: its button is not marked pressed`);
        for (const x of secNav.children) if (x !== b && x.getAttribute('aria-pressed') === 'true') errors.push(`part ${sec}: ${x.dataset.sec} still marked pressed`);
        for (const set of nav.children) if (!!set.hidden !== (set.dataset.sec !== sec)) errors.push(`part ${sec}: the ${set.dataset.sec} tab row is ${set.hidden ? 'hidden' : 'showing'}`);
        // a tab opened from anywhere switches the part too
        const other = Object.keys(S).find((x) => x !== sec);
        run('tab across parts', () => T.activate(S[other][S[other].length - 1]));
        if (secNav.children.find((x) => x.dataset.sec === other).getAttribute('aria-pressed') !== 'true') errors.push(`opening ${S[other][S[other].length - 1]} did not switch to part ${other}`);
      }
      // with Week 17 hidden (no week17.json), the Sweat button opens Week 16
      const w17b = nav.all().find((n) => n.dataset && n.dataset.tab === 'w17');
      if (w17b && w17b.hidden) {
        // (the part's memory is already set by the loop above, so ask which tab it opens fresh)
        const f = T.sectionFirst('sweat');
        if (f !== 'w16') errors.push(`with Week 17 hidden the Sweat part would open ${f}`);
        if (T.shownOr('w17') !== 'w16') errors.push(`with Week 17 hidden the address #w17 would open ${T.shownOr('w17')}`);
      }
      // addresses: the 2026 season's page is #2026; the old #overview takes the landing rule
      {
        const want = [['overview', '#2026'], ['fame', '#fame']];
        for (const [t, h] of want) if (T.hashOf(t) !== h) errors.push(`the address of ${t} is ${T.hashOf(t)}, not ${h}`);
        const back = [['2026', 'overview'], ['overview', ''], ['fame', 'fame'], ['', '']];
        for (const [h, t] of back) if (T.tabOfHash(h) !== t) errors.push(`#${h} reads as tab '${T.tabOfHash(h)}', not '${t}'`);
        // a part's own button does nothing while that part is open
        run('own part button', () => { T.activate('fame'); T.openSection('history'); });
        const a3 = body.querySelector('section.tab.active');
        if (!a3 || a3.id !== 'tab-fame') errors.push(`the History button, pressed on the Hall of fame, opened ${a3 ? a3.id : 'nothing'}`);
      }
      // a part's button returns to the tab last open in it
      run('part memory', () => { T.activate('fame'); T.activate('w15'); T.openSection('history'); });
      const act = body.querySelector('section.tab.active');
      if (!act || act.id !== 'tab-fame') errors.push(`the History button did not return to Hall of fame (opened ${act ? act.id : 'nothing'})`);
    } else errors.push('app.js has no SECTIONS');
    // the two "At a glance" pages
    if (ctx.__H && seasons) {
      await new Promise((r) => setImmediate(r));
      run('history tab', () => T.activate('history'));
      const hb = byId['history-body'];
      const cards = hb ? hb.all().filter((n) => n.classList.contains('road-card')) : [];
      if (cards.length < seasons.seasons.length) errors.push(`history: ${cards.length} season cards for ${seasons.seasons.length} seasons`);
      if (hb && !hb.all().some((n) => n.tagName === 'OL' && n.children.length)) errors.push('history: no best-finishes list');
      if (hb && hb.all().filter((n) => n.tagName === 'A').length < 4) errors.push('history: fewer than 4 links to the detail');
      const G = await ctx.__H.loadGlance();
      for (const s of seasons.seasons) {
        const R = ctx.__H.roadOf(G, s.season), dk = R.rows.find((r) => r.site === 'DraftKings');
        if (!dk) { errors.push(`history ${s.season}: no DraftKings row`); continue; }
        if (dk.steps[0].n !== s.teams.toLocaleString() || dk.steps[1].n !== String(s.r2.n)) errors.push(`history ${s.season}: DraftKings counts differ from seasons.json`);
        if (Math.abs(dk.net - s.net) > 0.01) errors.push(`history ${s.season}: DraftKings net differs from seasons.json`);
        if (s.r4.n && dk.steps[3].n !== String(s.r4.n)) errors.push(`history ${s.season}: ${dk.steps[3].n} finals, seasons.json has ${s.r4.n}`);
      }
      const fr = ctx.__H.fameRows(G.J);
      if (fr.length < (seasons.fame || []).length) errors.push('history: fewer finals than the Hall of fame lists');
      run('2026 at a glance', () => T.activate('overview'));
      const sg = byId['season-glance'];
      if (!sg || !sg.all().some((n) => n.classList.contains('road-card'))) errors.push('2026 at a glance: no season card');
    }
    // site usability: the links between and within tabs go somewhere, and the money summary adds up
    {
      const idsIn = (box) => new Set(box.all().map((n) => n.id).filter(Boolean));
      const jumpsOk = (label, box, min) => {
        if (!box) return;
        const links = box.all().filter((n) => n.tagName === 'A' && n.getAttribute('data-jump'));
        if (links.length < min) errors.push(`${label}: ${links.length} section links, expected ${min}+`);
        const ids = idsIn(box);
        for (const a of links) if (!ids.has(a.getAttribute('data-jump')) && !byId[a.getAttribute('data-jump')]) errors.push(`${label}: link to a missing section ${a.getAttribute('data-jump')}`);
      };
      for (const m of html.matchAll(/data-jump="([\w-]+)"/g)) if (!html.includes(`id="${m[1]}"`)) errors.push('index.html: a section link to the missing id ' + m[1]);
      jumpsOk('seasons tab', byId['seasons-body'], 8);
      if (playoffs && byId['playoffs-body']) jumpsOk('playoffs tab', byId['playoffs-body'], 3);
      const sh = byId['start-here'];
      if (sh && sh.all().filter((n) => n.tagName === 'A').length < 5) errors.push('overview: fewer than 5 start-here links');
      if (week15 && byId['w15-results']) {
        const n = byId['w15-results'].all().filter((x) => x.tagName === 'A' && x.classList.contains('team-link')).length;
        if (n < week15.dk.teams.length) errors.push(`week 15 results: ${n} team links for ${week15.dk.teams.length} DraftKings teams`);
      }
      if (seasons && typeof ctx.moneyAllTime === 'function') {
        const A = ctx.moneyAllTime(Object.assign({}, seasons, { udm: udMoney }));
        const want = seasons.seasons.reduce((a, s) => a + s.cash - s.fees, 0) + (seasons.playoffs || []).reduce((a, p) => a + p.cash - p.fees, 0) +
          (udMoney ? udMoney.seasons.reduce((a, r) => a + r.won - r.cost, 0) : 0);
        if (Math.abs(A.total.net - want) > 0.05) errors.push(`money summary: total ${A.total.net.toFixed(2)}, the files add to ${want.toFixed(2)}`);
        if (Math.abs(A.rows.reduce((a, r) => a + r.net, 0) - A.total.net) > 0.05) errors.push('money summary: the seasons do not add up to the total');
        const card = byId['seasons-body'] && byId['seasons-body'].all().find((n) => n.id === 'seasons-money');
        if (!card) errors.push('seasons tab: no money summary card');
        else {
          for (const th of card.all().filter((n) => n.tagName === 'TH')) run('money summary sort', () => th.click());
          const trs = card.all().filter((n) => n.tagName === 'TR');
          if (!trs.length || !trs[trs.length - 1].classList.contains('total')) errors.push('money summary: the total row is not last after sorting');
        }
      } else if (seasons) errors.push('seasons.js has no moneyAllTime');
    }
    const dk = data.dk_w15;
    if (dk && dk.available) {
      run('all DK week 15 groups', () => dk.pods.forEach((p, i) => ctx.__DK.openDkW15(dk, i)));
      dk.pods.forEach((p, i) => { if (p.cards.filter((c) => c.sel).length !== 1) errors.push(`DK group ${i}: ${p.cards.filter((c) => c.sel).length} selected cards`); });
    } else if (dk && byId['w15-dk'] && !/not synced/i.test(byId['w15-dk'].all().map((n) => n.textContent || '').join(' '))) errors.push('DK week 15 note missing');
    if (/"(userName|userKey|entryKey|ContestKey|LineupId|ContestEntryKey)"/.test(JSON.stringify(data))) errors.push('site.json carries a DraftKings id');
  } else errors.push('app did not expose its functions');
  console.log(JSON.stringify({ errors, counts }, null, 1));
  if (errors.length) { console.error('SMOKE TEST FAILED'); process.exit(1); }
  console.log('smoke test passed');
})();
