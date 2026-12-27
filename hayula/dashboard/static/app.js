'use strict'

// ---- token: passed once in the URL fragment, then kept for this tab only ----
;(function captureToken () {
  const m = location.hash.match(/token=([A-Za-z0-9_-]+)/)
  if (m) {
    sessionStorage.setItem('hayula_token', m[1])
    history.replaceState(null, '', location.pathname)
  }
})()
const TOKEN = sessionStorage.getItem('hayula_token') || ''

// ---- i18n ----
const I18N = {
  ar: {
    auth_error: 'رمز الدخول مفقود أو غير صالح. افتح الرابط الكامل الذي ظهر في الطرفية عند تشغيل hayula dashboard.',
    tab_run: 'تشغيل', tab_history: 'السجل', tab_memory: 'الذاكرة', tab_settings: 'الإعدادات',
    new_task: 'مهمة جديدة', task_placeholder: 'مثال: ابحث عن سعر البيتكوين واكتب تقريراً مختصراً',
    plan_mode: 'وضع التخطيط (تقسيم المهمة لمهام فرعية متوازية)', run: 'بدء التنفيذ', cancel: 'إيقاف',
    live_log: 'السجل المباشر', no_run: 'لا توجد مهام قيد التشغيل حالياً.', refresh: 'تحديث',
    memory_search: 'ابحث في الذاكرة…', search: 'بحث', no_memories: 'لا توجد ذكريات محفوظة.',
    model_settings: 'النموذج والأمان', provider: 'المزوّد', model: 'النموذج', api_key: 'مفتاح API',
    api_key_hint: 'اتركه فارغاً للإبقاء على المفتاح الحالي', reply_language: 'لغة الرد', lang_auto: 'تلقائي (لغة المستخدم)',
    approval: 'الأوامر الحساسة', approval_ask: 'اطلب موافقتي', approval_always: 'اطلب موافقتي دائماً', approval_never: 'تشغيل مباشر دون سؤال',
    save: 'حفظ', saved: 'تم الحفظ بنجاح.', key_set: '🔑 المفتاح محفوظ', key_missing: '⚠ لا يوجد مفتاح',
    system: 'النظام', update_hint: 'للتحديث، شغّل الأمر التالي في الطرفية (مع checksum من صفحة الإصدار):',
    step: 'الخطوة', approve: 'موافقة', deny: 'رفض', approval_needed: 'بانتظار موافقتك',
    approved: 'تمت الموافقة', denied: 'تم الرفض', status_ok: '🟢 جاهز', status_nokey: '🟡 بدون مفتاح',
    running: 'جارٍ التنفيذ…', compacted: 'تم تلخيص السياق', fallback: 'تم التحويل إلى النموذج الاحتياطي', plan: 'الخطة',
    result: 'النتيجة', no_runs: 'لا توجد مهام سابقة بعد.',
    tab_files: 'الملفات', tab_skills: 'المهارات', workspace_files: 'ملفات مساحة العمل', upload: 'رفع ملفات',
    download: 'تنزيل', drop_hint: 'أو اسحب الملفات وأفلتها هنا. يمكن للوكيل قراءة ملفات مساحة العمل.',
    empty_folder: 'المجلد فارغ.', uploading: 'جارٍ الرفع…', uploaded: 'تم الرفع:', exists_overwrite: 'الملف موجود مسبقاً. هل تريد استبداله؟',
    attach: '📎 إرفاق ملفات', attached: 'الملفات المرفقة (في مساحة العمل):',
    skills_hint: 'المهارات هي تعليمات جاهزة يستدعيها الوكيل عند الحاجة. أضف مهاراتك في هذا المجلد أو اطلب من الوكيل: «أنشئ مهارة لـ…».',
    no_skills: 'لا توجد مهارات مضافة.', skills_off: 'المهارات معطّلة (skills.enabled: false).', skill_files: 'ملفات'
  },
  en: {
    auth_error: 'Missing or wrong access token. Open the link printed in the terminal by `hayula dashboard`.',
    tab_run: 'Run', tab_history: 'History', tab_memory: 'Memory', tab_settings: 'Settings',
    new_task: 'New task', task_placeholder: 'e.g. Research the Bitcoin price and write a short report',
    plan_mode: 'Plan mode (parallel sub-tasks)', run: 'Run', cancel: 'Stop',
    live_log: 'Live log', no_run: 'Nothing running.', refresh: 'Refresh',
    memory_search: 'Search memory…', search: 'Search', no_memories: 'No memories.',
    model_settings: 'Model & safety', provider: 'Provider', model: 'Model', api_key: 'API key',
    api_key_hint: 'Leave empty to keep the current key', reply_language: 'Reply language', lang_auto: 'Match the user',
    approval: 'Before risky commands', approval_ask: 'Ask me', approval_always: 'Always ask', approval_never: 'Never ask',
    save: 'Save', saved: 'Saved.', key_set: '🔑 Key stored', key_missing: '⚠ No key',
    system: 'System', update_hint: 'To update, run this in a terminal (with the checksum from the release page):',
    step: 'Step', approve: 'Allow', deny: 'Deny', approval_needed: 'Needs your approval',
    approved: 'Approved', denied: 'Denied', status_ok: '🟢 Ready', status_nokey: '🟡 No key',
    running: 'running…', compacted: 'Context compacted', fallback: 'Switched to fallback model', plan: 'Plan',
    result: 'Result', no_runs: 'No runs yet.',
    tab_files: 'Files', tab_skills: 'Skills', workspace_files: 'Workspace files', upload: 'Upload files',
    download: 'Download', drop_hint: 'Or drag and drop files here. The agent can see everything in the workspace.',
    empty_folder: 'This folder is empty.', uploading: 'Uploading…', uploaded: 'Uploaded:', exists_overwrite: 'This file exists. Replace it?',
    attach: '📎 Attach files', attached: 'Attached files (in the workspace):',
    skills_hint: 'Skills are instructions the agent loads when a task matches. Add your own in this folder, or ask the agent: "make a skill for…".',
    no_skills: 'No skills.', skills_off: 'Skills are turned off (skills.enabled: false).', skill_files: 'files'
  }
}
let LANG = localStorage.getItem('hayula_lang') || 'ar'
const t = (k) => (I18N[LANG] && I18N[LANG][k]) || I18N.en[k] || k

function applyLang () {
  document.documentElement.lang = LANG
  document.documentElement.dir = LANG === 'ar' ? 'rtl' : 'ltr'
  document.querySelectorAll('[data-i18n]').forEach(el => { el.textContent = t(el.dataset.i18n) })
  document.querySelectorAll('[data-i18n-placeholder]').forEach(el => { el.placeholder = t(el.dataset.i18nPlaceholder) })
  document.getElementById('langToggle').textContent = LANG === 'ar' ? 'EN' : 'ع'
}

// ---- api ----
async function api (path, body) {
  const opts = { headers: { Authorization: 'Bearer ' + TOKEN } }
  if (body !== undefined) {
    opts.method = 'POST'
    opts.headers['Content-Type'] = 'application/json'
    opts.body = JSON.stringify(body)
  }
  const r = await fetch('/api' + path, opts)
  if (r.status === 401) document.getElementById('authError').classList.remove('hidden')
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new Error(data.error || ('HTTP ' + r.status))
  return data
}

async function streamEvents (runId, onEvent, follow = true) {
  const r = await fetch(`/api/runs/${encodeURIComponent(runId)}/events?follow=${follow ? 1 : 0}`,
    { headers: { Authorization: 'Bearer ' + TOKEN } })
  if (!r.ok || !r.body) return
  const reader = r.body.getReader()
  const dec = new TextDecoder()
  let buf = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    buf += dec.decode(value, { stream: true })
    let i
    while ((i = buf.indexOf('\n')) >= 0) {
      const line = buf.slice(0, i).trim()
      buf = buf.slice(i + 1)
      if (line) { try { onEvent(JSON.parse(line)) } catch (e) {} }
    }
  }
}

// ---- rendering (textContent only: run output is untrusted) ----
function el (tag, cls, text) {
  const e = document.createElement(tag)
  if (cls) e.className = cls
  if (text !== undefined) e.textContent = text
  return e
}
const clip = (s, n = 1500) => (s && s.length > n ? s.slice(0, n) + '…' : (s || ''))
const fmtArgs = (a) => { try { return JSON.stringify(a, null, 1) } catch (e) { return String(a) } }

function renderEvent (ev, log, runId, live) {
  const who = ev.agent && ev.agent !== 'main' ? `[${ev.agent}] ` : ''
  let box = null
  switch (ev.type) {
    case 'step':
      if (ev.agent === 'main') document.getElementById('runStatus').textContent = `${t('step')} ${ev.n}/${ev.max}`
      return
    case 'model_response':
      if (!ev.text) return
      box = el('div', 'ev model')
      box.append(el('div', 'meta', who + (ev.stop_reason || '')))
      if (window.HayulaRichUI && window.HayulaRichUI.hasBlocks(ev.text)) {
        const richWrap = el('div', '')
        window.HayulaRichUI.renderInto(richWrap, ev.text)
        box.append(richWrap)
      } else {
        box.append(el('div', '', ev.text))
      }
      break
    case 'tool_call':
      box = el('div', 'ev tool', `${who}→ ${ev.name}\n${clip(fmtArgs(ev.arguments), 800)}`); break
    case 'tool_result':
      box = el('div', 'ev tool' + (ev.ok ? '' : ' err'), `${who}${ev.ok ? '✓' : '✗'} ${ev.name} (${ev.duration_s}s)\n${clip(ev.output)}`); break
    case 'plan':
      box = el('div', 'ev', `${t('plan')}:\n` + (ev.steps || []).map(s => `• [${s.id}] ${s.task}`).join('\n')); break
    case 'compaction':
      box = el('div', 'ev', `🗜 ${t('compacted')} (${ev.before_chars} → ${ev.after_chars})`); break
    case 'fallback':
      box = el('div', 'ev err', `↪ ${t('fallback')}: ${ev.to}\n${clip(ev.error, 300)}`); break
    case 'error':
      box = el('div', 'ev err', who + '❌ ' + ev.error); break
    case 'approval_request': {
      box = el('div', 'ev approval')
      box.id = 'appr-' + ev.request_id
      box.append(el('div', 'meta', `${who}⚠ ${t('approval_needed')}: ${ev.kind} — ${(ev.reasons || []).join(', ')}`))
      box.append(el('div', '', clip(ev.detail, 2000)))
      if (live) {
        const actions = el('div', 'actions')
        const yes = el('button', 'primary small', t('approve'))
        const no = el('button', 'deny small', t('deny'))
        const answer = async (approve) => {
          yes.disabled = no.disabled = true
          await api(`/runs/${runId}/approvals/${ev.request_id}`, { approve }).catch(() => {})
        }
        yes.onclick = () => answer(true)
        no.onclick = () => answer(false)
        actions.append(yes, no)
        box.append(actions)
      }
      break
    }
    case 'approval_decision': {
      const req = document.getElementById('appr-' + ev.request_id)
      if (req) { req.querySelector('.actions')?.remove(); req.append(el('div', 'meta', ev.approved ? '✓ ' + t('approved') : '✗ ' + t('denied'))) }
      return
    }
    case 'run_end':
      if (ev.agent !== 'main') return
      box = el('div', 'ev end'); box.append(el('div', 'meta', `${t('result')} · ${ev.status}`)); box.append(el('div', '', ev.result || '')); break
    default:
      return
  }
  log.append(box)
  log.scrollTop = log.scrollHeight
}

// ---- run tab ----
let currentRun = null
async function startRun () {
  const task = document.getElementById('taskInput').value.trim()
  if (!task) return
  const log = document.getElementById('eventLog')
  log.replaceChildren()
  const runBtn = document.getElementById('runBtn')
  const cancelBtn = document.getElementById('cancelBtn')
  runBtn.disabled = true
  try {
    const { run_id: runId } = await api('/runs', { task: taskWithAttachments(task), plan: document.getElementById('planMode').checked })
    attached.length = 0
    document.getElementById('attachList').replaceChildren()
    currentRun = runId
    cancelBtn.classList.remove('hidden')
    document.getElementById('runStatus').textContent = t('running')
    await streamEvents(runId, ev => {
      renderEvent(ev, log, runId, true)
      if (ev.type === 'run_end' && ev.agent === 'main') document.getElementById('runStatus').textContent = ev.status
    })
  } catch (e) {
    log.append(el('div', 'ev err', String(e.message || e)))
  } finally {
    runBtn.disabled = false
    cancelBtn.classList.add('hidden')
    currentRun = null
    refreshStatus()
  }
}

// ---- files ----
const fmtSize = (n) => n == null ? '' : n < 1024 ? n + ' B' : n < 1048576 ? (n / 1024).toFixed(1) + ' KB' : (n / 1048576).toFixed(1) + ' MB'

async function uploadFile (file, folder, overwrite = false, rename = false) {
  const q = `?path=${encodeURIComponent(folder || '')}&name=${encodeURIComponent(file.name)}&overwrite=${overwrite ? 1 : 0}&rename=${rename ? 1 : 0}`
  const r = await fetch('/api/files/upload' + q, {
    method: 'POST',
    headers: { Authorization: 'Bearer ' + TOKEN, 'Content-Type': 'application/octet-stream' },
    body: file
  })
  const data = await r.json().catch(() => ({}))
  if (r.status === 409 && !overwrite && confirm(`${t('exists_overwrite')}\n${data.path}`)) return uploadFile(file, folder, true)
  if (!r.ok) throw new Error(`${file.name}: ${data.error || 'HTTP ' + r.status}`)
  return data.path
}

async function uploadMany (files, folder, msgEl, rename = false) {
  const done = []
  msgEl.textContent = t('uploading')
  for (const f of files) {
    try { done.push(await uploadFile(f, folder, false, rename)) } catch (e) { msgEl.textContent = '❌ ' + e.message; return done }
  }
  msgEl.textContent = done.length ? `${t('uploaded')} ${done.join(', ')}` : ''
  return done
}

async function downloadFile (rel) {
  const r = await fetch('/api/files/download?path=' + encodeURIComponent(rel), { headers: { Authorization: 'Bearer ' + TOKEN } })
  if (!r.ok) { const d = await r.json().catch(() => ({})); throw new Error(d.error || 'HTTP ' + r.status) }
  const url = URL.createObjectURL(await r.blob())
  const a = el('a')
  a.href = url
  a.download = rel.split('/').pop()
  document.body.append(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 60000)
}

let filesFolder = ''
async function loadFiles (folder = filesFolder) {
  const msg = document.getElementById('filesMsg')
  let data
  try { data = await api('/files?path=' + encodeURIComponent(folder)) } catch (e) { msg.textContent = '❌ ' + e.message; return }
  filesFolder = data.path
  const crumbs = document.getElementById('filesPath')
  crumbs.replaceChildren()
  const parts = data.path ? data.path.split('/') : []
  const root = el('a', '', '🏠 ' + data.root.split(/[\\/]/).pop())
  root.onclick = () => loadFiles('')
  crumbs.append(root)
  parts.forEach((p, i) => {
    const a = el('a', 'bidi', p)
    a.onclick = () => loadFiles(parts.slice(0, i + 1).join('/'))
    crumbs.append(el('span', 'muted', '/'), a)
  })
  const list = document.getElementById('fileList')
  list.replaceChildren()
  if (!data.entries.length) list.append(el('li', 'muted', t('empty_folder')))
  for (const e of data.entries) {
    const rel = (data.path ? data.path + '/' : '') + e.name
    const li = el('li', e.dir ? 'dir' : '')
    const name = el('span', 'name')
    name.append(el('span', '', e.dir ? '📁 ' : '📄 '), el('span', 'bidi', e.name))
    li.append(name, el('span', 'size ltr', fmtSize(e.size)))
    if (e.dir) {
      name.onclick = () => loadFiles(rel)
    } else {
      const b = el('button', 'ghost small', t('download'))
      b.onclick = () => downloadFile(rel).catch(err => { msg.textContent = '❌ ' + err.message })
      li.append(b)
    }
    list.append(li)
  }
}

// ---- attachments on the run tab ----
const attached = []
async function attachFiles (files) {
  const box = document.getElementById('attachList')
  const msg = el('span', 'muted bidi')
  box.append(msg)
  // never ask here: a name that already exists gets a new one, e.g. "data (2).csv"
  const paths = await uploadMany(files, '', msg, true)
  for (const p of paths) if (!attached.includes(p)) attached.push(p)
  const chips = attached.map(p => el('span', 'chip bidi', '📎 ' + p))
  if (msg.textContent.startsWith('❌')) chips.push(msg)
  box.replaceChildren(...chips)
}

function taskWithAttachments (task) {
  return attached.length ? `${task}\n\n${t('attached')} ${attached.join(', ')}` : task
}

// ---- skills tab ----
async function loadSkills () {
  const data = await api('/skills').catch(() => null)
  const list = document.getElementById('skillList')
  list.replaceChildren()
  if (!data) return
  document.getElementById('skillsDir').textContent = '📁 ' + data.user_dir
  if (!data.enabled) list.append(el('li', 'muted', t('skills_off')))
  if (!data.skills.length) list.append(el('li', 'muted', t('no_skills')))
  for (const s of data.skills) {
    const li = el('li')
    const title = el('div')
    title.append(el('strong', '', s.name), el('span', 'src', s.source))
    li.append(title, el('div', 'muted bidi', s.description))
    li.onclick = () => showSkill(s.name)
    list.append(li)
  }
  for (const p of data.problems || []) list.append(el('li', 'muted', '⚠ ' + p))
}

async function showSkill (name) {
  const s = await api('/skills/' + encodeURIComponent(name)).catch(() => null)
  if (!s) return
  document.getElementById('skillCard').classList.remove('hidden')
  document.getElementById('skillTitle').textContent = `${s.name} · ${s.source}`
  document.getElementById('skillMeta').textContent = s.description + (s.files.length ? ` · ${s.files.length} ${t('skill_files')}: ${s.files.slice(0, 20).join(', ')}` : '')
  document.getElementById('skillBody').textContent = s.instructions
}

// ---- history tab ----
async function loadRuns () {
  const list = document.getElementById('runList')
  const { runs } = await api('/runs').catch(() => ({ runs: [] }))
  list.replaceChildren()
  if (!runs.length) list.append(el('li', 'muted', t('no_runs')))
  for (const r of runs) {
    const when = new Date(r.started * 1000).toLocaleString(LANG === 'ar' ? 'ar' : 'en')
    const li = el('li', '', `${when} · ${r.status} · ${clip(r.task, 120)}`)
    li.onclick = async () => {
      document.getElementById('historyTitle').textContent = r.run_id
      const log = document.getElementById('historyLog')
      log.replaceChildren()
      await streamEvents(r.run_id, ev => renderEvent(ev, log, r.run_id, false), false)
    }
    list.append(li)
  }
}

// ---- memory tab ----
async function loadMemory () {
  const q = document.getElementById('memoryQuery').value.trim()
  const { memories } = await api('/memory' + (q ? '?q=' + encodeURIComponent(q) : '')).catch(() => ({ memories: [] }))
  const list = document.getElementById('memoryList')
  list.replaceChildren()
  if (!memories.length) list.append(el('li', 'muted', t('no_memories')))
  for (const m of memories) list.append(el('li', '', `#${m.id} · ${m.created} · ${m.text}`))
}

// ---- settings tab ----
let PROVIDERS = {}
async function loadSettings () {
  const data = await api('/config')
  PROVIDERS = data.providers
  const sel = document.getElementById('setProvider')
  sel.replaceChildren()
  for (const p of Object.keys(PROVIDERS)) sel.append(new Option(p, p))
  sel.value = data.config.model.provider
  document.getElementById('setModel').value = data.config.model.model || ''
  document.getElementById('setLanguage').value = data.config.agent.language || 'auto'
  document.getElementById('setApproval').value = data.config.safety.approval
  document.getElementById('keyState').textContent = data.has_api_key ? t('key_set') : t('key_missing')
}

async function saveSettings () {
  const msg = document.getElementById('settingsMsg')
  const body = {
    provider: document.getElementById('setProvider').value,
    model: document.getElementById('setModel').value.trim(),
    language: document.getElementById('setLanguage').value,
    approval: document.getElementById('setApproval').value
  }
  const key = document.getElementById('setKey').value.trim()
  if (key) body.api_key = key
  try {
    const r = await api('/config', body)
    document.getElementById('setKey').value = ''
    msg.textContent = t('saved') + ' ' + r.path + (r.key_stored_in ? ' · 🔑 ' + r.key_stored_in : '')
    await loadSettings()
    refreshStatus()
  } catch (e) {
    msg.textContent = '❌ ' + e.message
  }
}

// ---- status ----
async function refreshStatus () {
  try {
    const s = await api('/status')
    const badge = document.getElementById('statusBadge')
    const keyOk = s.has_api_key || s.needs_key === false
    badge.textContent = (keyOk ? t('status_ok') : t('status_nokey')) + ` · ${s.provider}/${s.model}`
    badge.className = 'badge ' + (keyOk ? 'ok' : 'warn')
    const table = document.getElementById('statusTable')
    table.replaceChildren()
    const rows = [['Version', s.version], ['Config', s.config_path || '—'], ['Provider', `${s.provider}/${s.model}`],
      ['Approval', s.approval], ['Sandbox', s.sandbox ? 'Docker' : 'off'], ['Python', s.python], ['Runs', s.runs_dir]]
    if (s.provider === 'ollama') rows.push(['Ollama', s.ollama])
    for (const [k, v] of rows) { const tr = el('tr'); tr.append(el('td', '', k), el('td', '', String(v))); table.append(tr) }
  } catch (e) {}
}

// ---- init ----
document.addEventListener('DOMContentLoaded', () => {
  applyLang()
  if (!TOKEN) document.getElementById('authError').classList.remove('hidden')
  document.getElementById('langToggle').onclick = () => {
    LANG = LANG === 'ar' ? 'en' : 'ar'
    localStorage.setItem('hayula_lang', LANG)
    applyLang()
  }
  document.querySelectorAll('.tab').forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll('.tab, .tab-content').forEach(x => x.classList.remove('active'))
      btn.classList.add('active')
      document.getElementById('tab-' + btn.dataset.tab).classList.add('active')
      if (btn.dataset.tab === 'history') loadRuns()
      if (btn.dataset.tab === 'memory') loadMemory()
      if (btn.dataset.tab === 'files') loadFiles()
      if (btn.dataset.tab === 'skills') loadSkills()
      if (btn.dataset.tab === 'settings') loadSettings()
    }
  })
  document.getElementById('runBtn').onclick = startRun
  document.getElementById('taskInput').addEventListener('keydown', e => {
    if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) startRun()
  })
  document.getElementById('cancelBtn').onclick = () => { if (currentRun) api(`/runs/${currentRun}/cancel`, {}).catch(() => {}) }
  document.getElementById('refreshRuns').onclick = loadRuns
  document.getElementById('memorySearch').onclick = loadMemory
  document.getElementById('saveSettings').onclick = saveSettings
  document.getElementById('refreshFiles').onclick = () => loadFiles()
  document.getElementById('refreshSkills').onclick = loadSkills
  const uploadInput = document.getElementById('uploadInput')
  document.getElementById('uploadBtn').onclick = () => uploadInput.click()
  uploadInput.onchange = async () => {
    await uploadMany([...uploadInput.files], filesFolder, document.getElementById('filesMsg'))
    uploadInput.value = ''
    loadFiles()
  }
  const card = document.getElementById('filesCard')
  card.addEventListener('dragover', e => { e.preventDefault(); card.classList.add('dragging') })
  card.addEventListener('dragleave', () => card.classList.remove('dragging'))
  card.addEventListener('drop', async e => {
    e.preventDefault()
    card.classList.remove('dragging')
    await uploadMany([...e.dataTransfer.files], filesFolder, document.getElementById('filesMsg'))
    loadFiles()
  })
  const attachInput = document.getElementById('attachInput')
  document.getElementById('attachBtn').onclick = () => attachInput.click()
  attachInput.onchange = async () => { await attachFiles([...attachInput.files]); attachInput.value = '' }
  document.getElementById('setProvider').onchange = (e) => {
    const p = PROVIDERS[e.target.value]
    document.getElementById('setModel').value = p ? p.model : ''
  }
  refreshStatus()
  setInterval(refreshStatus, 20000)
})
