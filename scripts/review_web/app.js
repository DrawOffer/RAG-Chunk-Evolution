/* Local source review. Never create a judgement without explicit reviewer input. */
'use strict';
const $ = id => document.getElementById(id);
const state = {packet: null, session: null, reviewer: '', reviews: {}, index: 0, page: 1,
  segment: '', seenPages: new Set(), seenSections: new Set(), loading: true, saving: false};
const fields = {
  source: [['version_match', '摘要和正文是否对应这一版论文？'],
    ['body_scope', '抽查开头、中部、末尾后，是否未发现整段或整节缺失？'],
    ['extraction_quality', '在已检查的范围内，是否未发现影响理解的抽取错误？']],
  evidence: [['source_match', '高亮证据是否能在这一版 PDF 中找到？'],
    ['sufficiency', '这段证据是否足以回答上面的问题？'],
    ['answer_accuracy', '答案草稿是否与证据一致，没有多说或说错？']]
};
const choices = [['yes', '是'], ['issue', '有问题'], ['unsure', '不确定']];
function notice(message = '', error = false) { $('notice').textContent = message; $('notice').classList.toggle('error', error); }
function element(tag, text, cls) { const e = document.createElement(tag); if (text !== undefined) e.textContent = text; if (cls) e.className = cls; return e; }
function task() { return state.packet.tasks[state.index]; }
function record() { return state.packet.records.find(r => r.id === task().record_id); }
function key(part, reviewer = state.reviewer) { return ['review-v1', state.session.mode, state.packet.packet_id, reviewer || 'anonymous', part].join(':'); }
function localGet(k) { try { return JSON.parse(localStorage.getItem(k)); } catch { return null; } }
function localSet(k, value) { try { localStorage.setItem(k, JSON.stringify(value)); } catch { notice('浏览器无法保留草稿，请及时点“保存本项”。', true); } }
async function api(path, body) {
  const options = body === undefined ? {} : {method: 'POST', headers: {'Content-Type': 'application/json', 'X-Review-Token': state.session.token}, body: JSON.stringify(body)};
  const response = await fetch(path, {...options, cache: 'no-store'});
  let data; try { data = await response.json(); } catch { throw new Error('本地服务返回异常，请保留页面并检查服务是否仍在运行。'); }
  if (!response.ok) throw new Error(data.error || '读取或保存失败');
  return data;
}
function values() {
  const decisions = {};
  for (const [id] of fields[task().kind]) { const checked = document.querySelector(`input[name="${id}"]:checked`); if (checked) decisions[id] = checked.value; }
  return {decisions, note: $('note').value, confirmed: $('confirmed').checked,
    inspected_pages: [...state.seenPages], inspected_text_sections: [...state.seenSections]};
}
function draft() {
  if (state.loading || !state.packet) return;
  localSet(key(task().id), {...values(), dirty: true});
  $('saveState').textContent = '草稿已暂存 · 还需点保存';
}
function updateNav() {
  const nav = $('documentNav'); nav.replaceChildren();
  for (const did of state.packet.document_order) {
    const r = state.packet.records.find(r => r.document_id === did);
    const group = element('div', undefined, 'doc-group');
    const heading = element('div', r.topic, 'doc-heading');
    const tasks = state.packet.tasks.filter(t => t.record_id.startsWith(did + ':'));
    heading.append(element('small', `${tasks.filter(t => state.reviews[t.id]).length}/4`)); group.append(heading);
    const buttons = element('div', undefined, 'doc-tasks');
    for (const t of tasks) {
      const label = (t.record_id.endsWith('v1') ? '旧版' : '新版') + (t.kind === 'evidence' ? '证据' : '正文');
      const button = element('button', label); button.type = 'button';
      if (t.id === task().id) { button.classList.add('active'); button.setAttribute('aria-current', 'step'); }
      const review = state.reviews[t.id];
      if (review) { button.classList.add(review.status === 'checked' ? 'done' : 'flag'); button.title = review.status === 'checked' ? '已保存：已查范围未发现问题' : '已保存：有问题或不确定'; }
      button.addEventListener('click', () => navigate(state.packet.tasks.indexOf(t))); buttons.append(button);
    }
    group.append(buttons); nav.append(group);
  }
  const done = Object.keys(state.reviews).length, total = state.packet.tasks.length;
  const flags = Object.values(state.reviews).filter(r => r.status !== 'checked').length;
  $('progressBar').style.width = `${done / total * 100}%`;
  $('progressText').textContent = `已记录 ${done} / ${total}${flags ? ` · ${flags} 项待核实` : ''}`;
}
function displayPage(page) {
  const r = record(); state.page = Math.max(1, Math.min(r.page_images.length, Number(page) || 1));
  $('pdfPage').value = String(state.page);
  $('pdfImage').src = r.page_images[state.page - 1];
  $('pdfImage').alt = `${r.document_id} v${r.version_id} 第 ${state.page} 页`;
  const pageHint = task().kind === 'evidence' && !r.evidence_pages.length
    ? '证据自动定位未命中，请在原论文中查找'
    : '页码定位由程序辅助，请以原论文为准';
  $('pdfLocation').textContent = `第 ${state.page} / ${r.page_images.length} 页 · ${pageHint}`;
  $('prevPage').disabled = state.page === 1; $('nextPage').disabled = state.page === r.page_images.length;
  $('pdfCanvas').scrollTop = 0; $('pdfCanvas').scrollLeft = 0;
}
function textView(segment, search = '') {
  const r = record(), chars = Array.from(r.text), evidence = r.evidence;
  state.segment = segment; state.seenSections.add(segment);
  let start = 0, end = chars.length;
  if (segment === 'evidence') { start = Math.max(0, evidence.start - 450); end = Math.min(chars.length, evidence.end + 1000); }
  else { const s = r.segments.find(s => s.id === segment); if (s) { start = s.start; end = s.end; } }
  const marks = [];
  if (evidence.start < end && evidence.end > start) marks.push({start: Math.max(start, evidence.start), end: Math.min(end, evidence.end), cls: ''});
  if (search) {
    // Search UTF-16 text, then explicitly convert indices to source code-point coordinates.
    let at = 0, count = 0;
    while ((at = r.text.indexOf(search, at)) !== -1) {
      const a = Array.from(r.text.slice(0, at)).length, b = a + Array.from(search).length;
      marks.push({start: a, end: b, cls: 'search-match'}); at += search.length; count++;
    }
    $('searchStatus').textContent = count ? `${count} 处（区分大小写）` : '没有找到';
  } else $('searchStatus').textContent = '';
  const cuts = new Set([start, end]);
  for (const m of marks) { if (m.start >= start && m.end <= end) { cuts.add(m.start); cuts.add(m.end); } }
  const points = [...cuts].sort((a, b) => a - b), container = $('sourceText'); container.replaceChildren();
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i], b = points[i + 1], matched = marks.filter(m => a >= m.start && b <= m.end);
    const text = chars.slice(a, b).join('');
    container.append(matched.length ? element('mark', text, matched.at(-1).cls) : document.createTextNode(text));
  }
  container.scrollTop = 0;
  const firstSearch = container.querySelector('.search-match');
  if (firstSearch) container.scrollTop = Math.max(0, firstSearch.offsetTop - container.offsetTop - 40);
  $('sourceLocation').textContent = `原文字符位置 ${start}–${end} / ${chars.length} · 黄色为待核验证据 · 坐标未改写`;
  for (const button of $('segmentNav').children) button.classList.toggle('active', button.dataset.segment === segment);
}
function showTask() {
  state.loading = true;
  const t = task(), r = record(), stored = localGet(key(t.id)), saved = state.reviews[t.id];
  const data = (stored?.dirty ? stored : saved || stored) || {decisions: {}, note: '', confirmed: false};
  state.seenPages = new Set(data.inspected_pages || []); state.seenSections = new Set(data.inspected_text_sections || []);
  $('taskType').textContent = t.kind === 'evidence' ? '核对答案依据' : '核对正文来源';
  $('taskTitle').textContent = `${r.topic} · ${r.version_id === '1' ? '旧版 v1' : '新版 v2'}`;
  $('taskInstruction').textContent = t.kind === 'evidence' ? '先读问题，再把黄色证据与原论文对照。看不准就如实记录。' : '分别抽查开头、中部和末尾；发现疑点时翻页或打开完整 PDF。';
  $('taskIndex').textContent = `${state.index + 1} / ${state.packet.tasks.length} 项`;
  const q = $('questionInfo'); q.replaceChildren();
  q.append(element('div', r.question_zh, 'question'), element('div', r.query_text, 'english'),
    element('div', `答案草稿：${r.answer_zh}`, 'answer'), element('div', r.answer_draft, 'english'),
    element('div', `${r.document_id} · 中文仅辅助阅读，问题和答案尚待人工确认。`, 'aid'));
  $('textTitle').textContent = t.kind === 'evidence' ? '证据及上下文' : '抽取的摘要与正文';
  $('segmentNav').replaceChildren();
  const sections = [['evidence', '证据'], ...r.segments.map(s => [s.id, s.label]), ['full', '全文']];
  for (const [id, label] of sections) {
    const button = element('button', label); button.type = 'button'; button.dataset.segment = id;
    button.addEventListener('click', () => { textView(id); const pages = id === 'evidence' ? r.evidence_pages : (r.segments.find(s => s.id === id)?.pages || []); if (pages.length) displayPage(pages[0]); });
    $('segmentNav').append(button);
  }
  $('textSearch').value = '';
  textView(t.kind === 'evidence' ? 'evidence' : 'head');
  $('pdfLink').href = r.pdf_file;
  $('pdfPage').replaceChildren(...r.page_images.map((_, i) => { const option = element('option', `${i + 1} / ${r.page_images.length}`); option.value = String(i + 1); return option; }));
  displayPage(t.kind === 'evidence' && r.evidence_pages.length ? r.evidence_pages[0] : 1);
  $('decisionFields').replaceChildren();
  for (const [id, label] of fields[t.kind]) {
    const row = element('div', undefined, 'decision-row');
    const fieldset = element('fieldset'); fieldset.append(element('legend', label));
    const options = element('div', undefined, 'choices');
    for (const [value, caption] of choices) {
      const choice = element('label'), input = element('input'); input.type = 'radio'; input.name = id; input.value = value;
      input.checked = data.decisions?.[id] === value; input.required = true;
      choice.append(input, document.createTextNode(caption)); options.append(choice);
    }
    fieldset.append(options); row.append(fieldset); $('decisionFields').append(row);
  }
  $('note').value = data.note || ''; $('confirmed').checked = data.confirmed === true;
  $('saveState').textContent = stored?.dirty ? '恢复了未保存草稿' : saved ? '已保存到本机' : '尚未填写 · 没有默认选项';
  $('previousTask').disabled = state.index === 0; $('nextTask').disabled = state.index === state.packet.tasks.length - 1;
  updateNav(); state.loading = false;
}
function navigate(index) {
  if (state.saving || index < 0 || index >= state.packet.tasks.length) return;
  state.index = index; localSet(key('last-task'), index); showTask();
}
async function loadReviewer(name, transferAnonymous = false) {
  const reviewer = name.trim();
  if (!reviewer) throw new Error('先在右上角填写你的称呼，再载入或保存进度。');
  const bundle = await api(`/api/reviews?reviewer=${encodeURIComponent(reviewer)}`);
  if (transferAnonymous && !state.reviewer) {
    for (const t of state.packet.tasks) {
      const anonymous = localGet(key(t.id, ''));
      if (anonymous && !localGet(key(t.id, reviewer)) && !bundle.reviews.some(r => r.task_id === t.id)) localSet(key(t.id, reviewer), anonymous);
    }
  }
  state.reviewer = reviewer; state.reviews = Object.fromEntries(bundle.reviews.map(r => [r.task_id, r]));
  $('reviewer').value = reviewer; localSet(key('active-reviewer', '_profile'), reviewer);
  const last = localGet(key('last-task')); state.index = Number.isInteger(last) && last >= 0 && last < state.packet.tasks.length ? last : 0;
  showTask();
}
async function save(event) {
  event.preventDefault(); if (state.saving) return;
  if ($('reviewer').value.trim() !== state.reviewer || !state.reviewer) { notice('请先点右上角“载入我的进度”，再保存到你的名下。', true); $('reviewer').focus(); return; }
  const data = values(); if (!data.confirmed) { notice('请勾选“我已核对这一版材料”；不确定的内容可以选“不确定”。', true); return; }
  const id = task().id; state.saving = true; $('saveButton').disabled = true;
  try {
    const result = await api('/api/reviews', {...data, task_id: id, reviewer: state.reviewer, packet_id: state.packet.packet_id, mode: state.session.mode});
    state.reviews[id] = result; localSet(key(id), {...data, dirty: false});
    $('saveState').textContent = '已保存到本机'; updateNav();
    notice(result.status === 'checked' ? '本项已保存。可点“下一项”继续。' : '本项已保存，疑点已保留，之后由我汇总核查。');
  } catch (error) { notice(`未保存：${error.message} 浏览器里的草稿仍保留。`, true); }
  finally { state.saving = false; $('saveButton').disabled = false; }
}
function searchText() { const text = $('textSearch').value.trim(); if (text) textView('full', text); else notice('输入要查找的英文词句。'); }
async function init() {
  try {
    [state.packet, state.session] = await Promise.all([api('/packet.json'), api('/api/session')]);
    if (state.packet.packet_id !== state.session.packet_id) throw new Error('网页材料和保存服务版本不一致。');
    if (state.session.mode === 'ui_test') { $('modeBadge').textContent = '界面测试 · 不计人工审核'; document.title = '界面测试 · 材料核对'; }
    $('loading').hidden = true; $('workspace').hidden = false;
    const previous = localGet(key('active-reviewer', '_profile'));
    if (previous) await loadReviewer(previous); else showTask();
  } catch (error) { $('loading').textContent = `材料暂时无法打开：${error.message}`; notice('请检查本地服务，并刷新页面。', true); }
}
$('loadReviewer').addEventListener('click', async () => { if (state.saving) return; try { await loadReviewer($('reviewer').value, true); notice(`已载入 ${state.reviewer} 的记录。其他审阅者的意见不会展示。`); } catch (error) { notice(error.message, true); } });
$('reviewer').addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); $('loadReviewer').click(); } });
$('reviewForm').addEventListener('input', draft);
$('reviewForm').addEventListener('submit', save);
$('previousTask').addEventListener('click', () => navigate(state.index - 1));
$('nextTask').addEventListener('click', () => navigate(state.index + 1));
$('pdfPage').addEventListener('change', event => displayPage(event.target.value));
$('prevPage').addEventListener('click', () => displayPage(state.page - 1));
$('nextPage').addEventListener('click', () => displayPage(state.page + 1));
$('pdfImage').addEventListener('load', () => state.seenPages.add(state.page));
$('pdfImage').addEventListener('error', () => notice('该页图片未能读取，请打开完整 PDF，或刷新后重试。', true));
$('zoom').addEventListener('change', event => { $('pdfImage').style.width = `${event.target.value}%`; });
$('searchButton').addEventListener('click', searchText);
$('textSearch').addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); searchText(); } });
$('helpButton').addEventListener('click', () => $('helpDialog').showModal());
$('closeHelp').addEventListener('click', () => $('helpDialog').close());
$('exportButton').addEventListener('click', async () => {
  try {
    if (!state.reviewer) throw new Error('请先载入你的进度。');
    const bundle = await api(`/api/export?reviewer=${encodeURIComponent(state.reviewer)}`);
    const url = URL.createObjectURL(new Blob([JSON.stringify(bundle, null, 2)], {type: 'application/json'}));
    const link = element('a'); link.href = url; link.download = `review-${state.session.mode}-${state.packet.packet_id.slice(0, 8)}-${new Date().toISOString().slice(0, 10)}.json`;
    link.click(); setTimeout(() => URL.revokeObjectURL(url), 1000);
    notice(`已导出 ${bundle.reviews.length} 项保存记录。浏览器草稿需先保存，才会进入备份。`);
  } catch (error) { notice(error.message, true); }
});
$('importButton').addEventListener('click', () => { if (!state.saving) $('importFile').click(); });
$('importFile').addEventListener('change', async event => {
  const file = event.target.files[0]; if (!file) return;
  try {
    if (file.size > 1_000_000) throw new Error('备份文件过大，请选择本页导出的 JSON。');
    const bundle = JSON.parse(await file.text()); const result = await api('/api/import', bundle);
    await loadReviewer(result.reviewer);
    notice(`导入完成：新增 ${result.added} 项，相同 ${result.unchanged} 项，冲突 ${result.conflicts.length} 项。${result.conflicts.length ? '冲突项保留本机记录：' + result.conflicts.join('、') : ''}`);
  } catch (error) { notice(`未导入：${error.message}`, true); }
  finally { event.target.value = ''; }
});
init();
