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
    auth_error: 'رمز الدخول مفقود أو غير صحيح. افتح الرابط الذي ظهر في الطرفية عند تشغيل hayula dashboard.',
    tab_run: 'تشغيل', tab_history: 'السجل', tab_memory: 'الذاكرة', tab_settings: 'الإعدادات',
    new_task: 'مهمة جديدة', task_placeholder: 'مثال: ابحث عن سعر البيتكوين واكتب تقريراً قصيراً',
    plan_mode: 'وضع التخطيط (مهام فرعية متوازية)', run: 'شغّل', cancel: 'إيقاف',
    live_log: 'السجل المباشر', no_run: 'ما فيه تشغيل حالياً.', refresh: 'تحديث',
    memory_search: 'ابحث في الذاكرة…', search: 'بحث', no_memories: 'لا توجد ذكريات.',
    model_settings: 'النموذج والأمان', provider: 'المزوّد', model: 'النموذج', api_key: 'مفتاح API',
    api_key_hint: 'اتركه فارغاً لإبقاء المفتاح الحالي', reply_language: 'لغة الرد', lang_auto: 'نفس لغة المستخدم',
    approval: 'قبل الأوامر الخطرة', approval_ask: 'اسألني', approval_always: 'اسأل دائماً', approval_never: 'لا تسأل',
    save: 'حفظ', saved: 'تم الحفظ.', key_set: '🔑 المفتاح محفوظ', key_missing: '⚠ لا يوجد مفتاح',
    system: 'النظام', update_hint: 'للتحديث، شغّل في الطرفية (مع checksum من صفحة الإصدار):',
    step: 'الخطوة', approve: 'سماح', deny: 'رفض', approval_needed: 'يحتاج موافقتك',
    approved: 'تمت الموافقة', denied: 'تم الرفض', status_ok: '🟢 جاهز', status_nokey: '🟡 بدون مفتاح',
    running: 'يعمل…', compacted: 'تم ضغط السياق', fallback: 'تحويل للنموذج الاحتياطي', plan: 'الخطة',
    result: 'النتيجة', no_runs: 'لا يوجد تشغيلات بعد.'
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
    result: 'Result', no_runs: 'No runs yet.'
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
      box = el('div', 'ev model'); box.append(el('div', 'meta', who + (ev.stop_reason || ''))); box.append(el('div', '', ev.text)); break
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
    const { run_id: runId } = await api('/runs', { task, plan: document.getElementById('planMode').checked })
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
    badge.textContent = (s.has_api_key || s.provider === 'ollama' ? t('status_ok') : t('status_nokey')) + ` · ${s.provider}/${s.model}`
    badge.className = 'badge ' + (s.has_api_key || s.provider === 'ollama' ? 'ok' : 'warn')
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
  document.getElementById('setProvider').onchange = (e) => {
    const p = PROVIDERS[e.target.value]
    document.getElementById('setModel').value = p ? p.model : ''
  }
  refreshStatus()
  setInterval(refreshStatus, 20000)
})
