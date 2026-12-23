/* UE Digest 前端：主题切换、L1/L2 渐进展开、全部展开/收起、标签筛选、搜索高亮、已读/收藏、键盘快捷键、导入导出 */
(function () {
  'use strict';
  var root = document.documentElement, body = document.body;
  var ROOT = body.dataset.root || '', KIND = body.dataset.kind || 'list';
  var $ = function (s, c) { return (c || document).querySelector(s); };
  var $$ = function (s, c) { return [].slice.call((c || document).querySelectorAll(s)); };

  var CHEV_SVG = '<svg class="chev" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 6l4 4 4-4"/></svg>';

  // ───────── 主题切换 (默认浅色，持久化 localStorage) ─────────
  var tbtn = $('#theme');
  if (tbtn) {
    tbtn.addEventListener('click', function () {
      var cur = root.dataset.theme === 'dark' ? 'dark' : 'light';
      var next = cur === 'dark' ? 'light' : 'dark';
      root.dataset.theme = next;
      try { localStorage.setItem('theme', next); } catch (e) {}
    });
  }

  // ───────── 本地阅读状态 ─────────
  var KEY = 'digest.state.v1', mem = null;
  function emptyState() { return { v: 1, read: {}, star: {}, snap: {} }; }
  function loadState() {
    var s;
    try { s = JSON.parse(localStorage.getItem(KEY) || 'null'); } catch (e) { s = mem; }
    if (!s || typeof s !== 'object') s = mem || emptyState();
    s.read = s.read || {}; s.star = s.star || {}; s.snap = s.snap || {};
    return s;
  }
  var state = loadState();
  function saveState() {
    mem = state;
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {}
  }
  window.addEventListener('storage', function (e) {
    if (e.key === KEY) { state = loadState(); refreshAll(); }
  });
  var now = function () { return Date.now(); };
  function isRead(id) { return !!state.read[id]; }
  function isStar(id) { return !!state.star[id]; }

  // ───────── 工具：安全 HTML 与 4 段式摘要解析 (与 build.py 一致) ─────────
  function escHtml(s) {
    return String(s == null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  function inlineFmt(s) {
    return escHtml(s).replace(/`([^`\n]+)`/g, '<code>$1</code>');
  }
  function formatBulletHtml(text) {
    var m = text.match(/^([^。：:\n]{2,76})：(.*)$/);
    if (m && (m[1].split('`').length - 1) % 2 === 0 && m[2].trim()) {
      return '<strong>' + inlineFmt(m[1]) + '</strong>：' + inlineFmt(m[2].trim());
    }
    return inlineFmt(text);
  }
  var SEC_NAMES_4 = ['解决什么问题', '应用场景', '技术要点', '怎么工作的'];
  function parseStructured(summary) {
    var s = String(summary || '').trim();
    if (!s) return { structured: false, raw: [], note: '' };
    var has = SEC_NAMES_4.some(function (k) { return s.indexOf('【' + k + '】') >= 0; });
    if (!has) {
      var paras = s.split(/\n\s*\n/).map(function (p) { return p.trim(); }).filter(Boolean);
      var note = '';
      if (paras.length > 1 && /^(注|说明)[：:]/.test(paras[paras.length - 1])) {
        note = paras.pop();
      }
      return { structured: false, raw: paras, note: note };
    }
    var parts = {}, order = [], re = /【(解决什么问题|应用场景|技术要点|怎么工作的)】/g;
    var matches = [], m;
    while ((m = re.exec(s)) !== null) matches.push({ key: m[1], start: m.index, end: re.lastIndex });
    for (var i = 0; i < matches.length; i++) {
      var cur = matches[i];
      var nextStart = i + 1 < matches.length ? matches[i + 1].start : s.length;
      parts[cur.key] = s.slice(cur.end, nextStart).trim();
      order.push(cur.key);
    }
    var note2 = '';
    if (order.length) {
      var lastKey = order[order.length - 1];
      var ps = parts[lastKey].split(/\n\s*\n/).map(function (p) { return p.trim(); }).filter(Boolean);
      if (ps.length > 1 && /^(注|说明)[：:]/.test(ps[ps.length - 1])) {
        note2 = ps.pop();
        parts[lastKey] = ps.join('\n\n');
      }
    }
    return { structured: true, parts: parts, note: note2 };
  }
  function extractOneliner(summary, why) {
    var w = String(why || '').replace(/【[^】]+】/g, '').trim();
    if (w) return w.replace(/\s+/g, ' ');
    var parsed = parseStructured(summary);
    var src = parsed.structured && parsed.parts['解决什么问题']
      ? parsed.parts['解决什么问题']
      : String(summary || '');
    src = src.replace(/【[^】]+】/g, '').replace(/\s+/g, ' ').trim();
    if (!src) return '(没有摘要，点“原文”查看)';
    var m = src.match(/^(.{12,130}?[。！？])/);
    if (m) return m[1].trim();
    return src.length > 120 ? src.slice(0, 118).replace(/[，、；,;:]+$/, '') + '…' : src;
  }
  function buildDetailInnerHtml(d) {
    var parts = [];
    // 元信息条
    var metaItems = [];
    if (d.source) metaItems.push('<span>来源：<b>' + escHtml(d.source) + '</b></span>');
    if (d.pub) metaItems.push('<span>发布：<b>' + escHtml(d.pub) + '</b></span>');
    if (d.ver) metaItems.push('<span>适用版本：<b>' + escHtml(d.ver) + '</b></span>');
    if (d.date && d.sec !== 'feeds') metaItems.push('<span>收录：<b>' + escHtml(d.date) + '</b></span>');
    if (metaItems.length) parts.push('<div class="detail-meta">' + metaItems.join('') + '</div>');

    var p = parseStructured(d.summary);
    if (p.structured) {
      var gridBoxes = [];
      if (p.parts['解决什么问题']) {
        gridBoxes.push('<div class="d-box"><div class="d-label">解决什么问题</div><p>' + inlineFmt(p.parts['解决什么问题']).replace(/\n+/g, '<br>') + '</p></div>');
      }
      if (p.parts['应用场景']) {
        gridBoxes.push('<div class="d-box"><div class="d-label">应用场景</div><p>' + inlineFmt(p.parts['应用场景']).replace(/\n+/g, '<br>') + '</p></div>');
      }
      if (gridBoxes.length) parts.push('<div class="d-grid">' + gridBoxes.join('') + '</div>');
      if (p.parts['技术要点']) {
        var lines = p.parts['技术要点'].split('\n').map(function (l) { return l.trim(); }).filter(Boolean);
        var intros = [], bullets = [], inList = false;
        lines.forEach(function (ln) {
          var bm = ln.match(/^(?:[-•*]\s+|\d+\.\s+|\d+[）)、]\s*)(.*)$/);
          if (bm) { inList = true; bullets.push(bm[1].trim()); }
          else if (inList && bullets.length) { bullets[bullets.length - 1] += ' ' + ln; }
          else intros.push(ln);
        });
        var techHtml = '<div class="d-block"><div class="d-block-title">技术要点</div>';
        intros.forEach(function (x) { techHtml += '<p class="d-intro">' + inlineFmt(x) + '</p>'; });
        if (bullets.length) {
          techHtml += '<ul class="d-list">' + bullets.map(function (b) { return '<li>' + formatBulletHtml(b) + '</li>'; }).join('') + '</ul>';
        }
        techHtml += '</div>';
        parts.push(techHtml);
      }
      if (p.parts['怎么工作的']) {
        var wps = p.parts['怎么工作的'].split(/\n\s*\n/).map(function (x) { return x.trim(); }).filter(Boolean);
        parts.push('<div class="d-block"><div class="d-block-title">怎么工作的</div>' +
          wps.map(function (x) { return '<p class="d-prose">' + inlineFmt(x).replace(/\n/g, '<br>') + '</p>'; }).join('') + '</div>');
      }
    } else if (p.raw.length) {
      parts.push('<div class="d-block">' + p.raw.map(function (x) { return '<p class="d-prose">' + inlineFmt(x).replace(/\n/g, '<br>') + '</p>'; }).join('') + '</div>');
      if (d.why) {
        parts.push('<div class="d-try"><h4>为什么有用</h4><p>' + inlineFmt(d.why) + '</p></div>');
      }
    }
    if (d['try']) {
      parts.push('<div class="d-try"><h4>值得试</h4><p>' + inlineFmt(d['try']) + '</p></div>');
    }
    if (d.tries && d.tries.length) {
      parts.push('<div class="d-try"><h4>值得试的点</h4><ul>' + d.tries.map(function (t) { return '<li>' + inlineFmt(t) + '</li>'; }).join('') + '</ul></div>');
    }
    if (p.note) {
      parts.push('<div class="d-note">' + inlineFmt(p.note) + '</div>');
    }
    return parts.join('');
  }
  function shortSource(src) {
    return String(src || '').replace(/[（(][^）)]{3,}[）)]/g, '').trim() || String(src || '');
  }
  function detectWebGame(d) {
    var hay = [d.title, d.source, (d.topics || []).join(' ')].join(' ').toLowerCase();
    return /(webgpu|webgl|three\.js|babylon\.js|网页游戏|web\s*游戏|浏览器\s*3d|html5\s*canvas|foundplay|phaser|playcanvas|ocean-wasm)/.test(hay);
  }

  // ───────── 统一条目对象 ─────────
  var items = [];
  function fromCard(el) {
    return {
      id: el.dataset.id,
      sec: el.dataset.sec || '',
      topics: (el.dataset.topics || '').split('|').filter(Boolean),
      tags: (el.dataset.tags || '').split('|').filter(Boolean),
      dir: el.dataset.dir || '',
      date: el.dataset.date || '',
      key: el.dataset.key || '',
      text: el.dataset.text || '',
      source: el.dataset.source || '',
      el: el
    };
  }
  function itemText(d) {
    return [d.title, d.source, d.summary, (d.topics || []).join(' '), d.dir || '', d.date, d.ver || '',
      (d.tries || []).join(' '), d.why || '', d['try'] || ''].join(' ').toLowerCase();
  }
  function fromData(d) {
    var tags = [];
    if (d.sec === 'ue') tags.push('ue-render');
    if ((d.topics || []).indexOf('移动端') >= 0) tags.push('mobile');
    if ((d.topics || []).indexOf('HLOD') >= 0) tags.push('hlod');
    if (detectWebGame(d)) tags.push('web-game');
    if (d.dir === '图形渲染') tags.push('render');
    if (d.dir === '游戏开发') tags.push('game');
    if (d.dir === 'AI 工具') tags.push('ai');
    return {
      id: d.id, sec: d.sec, topics: d.topics || [], tags: tags, dir: d.dir || '',
      date: d.date, key: d.key, text: itemText(d), source: d.source, el: null, data: d
    };
  }
  function snapOf(it) {
    var d = it.data;
    if (d) return {
      title: d.title, url: d.url, source: d.source, date: d.date, pub: d.pub,
      sec: d.sec, topics: d.topics, dir: d.dir, tc: d.tc, summary: (d.summary || '').slice(0, 600)
    };
    var el = it.el, a = $('a.orig', el), ol = $('.entry-oneliner', el);
    return {
      title: a ? a.textContent : '', url: a ? a.href : '', source: it.source,
      date: it.date, pub: '', sec: it.sec, topics: it.topics, dir: it.dir, tc: [],
      summary: ol ? ol.textContent : ''
    };
  }

  // ───────── 状态同步到 UI ─────────
  function applyCard(el) {
    var id = el.dataset.id, r = isRead(id), s = isStar(id);
    el.classList.toggle('read', r);
    el.classList.toggle('starred', s);
    var st = $('.star', el), rd = $('.rd', el);
    if (st) {
      st.setAttribute('aria-pressed', s ? 'true' : 'false');
      st.textContent = s ? '★' : '☆';
      st.title = s ? '取消收藏 (s)' : '收藏 (s)';
    }
    if (rd) {
      rd.setAttribute('aria-pressed', r ? 'true' : 'false');
      rd.textContent = r ? '✓ 已读' : '标记已读';
      rd.title = r ? '点击标为未读 (m)' : '点击标为已读 (m)';
    }
  }
  var ids = null;
  function updateCounters() {
    var u = $('#unread'), t = $('#total');
    if (u && t) {
      var list = items.length ? items : $$('.item').map(fromCard);
      t.textContent = list.length;
      u.textContent = list.filter(function (i) { return !isRead(i.id); }).length;
    }
    if (ids) {
      ['ue', 'picks', 'feeds'].forEach(function (k) {
        var b = $('[data-badge="' + k + '"]'); if (!b) return;
        var n = (ids[k] || []).filter(function (i) { return !state.read[i]; }).length;
        b.textContent = n; b.hidden = !n; b.title = n + ' 条未读';
      });
      var sb = $('[data-badge="star"]');
      if (sb) {
        var n2 = Object.keys(state.star).length;
        sb.textContent = '★' + n2; sb.hidden = !n2; sb.title = n2 + ' 条收藏';
      }
    }
    syncToggleAllBtn();
  }
  function visibleCards() {
    return $$('.item.entry').filter(function (e) { return !e.hidden && e.offsetParent !== null; });
  }
  function syncToggleAllBtn() {
    var btn = $('#toggle-all'); if (!btn) return;
    var vis = visibleCards();
    if (!vis.length) { btn.disabled = true; return; }
    btn.disabled = false;
    var allOpen = vis.every(function (el) { return el.classList.contains('open'); });
    btn.textContent = allOpen ? '全部收起' : '全部展开';
    btn.setAttribute('aria-expanded', allOpen ? 'true' : 'false');
  }
  function refreshAll() {
    $$('.item').forEach(applyCard);
    updateCounters();
    if (typeof run === 'function' && (F.st || KIND === 'search')) run(true);
  }

  // ───────── 展开 / 收起 L2 详情 ─────────
  function itemOf(el) {
    var id = el.dataset.id;
    for (var i = 0; i < items.length; i++) if (items[i].id === id) return items[i];
    return fromCard(el);
  }
  function setRead(id, v) { if (v) state.read[id] = now(); else delete state.read[id]; }
  function setStar(it, v) {
    if (v) { state.star[it.id] = now(); state.snap[it.id] = snapOf(it); }
    else { delete state.star[it.id]; delete state.snap[it.id]; }
  }
  function afterChange(el) {
    saveState();
    var id = el && el.dataset.id;
    $$('.item').forEach(function (x) { if (!id || x.dataset.id === id) applyCard(x); });
    updateCounters();
  }
  function setOpen(el, open, markAsRead) {
    el.classList.toggle('open', open);
    var t = $('.act-tog', el);
    if (t) {
      t.setAttribute('aria-expanded', open ? 'true' : 'false');
      var lbl = $('.tog-lbl', t);
      if (lbl) lbl.textContent = open ? '收起' : '展开详情';
    }
    var cl = $('.act-close', el);
    if (cl) cl.setAttribute('aria-expanded', open ? 'true' : 'false');
    if (open && markAsRead && !isRead(el.dataset.id)) {
      setRead(el.dataset.id, true);
      afterChange(el);
    } else {
      syncToggleAllBtn();
    }
  }
  function toggleOpen(el) {
    setOpen(el, !el.classList.contains('open'), true);
  }
  function openOriginal(el) {
    var a = $('a.orig', el); if (!a) return;
    window.open(a.href, '_blank', 'noopener');
    if (!isRead(el.dataset.id)) { setRead(el.dataset.id, true); afterChange(el); }
  }

  // 全局点击委托
  document.addEventListener('click', function (e) {
    var t = e.target; if (!t.closest) return;
    var el = t.closest('.item.entry');
    if (!el) return;
    if (t.closest('a.orig, a.act-ext, a.permalink')) {
      if (!isRead(el.dataset.id)) { setRead(el.dataset.id, true); afterChange(el); }
      select(el, false);
      return;
    }
    var btn = t.closest('button');
    if (btn) {
      if (btn.classList.contains('star')) {
        setStar(itemOf(el), !isStar(el.dataset.id)); afterChange(el); select(el, false); return;
      }
      if (btn.classList.contains('rd')) {
        setRead(el.dataset.id, !isRead(el.dataset.id)); afterChange(el); select(el, false); return;
      }
      if (btn.classList.contains('act-tog') || btn.classList.contains('act-close')) {
        toggleOpen(el); select(el, false); return;
      }
    }
    if (t.closest('.entry-row')) {
      toggleOpen(el); select(el, false);
    }
  });

  // 全部展开 / 全部收起
  var togAllBtn = $('#toggle-all');
  if (togAllBtn) {
    togAllBtn.addEventListener('click', function () {
      var vis = visibleCards(); if (!vis.length) return;
      var willOpen = !vis.every(function (el) { return el.classList.contains('open'); });
      vis.forEach(function (el) { setOpen(el, willOpen, false); });
      syncToggleAllBtn();
    });
  }

  // ───────── Toast 提示 ─────────
  function toast(msg, undo) {
    var t = $('#toast'); if (!t) return;
    t.innerHTML = '';
    var s = document.createElement('span'); s.textContent = msg; t.appendChild(s);
    if (undo) {
      var b = document.createElement('button'); b.type = 'button'; b.textContent = '撤销';
      b.onclick = function () { undo(); t.hidden = true; }; t.appendChild(b);
    }
    t.hidden = false; clearTimeout(toast.tm);
    toast.tm = setTimeout(function () { t.hidden = true; }, 7000);
  }

  // ───────── 键盘快捷键 ─────────
  var cur = null;
  function select(el, scroll) {
    if (cur) cur.classList.remove('sel');
    cur = el; if (!el) return;
    el.classList.add('sel');
    if (scroll) el.scrollIntoView({ block: 'center', behavior: 'auto' });
  }
  document.addEventListener('keydown', function (e) {
    var tg = e.target, tag = tg && tg.tagName;
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT' || (tg && tg.isContentEditable)) {
      if (e.key === 'Escape') tg.blur();
      return;
    }
    var k = e.key, list;
    if (k === 'j' || k === 'k') {
      list = visibleCards(); if (!list.length) return;
      var i = cur ? list.indexOf(cur) : -1;
      if (k === 'j') {
        if (i === list.length - 1) { var mb = $('#more'); if (mb && !mb.hidden) { mb.click(); list = visibleCards(); } }
        i = Math.min(list.length - 1, i + 1);
      } else i = Math.max(0, i - 1);
      select(list[i], true); e.preventDefault();
    } else if (k === 'o') {
      if (cur) { openOriginal(cur); e.preventDefault(); }
    } else if (k === 'e' || k === 'Enter' || k === ' ') {
      if ((k === 'Enter' || k === ' ') && (tag === 'BUTTON' || tag === 'A')) return;
      if (cur) { toggleOpen(cur); e.preventDefault(); }
    } else if (k === 's') {
      if (cur) { setStar(itemOf(cur), !isStar(cur.dataset.id)); afterChange(cur); }
    } else if (k === 'm') {
      if (cur) { setRead(cur.dataset.id, !isRead(cur.dataset.id)); afterChange(cur); }
    } else if (k === 'Escape') {
      if (cur && cur.classList.contains('open')) { setOpen(cur, false, false); }
    } else if (k === '/') {
      var q = $('#q'); if (q) { q.focus(); q.select(); e.preventDefault(); }
    }
  });

  // ───────── 全部已读 (带撤销) ─────────
  function markAll(list) {
    var prev = {}, n = 0;
    list.forEach(function (i) { if (!state.read[i.id]) { prev[i.id] = true; state.read[i.id] = now(); n++; } });
    if (!n) { toast('当前列表已全部标记为已读'); return; }
    saveState(); refreshAll();
    toast('已将 ' + n + ' 条标为已读', function () {
      Object.keys(prev).forEach(function (id) { delete state.read[id]; });
      saveState(); refreshAll();
    });
  }

  // ───────── 导出 / 导入阅读数据 ─────────
  function exportState() {
    var data = { app: 'ue-digest', version: 1, exported: new Date().toISOString(), read: state.read, star: state.star, snap: state.snap };
    var blob = new Blob([JSON.stringify(data, null, 1)], { type: 'application/json' });
    var a = document.createElement('a'); a.href = URL.createObjectURL(blob);
    a.download = 'digest-state-' + new Date().toISOString().slice(0, 10) + '.json';
    document.body.appendChild(a); a.click(); a.remove();
    setTimeout(function () { URL.revokeObjectURL(a.href); }, 2000);
    toast('已导出：已读 ' + Object.keys(state.read).length + ' 条，收藏 ' + Object.keys(state.star).length + ' 条');
  }
  function validImport(d) {
    return d && typeof d === 'object' && d.read && d.star && typeof d.read === 'object' && typeof d.star === 'object';
  }
  function importState(text, replace) {
    var d; try { d = JSON.parse(text); } catch (e) { toast('导入失败：不是有效的 JSON'); return false; }
    if (!validImport(d)) { toast('导入失败：文件格式不对'); return false; }
    var snap = d.snap && typeof d.snap === 'object' ? d.snap : {};
    if (replace) state = emptyState();
    Object.keys(d.read).forEach(function (id) { state.read[id] = Math.max(state.read[id] || 0, +d.read[id] || 1); });
    Object.keys(d.star).forEach(function (id) { state.star[id] = Math.max(state.star[id] || 0, +d.star[id] || 1); if (snap[id]) state.snap[id] = snap[id]; });
    saveState(); refreshAll();
    toast((replace ? '已覆盖导入' : '已合并导入') + '：已读 ' + Object.keys(state.read).length + ' 条，收藏 ' + Object.keys(state.star).length + ' 条');
    return true;
  }
  var fileIn = $('#file'), importMode = 'merge';
  if (fileIn) {
    var ex = $('#export'), im = $('#import'), ir = $('#importreplace');
    if (ex) ex.addEventListener('click', exportState);
    if (im) im.addEventListener('click', function () { importMode = 'merge'; fileIn.value = ''; fileIn.click(); });
    if (ir) ir.addEventListener('click', function () { importMode = 'replace'; fileIn.value = ''; fileIn.click(); });
    fileIn.addEventListener('change', function () {
      var f = fileIn.files[0]; if (!f) return;
      var r = new FileReader(); r.onload = function () { importState(String(r.result), importMode === 'replace'); }; r.readAsText(f);
    });
  }
  window.__digest = { importState: importState, getState: function () { return state; } };

  // ───────── 首页 / 合刊 / 方向页：标签筛选 Pill ─────────
  function initOverview() {
    items = $$('.item.entry').map(fromCard);
    $$('.item.entry').forEach(applyCard);
    var ma = $('#markall');
    if (ma) ma.addEventListener('click', function () {
      var vis = visibleCards().map(fromCard);
      markAll(vis.length ? vis : items);
    });
    var pills = $$('#pillf .pill');
    if (pills.length) {
      var sections = $$('.digest-section[data-filterable]');
      var emptyMsg = $('#filter-empty');
      pills.forEach(function (btn) {
        btn.addEventListener('click', function () {
          var tag = btn.dataset.tag || 'all';
          pills.forEach(function (b) { b.classList.toggle('active', b === btn); });
          var n = 0;
          items.forEach(function (it) {
            var show = tag === 'all' || it.tags.indexOf(tag) >= 0;
            it.el.hidden = !show;
            if (show) n++;
          });
          sections.forEach(function (sec) {
            sec.hidden = !$('.item.entry:not([hidden])', sec);
          });
          if (emptyMsg) emptyMsg.hidden = n > 0;
          syncToggleAllBtn();
        });
      });
    }
    updateCounters();
  }

  // ───────── 单日页：默认全部收起，只提供计数与批量操作 ─────────
  function initDay() {
    items = $$('#list .item.entry').map(fromCard);
    $$('.item.entry').forEach(applyCard);
    var ma = $('#markall');
    if (ma) ma.addEventListener('click', function () { markAll(items); });
    updateCounters();
  }

  // ───────── 筛选 / 搜索 / 排序 / 高亮 ─────────
  var F = { q: '', topic: '', sec: '', dir: '', st: '', from: '', to: '', sort: 'new', src: '' };
  var run = null, lastMatched = [];
  var qEl = $('#q');
  function words() { return F.q.toLowerCase().split(/\s+/).filter(Boolean); }
  function match(it, ws) {
    if (F.sec && it.sec !== F.sec) return false;
    if (F.dir && it.dir !== F.dir) return false;
    if (F.topic && it.topics.indexOf(F.topic) < 0) return false;
    if (F.src && it.source !== F.src) return false;
    if (F.from && it.date < F.from) return false;
    if (F.to && it.date > F.to) return false;
    if (F.st === 'unread' && isRead(it.id)) return false;
    if (F.st === 'star' && !isStar(it.id)) return false;
    for (var i = 0; i < ws.length; i++) if (it.text.indexOf(ws[i]) < 0) return false;
    return true;
  }
  function clearMarks(el) {
    $$('mark.hl', el).forEach(function (m) {
      var p = m.parentNode; p.replaceChild(document.createTextNode(m.textContent), m); p.normalize();
    });
  }
  function highlight(el, ws) {
    clearMarks(el);
    if (!ws.length) return;
    var re = new RegExp('(' + ws.map(function (w) { return w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'); }).join('|') + ')', 'gi');
    var targets = $$('.entry-title, .entry-oneliner, .entry-detail p, .entry-detail li', el);
    targets.forEach(function (t) {
      var tw = document.createTreeWalker(t, NodeFilter.SHOW_TEXT, null), nodes = [], n;
      while ((n = tw.nextNode())) nodes.push(n);
      nodes.forEach(function (tn) {
        if (!re.test(tn.nodeValue)) return; re.lastIndex = 0;
        var frag = document.createDocumentFragment(), parts = tn.nodeValue.split(re);
        parts.forEach(function (p, i) {
          if (i % 2) { var m = document.createElement('mark'); m.className = 'hl'; m.textContent = p; frag.appendChild(m); }
          else if (p) frag.appendChild(document.createTextNode(p));
        });
        tn.parentNode.replaceChild(frag, tn);
      });
    });
    if ($('.entry-detail mark.hl', el) && !$('.entry-title mark.hl', el) && !el.classList.contains('open')) {
      setOpen(el, true, false);
    }
  }
  function syncURL() {
    var p = new URLSearchParams();
    ['q', 'topic', 'sec', 'dir', 'st', 'from', 'to', 'src'].forEach(function (k) { if (F[k]) p.set(k, F[k]); });
    if (F.sort !== 'new') p.set('sort', F.sort);
    var s = p.toString();
    try { history.replaceState(null, '', s ? '?' + s : location.pathname); } catch (e) {}
  }
  function readControls() {
    if (qEl) F.q = qEl.value;
    ['from', 'to', 'src'].forEach(function (k) { var e = $('#' + k); if (e) F[k] = e.value; });
    var so = $('#sort'); if (so) F.sort = so.value;
  }
  function writeControls() {
    if (qEl) qEl.value = F.q;
    ['from', 'to', 'src'].forEach(function (k) { var e = $('#' + k); if (e) e.value = F[k]; });
    var so = $('#sort'); if (so) so.value = F.sort;
    $$('#topicf .f').forEach(function (b) { b.classList.toggle('active', (b.dataset.topic || '') === F.topic); });
    $$('#statusf .f').forEach(function (b) { b.classList.toggle('active', (b.dataset.st || '') === F.st); });
    $$('#secf .f').forEach(function (b) { b.classList.toggle('active', (b.dataset.sec || '') === F.sec); });
    $$('#dirf .f').forEach(function (b) { b.classList.toggle('active', (b.dataset.dir || '') === F.dir); });
    var adv = $('.adv'); if (adv && (F.from || F.to || F.src || F.sort !== 'new')) adv.open = true;
  }
  var cmp = function (a, b) { return a.key < b.key ? -1 : a.key > b.key ? 1 : 0; };

  function initFilters() {
    var p = new URLSearchParams(location.search);
    ['q', 'topic', 'sec', 'dir', 'st', 'from', 'to', 'src'].forEach(function (k) { if (p.get(k)) F[k] = p.get(k); });
    if (p.get('sort') === 'old') F.sort = 'old';
    writeControls();
    function bind(sel, attr, key) {
      $$(sel).forEach(function (b) {
        b.addEventListener('click', function () { F[key] = b.dataset[attr] || ''; writeControls(); run(); });
      });
    }
    bind('#topicf .f', 'topic', 'topic');
    bind('#statusf .f', 'st', 'st');
    bind('#secf .f', 'sec', 'sec');
    bind('#dirf .f', 'dir', 'dir');
    var tm;
    if (qEl) qEl.addEventListener('input', function () { clearTimeout(tm); tm = setTimeout(function () { readControls(); run(); }, 120); });
    ['from', 'to', 'src', 'sort'].forEach(function (k) {
      var e = $('#' + k); if (e) e.addEventListener('change', function () { readControls(); run(); if (e.tagName === 'SELECT') e.blur(); });
    });
    var rs = $('#resetf');
    if (rs) rs.addEventListener('click', function () {
      F = { q: '', topic: '', sec: '', dir: '', st: '', from: '', to: '', sort: 'new', src: '' };
      writeControls(); run();
    });
    var ma = $('#markall'); if (ma) ma.addEventListener('click', function () { markAll(lastMatched); });
  }

  // —— 静态列表页 (issues/index.html, picks/index.html, feeds/index.html)
  function initStaticList() {
    items = $$('#list .item.entry').map(fromCard);
    var listEl = $('#list'), sections = $$('section.digest-section', listEl), empty = $('#empty'), status = $('#status');
    var order = 'new';
    run = function (keep) {
      if (!keep) readControls();
      var ws = words();
      if (F.sort !== order) {
        order = F.sort;
        var secs = sections.slice().sort(function (a, b) { return a.dataset.date < b.dataset.date ? -1 : 1; });
        if (order === 'new') secs.reverse();
        secs.forEach(function (s) {
          listEl.appendChild(s);
          var grp = $('.entry-group', s) || s;
          var its = $$('.item.entry', grp).sort(function (a, b) { return cmp({ key: a.dataset.key }, { key: b.dataset.key }); });
          if (order === 'new') its.reverse();
          its.forEach(function (e) { grp.appendChild(e); });
        });
      }
      var n = 0; lastMatched = [];
      items.forEach(function (it) {
        var ok = match(it, ws); it.el.hidden = !ok;
        if (ok) { n++; lastMatched.push(it); }
        highlight(it.el, ok ? ws : []);
      });
      sections.forEach(function (s) { s.hidden = !$('.item.entry:not([hidden])', s); });
      if (empty) empty.hidden = n > 0;
      var active = F.q || F.topic || F.dir || F.st || F.from || F.to || F.src;
      if (status) status.textContent = active ? '匹配 ' + n + ' 条（共 ' + items.length + ' 条）' : '';
      if (cur && cur.hidden) select(null);
      syncURL(); updateCounters();
    };
    initFilters();
    $$('.item.entry').forEach(applyCard);
    run(true);
  }

  // —— 全站搜索页 (从 search-index.json 动态渲染同款 L1/L2 条目)
  var SECS = { ue: 'UE 日报', picks: '每日精选', feeds: '订阅源' };
  function primaryTagForData(d) {
    if ((d.topics || []).indexOf('HLOD') >= 0) return { label: 'HLOD', cls: 't-hlod' };
    if (detectWebGame(d)) return { label: 'Web 游戏', cls: 't-web' };
    if ((d.topics || []).indexOf('移动端') >= 0) return { label: '移动端', cls: 't-mob' };
    if (d.sec === 'ue') return { label: 'UE 渲染', cls: 't-ue' };
    if (d.dir === '图形渲染') return { label: '图形渲染', cls: 't-render' };
    if (d.dir === 'AI 工具') return { label: 'AI 工具', cls: 't-ai' };
    return { label: d.dir || '游戏开发', cls: 't-game' };
  }
  function renderCard(it) {
    var d = it.data;
    var el = document.createElement('article');
    var _ps = parseStructured(d.summary); el.className = (!d.why && _ps.structured) ? 'item entry dup-lead' : 'item entry';
    el.id = 'a-' + it.id;
    el.dataset.id = it.id;
    el.dataset.sec = it.sec;
    el.dataset.dir = it.dir || '';
    el.dataset.topics = it.topics.join('|');
    el.dataset.tags = it.tags.join('|');
    el.dataset.date = it.date;
    el.dataset.key = it.key;
    el.dataset.source = it.source;

    var ptag = primaryTagForData(d);
    var secLabel = SECS[d.sec] || d.sec;
    var pubShort = (d.pub || d.date || '').slice(5, 10) || (d.date || '').slice(5, 10);
    var oneliner = extractOneliner(d.summary, d.why);
    var comBtn = d.comments ? '<a class="btn sm orig" href="' + escHtml(d.comments) + '" target="_blank" rel="noopener noreferrer">评论 ↗</a>' : '';
    var pageBtn = d.page ? '<a class="btn sm permalink" href="' + escHtml(ROOT + d.page) + '#a-' + it.id + '">所在期页</a>' : '';

    el.innerHTML =
      '<div class="entry-row">' +
        '<div class="entry-main">' +
          '<div class="entry-meta">' +
            '<span class="unread-dot" aria-hidden="true"></span>' +
            '<span class="tag ' + ptag.cls + '">' + escHtml(ptag.label) + '</span>' +
            '<span class="tag t-sec">' + escHtml(secLabel) + '</span>' +
            '<span class="meta-sep">·</span>' +
            '<span class="meta-src" title="' + escHtml(d.source) + '">' + escHtml(shortSource(d.source)) + '</span>' +
            '<span class="meta-sep">·</span>' +
            '<span class="meta-date">' + escHtml(pubShort) + '</span>' +
          '</div>' +
          '<h3 class="entry-title">' + escHtml(d.title) + '</h3>' +
          '<p class="entry-oneliner">' + escHtml(oneliner) + '</p>' +
        '</div>' +
        '<div class="entry-actions">' +
          '<button type="button" class="act-tog" aria-expanded="false"><span class="tog-lbl">展开详情</span>' + CHEV_SVG + '</button>' +
          '<a class="act-ext orig" href="' + escHtml(d.url) + '" target="_blank" rel="noopener noreferrer">原文 ↗</a>' +
          '<button type="button" class="star" aria-pressed="false" aria-label="收藏" title="收藏 (s)">☆</button>' +
        '</div>' +
      '</div>' +
      '<div class="entry-detail-wrap"><div class="entry-detail-clip"><div class="entry-detail">' +
        buildDetailInnerHtml(d) +
        '<div class="detail-foot">' +
          '<a class="btn primary sm orig" href="' + escHtml(d.url) + '" target="_blank" rel="noopener noreferrer">阅读原文 ↗</a>' +
          comBtn + pageBtn +
          '<button type="button" class="btn sm rd" aria-pressed="false">标记已读</button>' +
          '<span class="sp"></span>' +
          '<button type="button" class="btn ghost sm act-close" aria-expanded="true">收起详情 ⌃</button>' +
        '</div>' +
      '</div></div></div>';
    return el;
  }

  function initSearch() {
    var listEl = $('#list'), empty = $('#empty'), status = $('#status'), moreBtn = $('#more'), PAGE = 30, shown = PAGE;
    fetch(ROOT + 'search-index.json').then(function (r) { return r.json(); }).then(function (idx) {
      items = idx.items.map(fromData);
      var have = {}; items.forEach(function (i) { have[i.id] = 1; });
      Object.keys(state.star).forEach(function (id) {
        var s = state.snap[id]; if (have[id] || !s) return;
        items.push(fromData({
          id: id, sec: s.sec || 'feeds', title: s.title, url: s.url, source: s.source,
          pub: s.pub || s.date, date: s.date || '', key: (s.date || '') + '|00',
          topics: s.topics || [], dir: s.dir || '', tc: s.tc || [], summary: s.summary || ''
        }));
      });
      var lastKey = '';
      run = function (keep) {
        if (!keep) readControls();
        var ws = words(), res = items.filter(function (it) { return match(it, ws); });
        res.sort(function (a, b) { return cmp(a, b); });
        if (F.sort === 'new') res.reverse();
        lastMatched = res;
        var sig = JSON.stringify([F, ws]);
        if (sig !== lastKey) { shown = PAGE; lastKey = sig; }
        listEl.innerHTML = ''; cur = null;
        var sec = null, grp = null, secDate = '';
        res.slice(0, shown).forEach(function (it) {
          if (it.date !== secDate || !sec) {
            secDate = it.date;
            sec = document.createElement('section'); sec.className = 'digest-section'; sec.dataset.date = it.date;
            sec.innerHTML = '<div class="sec-head"><div class="sec-title-wrap"><h2 class="sec-title">' + escHtml(it.date || '未标日期') + '</h2></div></div>';
            grp = document.createElement('div'); grp.className = 'entry-group';
            sec.appendChild(grp);
            listEl.appendChild(sec);
          }
          if (!it.el) it.el = renderCard(it);
          grp.appendChild(it.el);
          applyCard(it.el);
          highlight(it.el, ws);
        });
        empty.hidden = res.length > 0;
        moreBtn.hidden = res.length <= shown;
        var unread = res.filter(function (i) { return !isRead(i.id); }).length;
        status.textContent = '匹配 ' + res.length + ' 条（未读 ' + unread + ' · 全站共 ' + items.length + ' 条）' + (res.length > shown ? '，当前显示前 ' + shown + ' 条' : '');
        syncURL(); updateCounters();
      };
      moreBtn.addEventListener('click', function () { shown += PAGE; run(true); });
      initFilters();
      run(true);
    }).catch(function () {
      if (status) status.textContent = '搜索索引加载失败（请通过 HTTP 地址访问）。';
    });
  }

  // ───────── 启动 ─────────
  if (KIND === 'search') initSearch();
  else if (KIND === 'overview' || KIND === 'mag') initOverview();
  else if (KIND === 'day') initDay();
  else if ($('#list')) initStaticList();
  $$('.item.entry').forEach(applyCard);

  try {
    fetch(ROOT + 'ids.json').then(function (r) { return r.json(); }).then(function (j) { ids = j; updateCounters(); }).catch(function () { updateCounters(); });
  } catch (e) {}
  updateCounters();

  // 深链 #a-<id>：定位并展开
  if (/^#a-/.test(location.hash)) {
    var target = document.getElementById(location.hash.slice(1));
    if (target && target.classList.contains('entry')) {
      setOpen(target, true, false);
      select(target, true);
    }
  }
})();
