/* 游民岗 · 前端逻辑（纯原生 JS，无外部依赖） */
(() => {
  'use strict';

  const PAGE_SIZE = 20;
  const TIME_LABELS = { all: '全部时间', day: '24 小时内', week: '7 天内', month: '30 天内' };
  const SORTS = ['new', 'old', 'salary'];

  const state = {
    q: '', category: '', region: '', source: '', time: 'all',
    salaryOnly: false, sort: 'new', page: 1,
  };

  let DATA = null;
  let sourceById = {};
  let filtered = [];
  let renderedCount = 0;

  const $ = (id) => document.getElementById(id);

  const SVG = {
    pin: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 21s7-5.6 7-11a7 7 0 1 0-14 0c0 5.4 7 11 7 11Z"/><circle cx="12" cy="10" r="2.5"/></svg>',
    coin: '<svg viewBox="0 0 24 24" width="13" height="13" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M15 9.2c-.6-1-1.7-1.5-3-1.5-1.6 0-2.8.8-2.8 2 0 2.8 5.8 1.3 5.8 4.1 0 1.3-1.2 2.1-3 2.1-1.4 0-2.6-.6-3.2-1.6M12 6v1.7M12 16.2V18"/></svg>',
    tag: '<svg viewBox="0 0 24 24" width="12" height="12" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20.6 13.4 11 3.8H4v7l9.6 9.6a1.5 1.5 0 0 0 2.1 0l4.9-4.9a1.5 1.5 0 0 0 0-2.1Z"/><circle cx="7.6" cy="7.6" r="1.2" fill="currentColor" stroke="none"/></svg>',
    arrow: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M7 17 17 7M9 7h8v8"/></svg>',
  };

  // ---------- 小工具 ----------
  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = text;
    return node;
  }

  function safeUrl(url) {
    return typeof url === 'string' && /^https?:\/\//i.test(url) ? url : '#';
  }

  function hashHue(str) {
    let h = 0;
    for (let i = 0; i < str.length; i++) h = (h * 31 + str.charCodeAt(i)) >>> 0;
    return h % 360;
  }

  function initialOf(name) {
    const s = (name || '').trim();
    return s ? Array.from(s)[0].toUpperCase() : '?';
  }

  function pad(n) { return String(n).padStart(2, '0'); }

  function fmtFull(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return '';
    return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  function fmtDateTime(iso) {
    const d = new Date(iso);
    if (isNaN(d)) return '—';
    const now = new Date();
    const y = d.getFullYear() === now.getFullYear() ? '' : `${d.getFullYear()}年`;
    return `${y}${d.getMonth() + 1}月${d.getDate()}日 ${pad(d.getHours())}:${pad(d.getMinutes())}`;
  }

  function relTime(iso, nowMs) {
    const t = Date.parse(iso);
    if (isNaN(t)) return '';
    const diff = nowMs - t;
    if (diff < 60000) return '刚刚';
    const mins = Math.floor(diff / 60000);
    if (mins < 60) return `${mins} 分钟前`;
    const hours = Math.floor(mins / 60);
    if (hours < 24) return `${hours} 小时前`;
    const days = Math.floor(hours / 24);
    if (days < 30) return `${days} 天前`;
    const d = new Date(t);
    const now = new Date(nowMs);
    const y = d.getFullYear() === now.getFullYear() ? '' : `${d.getFullYear()}年`;
    return `${y}${d.getMonth() + 1}月${d.getDate()}日`;
  }

  // ---------- URL 状态 ----------
  function readUrl() {
    const p = new URLSearchParams(location.search);
    state.q = p.get('q') || '';
    state.category = p.get('cat') || '';
    state.region = p.get('region') || '';
    state.source = p.get('source') || '';
    state.time = TIME_LABELS[p.get('time')] ? p.get('time') : 'all';
    state.salaryOnly = p.get('salary') === '1';
    const sort = p.get('sort');
    state.sort = SORTS.includes(sort) ? sort : 'new';
  }

  function writeUrl() {
    try {
      const p = new URLSearchParams();
      if (state.q.trim()) p.set('q', state.q.trim());
      if (state.category) p.set('cat', state.category);
      if (state.region) p.set('region', state.region);
      if (state.source) p.set('source', state.source);
      if (state.time !== 'all') p.set('time', state.time);
      if (state.salaryOnly) p.set('salary', '1');
      if (state.sort !== 'new') p.set('sort', state.sort);
      const qs = p.toString();
      history.replaceState(null, '', qs ? `?${qs}` : location.pathname);
    } catch (err) { /* 忽略 file:// 等环境下的限制 */ }
  }

  // ---------- 芯片筛选 ----------
  function buildChips(container, items, current, onSelect, accent) {
    container.textContent = '';
    items.forEach((it) => {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'chip' + (accent ? ' chip-accent' : '');
      btn.setAttribute('aria-pressed', String(it.value === current));
      btn.appendChild(el('span', '', it.label));
      if (it.count !== undefined && it.count !== null) {
        btn.appendChild(el('span', 'chip-count', String(it.count)));
      }
      btn.addEventListener('click', () => onSelect(it.value));
      container.appendChild(btn);
    });
  }

  function renderChips() {
    const total = DATA.stats.total;
    buildChips($('catChips'), [{ label: '全部', value: '', count: total }].concat(
      DATA.categories.map((c) => ({ label: c.name, value: c.name, count: c.count }))
    ), state.category, (v) => { state.category = v; applyFilters(); }, true);

    buildChips($('regionChips'), [{ label: '全部', value: '', count: total }].concat(
      DATA.regions.map((r) => ({ label: r.name, value: r.name, count: r.count }))
    ), state.region, (v) => { state.region = v; applyFilters(); });

    const srcItems = [{ label: '全部', value: '', count: total }].concat(
      DATA.sources.filter((s) => s.available && s.count > 0)
        .map((s) => ({ label: s.name, value: s.id, count: s.count }))
    );
    buildChips($('sourceChips'), srcItems, state.source, (v) => { state.source = v; applyFilters(); });

    buildChips($('timeChips'), [
      { label: '全部时间', value: 'all' },
      { label: '24 小时内', value: 'day' },
      { label: '7 天内', value: 'week' },
      { label: '30 天内', value: 'month' },
    ], state.time, (v) => { state.time = v; applyFilters(); });
  }

  // ---------- 筛选 + 排序 ----------
  function applyFilters(resetPage = true) {
    const nowMs = Date.now();
    const terms = state.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const timeMs = { day: 86400000, week: 7 * 86400000, month: 30 * 86400000 }[state.time] || 0;

    filtered = DATA.jobs.filter((j) => {
      if (state.category && j.category !== state.category) return false;
      if (state.region && !(j.regions || []).includes(state.region)) return false;
      if (state.source && j.source !== state.source) return false;
      if (state.salaryOnly && !j.has_salary) return false;
      if (timeMs) {
        const t = Date.parse(j.published_at);
        if (isNaN(t) || nowMs - t > timeMs) return false;
      }
      if (terms.length) {
        const hay = `${j.title} ${j.company} ${j.location} ${j.category} ${(j.tags || []).join(' ')} ${j.snippet}`.toLowerCase();
        if (!terms.every((t) => hay.includes(t))) return false;
      }
      return true;
    });

    if (state.sort === 'new') {
      filtered.sort((a, b) => b.published_at.localeCompare(a.published_at));
    } else if (state.sort === 'old') {
      filtered.sort((a, b) => a.published_at.localeCompare(b.published_at));
    } else {
      filtered.sort((a, b) => (b.salary_rank - a.salary_rank) || b.published_at.localeCompare(a.published_at));
    }

    if (resetPage) state.page = 1;
    renderList(true);
    renderResultInfo();
    renderChips();
    syncControls();
    writeUrl();
  }

  function renderResultInfo() {
    const countEl = $('resultCount');
    if (!filtered.length) {
      countEl.textContent = '共 0 个岗位';
    } else {
      const start = 1;
      const end = Math.min(filtered.length, state.page * PAGE_SIZE);
      countEl.textContent = `共 ${filtered.length} 个岗位 · 已显示 ${start}–${end}`;
    }
    const parts = [];
    if (state.q.trim()) parts.push(`关键词「${state.q.trim()}」`);
    if (state.category) parts.push(state.category);
    if (state.region) parts.push(state.region);
    if (state.source && sourceById[state.source]) parts.push(sourceById[state.source].name);
    if (state.time !== 'all') parts.push(TIME_LABELS[state.time]);
    if (state.salaryOnly) parts.push('有薪资');
    $('filterSummary').textContent = parts.length ? `当前筛选：${parts.join(' · ')}` : '';
  }

  function syncControls() {
    const qInput = $('q');
    if (qInput.value !== state.q) qInput.value = state.q;
    $('clearQ').hidden = !state.q;
    $('salaryOnly').checked = state.salaryOnly;
    $('sort').value = state.sort;
  }

  // ---------- 卡片渲染 ----------
  function makePill(className, iconSvg, text, title) {
    const pill = el('span', 'meta-pill ' + className);
    pill.insertAdjacentHTML('beforeend', iconSvg);
    const t = el('span', 'pill-text', text);
    pill.appendChild(t);
    if (title) pill.title = title;
    return pill;
  }

  function buildCard(j, nowMs) {
    const card = el('article', 'job-card' + (j.origin === 'community' ? ' is-community' : ''));

    const top = el('div', 'job-top');
    const avatar = el('div', 'company-avatar', initialOf(j.company));
    avatar.style.setProperty('--h', String(hashHue(j.company || '?')));
    avatar.setAttribute('aria-hidden', 'true');
    top.appendChild(avatar);

    const heading = el('div', 'job-heading');
    const cline = el('div', 'company-line');
    const cname = el('span', 'company-name', j.company);
    cname.title = j.company;
    cline.appendChild(cname);
    // 社区帖的公司名本身就是「电鸭社区」，不再重复显示来源徽章
    if (!(j.origin === 'community' && j.company === j.source_name)) {
      cline.appendChild(el('span', 'badge src-' + j.source, j.source_name));
    }
    if (j.origin === 'community') cline.appendChild(el('span', 'badge badge-community', '社区帖'));
    heading.appendChild(cline);

    const h3 = el('h3', 'job-title');
    const link = el('a', '', j.title);
    link.href = safeUrl(j.url);
    link.target = '_blank';
    link.rel = 'noopener'; // 保持可跟随链接，满足来源站回链条款
    h3.appendChild(link);
    heading.appendChild(h3);
    top.appendChild(heading);

    const time = el('time', 'job-time', relTime(j.published_at, nowMs));
    time.dateTime = j.published_at;
    time.title = fmtFull(j.published_at);
    top.appendChild(time);
    card.appendChild(top);

    const meta = el('div', 'job-meta');
    meta.appendChild(makePill('', SVG.pin, j.location || '未注明', '工作地点 / 地区限制'));
    if (j.salary) meta.appendChild(makePill('meta-salary', SVG.coin, j.salary, '来源标注的薪资'));
    meta.appendChild(makePill('meta-cat', SVG.tag, j.category, '岗位类别'));
    if (j.origin === 'community') meta.appendChild(makePill('meta-community', '', '社区帖子 · 请自行甄别'));
    card.appendChild(meta);

    if (j.snippet) {
      card.appendChild(el('p', 'job-snippet', j.snippet));
    }

    const foot = el('div', 'job-foot');
    const tags = el('div', 'job-tags');
    (j.tags || []).slice(0, 5).forEach((t) => {
      const tg = el('span', 'tag', '#' + t);
      tg.title = t;
      tags.appendChild(tg);
    });
    foot.appendChild(tags);

    const actions = el('div', 'job-actions');
    (j.also_on || []).forEach((al) => {
      const a = el('a', 'also-link', `同岗另见 ${al.source_name} ↗`);
      a.href = safeUrl(al.url);
      a.target = '_blank';
      a.rel = 'noopener';
      a.title = `同一岗位在 ${al.source_name} 也有发布`;
      actions.appendChild(a);
    });
    const apply = el('a', 'apply-link', j.origin === 'community' ? '查看原帖' : '查看详情 · 去原站申请');
    apply.href = safeUrl(j.url);
    apply.target = '_blank';
    apply.rel = 'noopener';
    apply.insertAdjacentHTML('beforeend', SVG.arrow);
    actions.appendChild(apply);

    foot.appendChild(actions);
    card.appendChild(foot);
    return card;
  }

  function renderList(reset) {
    const list = $('jobList');
    const nowMs = Date.now();
    if (reset) {
      list.textContent = '';
      renderedCount = 0;
    }
    const target = Math.min(filtered.length, state.page * PAGE_SIZE);
    const frag = document.createDocumentFragment();
    for (let i = renderedCount; i < target; i++) {
      frag.appendChild(buildCard(filtered[i], nowMs));
    }
    list.appendChild(frag);
    renderedCount = target;

    const empty = $('empty');
    const loadMore = $('loadMore');
    const listEnd = $('listEnd');
    const remaining = filtered.length - target;
    empty.hidden = filtered.length !== 0;
    loadMore.hidden = remaining <= 0;
    if (remaining > 0) loadMore.textContent = `加载更多岗位（还有 ${remaining} 个）`;
    listEnd.hidden = !(filtered.length > 0 && remaining <= 0);
    list.setAttribute('aria-busy', 'false');
    renderResultInfo();
  }

  // ---------- 页头 / 页脚 ----------
  function renderHeader() {
    const box = $('headerStats');
    box.textContent = '';
    const avail = DATA.sources.filter((s) => s.available && s.count > 0).length;
    const append = (text, strong) => {
      if (strong) box.appendChild(el('strong', '', text));
      else box.appendChild(document.createTextNode(text));
    };
    append(String(DATA.stats.total), true);
    append(' 个岗位');
    const sep = el('span', 'dot-sep', '·');
    box.appendChild(sep);
    append(String(avail), true);
    append(' 个来源');
    if (DATA.updated_at) {
      box.appendChild(el('span', 'dot-sep', '·'));
      append('更新于 ' + fmtDateTime(DATA.updated_at));
    }
  }

  function renderFooter() {
    const avail = DATA.sources.filter((s) => s.available && s.count > 0).length;
    $('updatedAt').textContent = fmtDateTime(DATA.updated_at);
    $('updatedNote').textContent = `（${avail} 个公开来源 · 去重后 ${DATA.stats.total} 个岗位 · 已合并 ${DATA.stats.duplicates_merged} 条重复）`;

    const ul = $('sourceList');
    ul.textContent = '';

    const addItem = (name, homepage, { ok, count, alsoCount, note, runText, excluded }) => {
      const li = el('li', 'source-item' + (excluded ? ' is-excluded' : ''));
      const dot = el('span', 'status-dot' + (ok === true ? ' ok' : ok === false ? ' fail' : ''));
      dot.setAttribute('aria-hidden', 'true');
      li.appendChild(dot);

      const main = el('div', 'source-main');
      const head = el('div', 'source-head');
      const a = el('a', '', name);
      a.href = safeUrl(homepage);
      a.target = '_blank';
      a.rel = 'noopener';
      head.appendChild(a);
      if (excluded) {
        head.appendChild(el('span', 'source-badge-excluded', '暂未收录'));
      } else {
        head.appendChild(el('span', 'source-count', count > 0 ? `${count} 个岗位` : '本次未收录到岗位'));
        if (alsoCount > 0) head.appendChild(el('span', 'source-extra', `另有 ${alsoCount} 条作为同岗来源`));
      }
      main.appendChild(head);
      if (note) main.appendChild(el('div', 'source-note', note));
      if (runText) main.appendChild(el('div', 'source-run', runText));
      li.appendChild(main);
      ul.appendChild(li);
    };

    DATA.sources.forEach((s) => {
      const run = s.last_run;
      let ok = null;
      let runText = '尚未抓取';
      if (run) {
        ok = run.ok;
        runText = `最近抓取：${fmtDateTime(run.finished_at)} · ${run.ok ? '成功' : '失败'}`;
        if (run.note) runText += ` · ${run.note}`;
      }
      addItem(s.name, s.homepage, {
        ok, count: s.count, alsoCount: s.also_count, note: s.note, runText, excluded: false,
      });
    });

    (DATA.excluded_sources || []).forEach((e) => {
      addItem(e.name, e.homepage, { ok: null, note: e.reason, runText: '未绕过人机验证，未抓取', excluded: true });
    });
  }

  function renderQuickTags() {
    const box = $('quickTags');
    box.textContent = '';
    if (!DATA.top_tags || !DATA.top_tags.length) return;
    box.appendChild(el('span', 'quick-tags-label', '热门搜索：'));
    DATA.top_tags.slice(0, 10).forEach((t) => {
      const b = el('button', 'quick-tag', t.name);
      b.type = 'button';
      b.title = `${t.count} 个岗位提到 ${t.name}`;
      b.addEventListener('click', () => {
        state.q = t.name;
        applyFilters();
        window.scrollTo({ top: 0, behavior: 'smooth' });
        $('q').focus({ preventScroll: true });
      });
      box.appendChild(b);
    });
  }

  // ---------- 事件绑定 ----------
  function bindEvents() {
    let timer = null;
    $('q').addEventListener('input', (e) => {
      state.q = e.target.value;
      $('clearQ').hidden = !state.q;
      clearTimeout(timer);
      timer = setTimeout(() => applyFilters(), 140);
    });

    $('searchForm').addEventListener('submit', (e) => {
      e.preventDefault();
      clearTimeout(timer);
      state.q = $('q').value;
      applyFilters();
    });

    $('clearQ').addEventListener('click', () => {
      state.q = '';
      $('q').value = '';
      $('clearQ').hidden = true;
      clearTimeout(timer);
      applyFilters();
      $('q').focus();
    });

    $('salaryOnly').addEventListener('change', (e) => {
      state.salaryOnly = e.target.checked;
      applyFilters();
    });

    $('sort').addEventListener('change', (e) => {
      state.sort = SORTS.includes(e.target.value) ? e.target.value : 'new';
      applyFilters();
    });

    $('loadMore').addEventListener('click', () => {
      state.page += 1;
      renderList(false);
    });

    $('resetFilters').addEventListener('click', () => {
      state.q = ''; state.category = ''; state.region = ''; state.source = '';
      state.time = 'all'; state.salaryOnly = false; state.sort = 'new';
      applyFilters();
    });

    document.addEventListener('keydown', (e) => {
      const tag = (e.target && e.target.tagName || '').toLowerCase();
      const typing = tag === 'input' || tag === 'textarea' || tag === 'select' || (e.target && e.target.isContentEditable);
      if (e.key === '/' && !typing) {
        e.preventDefault();
        $('q').focus();
      } else if (e.key === 'Escape' && e.target === $('q') && state.q) {
        state.q = '';
        $('q').value = '';
        $('clearQ').hidden = true;
        applyFilters();
      }
    });

    window.addEventListener('popstate', () => {
      readUrl();
      if (!validateState()) return;
      applyFilters();
    });
  }

  // 把 URL 中不存在的筛选值修正为默认
  function validateState() {
    const cats = new Set(DATA.categories.map((c) => c.name));
    const regs = new Set(DATA.regions.map((r) => r.name));
    const srcs = new Set(DATA.sources.map((s) => s.id));
    if (state.category && !cats.has(state.category)) state.category = '';
    if (state.region && !regs.has(state.region)) state.region = '';
    if (state.source && !srcs.has(state.source)) state.source = '';
    return true;
  }

  // ---------- 启动 ----------
  async function init() {
    readUrl();
    try {
      const resp = await fetch('data/jobs.json', { cache: 'no-store' });
      if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
      DATA = await resp.json();
    } catch (err) {
      $('resultCount').textContent = '数据加载失败';
      $('jobList').setAttribute('aria-busy', 'false');
      const empty = $('empty');
      empty.hidden = false;
      empty.querySelector('h3').textContent = '岗位数据加载失败';
      empty.querySelector('p').textContent = '请确认已运行抓取脚本生成 data/jobs.json，并通过本地服务器访问本页面。';
      return;
    }

    DATA.sources = DATA.sources || [];
    DATA.excluded_sources = DATA.excluded_sources || [];
    DATA.categories = DATA.categories || [];
    DATA.regions = DATA.regions || [];
    DATA.top_tags = DATA.top_tags || [];
    DATA.jobs = DATA.jobs || [];
    sourceById = {};
    DATA.sources.forEach((s) => { sourceById[s.id] = s; });

    validateState();
    renderHeader();
    renderQuickTags();
    renderFooter();
    bindEvents();
    applyFilters();
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', init);
  } else {
    init();
  }
})();
