const query = (selector) => document.querySelector(selector)
const queryAll = (selector) => [...document.querySelectorAll(selector)]

const pageTitleMap = { dashboard: '控制室', library: '音频库', device: '设备', settings: '设置' }
const state = { view: 'dashboard', qrSessionId: '', qrTimer: 0, jobTimers: new Map() }

function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>'"]/g, (character) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[character])
}

function showToast(message) {
  const toast = query('#toast')
  toast.textContent = message || '操作没有完成'
  toast.classList.add('show')
  window.clearTimeout(showToast.timer)
  showToast.timer = window.setTimeout(() => toast.classList.remove('show'), 3200)
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, { headers: { 'Content-Type': 'application/json', ...(options.headers || {}) }, ...options })
  const contentType = response.headers.get('content-type') || ''
  const data = contentType.includes('application/json') ? await response.json() : {}
  if (!response.ok) throw new Error(data.detail || data.message || '请求失败')
  return data
}

function openView(viewName) {
  state.view = viewName
  queryAll('.view').forEach((view) => {
    const active = view.dataset.view === viewName
    view.hidden = !active
    view.classList.toggle('active', active)
  })
  queryAll('[data-view-link]').forEach((link) => link.classList.toggle('active', link.dataset.viewLink === viewName))
  query('#topbarPage').textContent = pageTitleMap[viewName] || '控制室'
  window.history.replaceState(null, '', `#${viewName}`)
}

function renderResults(data) {
  const localList = data.local || []
  const remoteList = data.results || []
  query('#resultCount').textContent = `${localList.length} 本地 · ${remoteList.length} 在线`
  const items = [...localList.map((item) => ({ ...item, sourceType: 'local' })), ...remoteList.map((item) => ({ ...item, sourceType: 'remote' }))]
  const container = query('#resultsList')
  if (!items.length) {
    const message = data.source === 'unavailable' ? '在线搜索暂不可用' : '没有找到匹配内容'
    const detail = data.message || '换一个关键词，或者先在音频库里浏览本地内容。'
    container.innerHTML = `<div class="empty-result"><span class="empty-mark">—</span><strong>${escapeHtml(message)}</strong><span>${escapeHtml(detail)}</span></div>`
    return
  }
  container.innerHTML = items.map((item, index) => {
    const title = escapeHtml(item.title || '未命名内容')
    const safeTitle = encodeURIComponent(item.title || '未命名内容')
    const targetUrl = item.url || item.webpage_url || ''
    const safeUrl = encodeURIComponent(targetUrl)
    const actionLabel = item.sourceType === 'local' ? '播放' : '下载并播放'
    const actionKey = item.sourceType === 'local' ? 'data-play-local' : 'data-play-remote'
    const sourceLabel = item.sourceType === 'local' ? '本地音频 · 可直接播放' : `${escapeHtml(item.uploader || 'Bilibili')} · ${escapeHtml(item.duration || '在线内容')}`
    return `<article class="result-item"><span class="result-index">${String(index + 1).padStart(2, '0')}</span><div class="result-main"><strong>${title}</strong><span>${sourceLabel}</span></div><div class="result-actions"><button class="small-button" ${actionKey}="${safeUrl}" data-title="${safeTitle}">${actionLabel}</button><button class="small-button mute" data-blacklist="${encodeURIComponent(item.id || targetUrl || item.title || '')}" data-title="${safeTitle}">跳过</button></div></article>`
  }).join('')
}

function renderLibrary(items) {
  const list = items || []
  query('#metricLibrary').textContent = `${list.length} 首`
  query('#libraryTotal').textContent = `${list.length} 首`
  const container = query('#libraryGrid')
  container.innerHTML = list.length ? list.map((item) => `<article class="library-item" data-library-title="${escapeHtml(item.title)}"><strong>${escapeHtml(item.title)}</strong><span>本地 · 点击卡片播放</span></article>`).join('') : '<div class="empty-result"><strong>音频库还是空的</strong><span>在控制室搜索内容，下载后会出现在这里。</span></div>'
}

function updateConnection(speaker) {
  const connected = Boolean(speaker?.connected)
  const playing = Boolean(speaker?.playing)
  const deviceName = speaker?.device_name || '尚未连接'
  query('#connectionStatus').innerHTML = `<span class="signal-dot" style="background:${connected ? 'var(--mint)' : 'var(--subtle)'}"></span><span>${connected ? '音箱已连接' : '等待连接'}</span>`
  query('#heroDevice').textContent = connected ? deviceName : '尚未连接'
  query('#metricDevice').textContent = connected ? deviceName : '未连接'
  query('#deviceName').textContent = connected ? deviceName : '等待扫码登录'
  query('#deviceDetail').textContent = connected ? '小爱音箱已准备好，可以接收本地音频和播放控制。' : '使用小米 App 扫描右侧二维码，连接完成后就能控制播放。'
  query('#deviceState').innerHTML = `<i></i>${connected ? '已连接' : '未连接'}`
  query('#deviceState').classList.toggle('online', connected)
  query('#playbackState').innerHTML = `<i></i>${playing ? '播放中' : '空闲'}`
  query('#playbackState').classList.toggle('online', playing)
  query('#currentTitle').textContent = speaker?.current_title || '还没有播放内容'
  query('#trackMeta').textContent = connected ? (playing ? '正在通过 Mina 服务播放' : '连接完成，等待下一条声音') : '连接音箱后，选择一首本地音频或搜索结果'
  query('#trackKicker').textContent = playing ? 'LIVE OUTPUT' : 'WAITING FOR AUDIO'
}

async function refreshStatus() {
  const [status, library] = await Promise.all([requestJson('/api/status'), requestJson('/api/library')])
  updateConnection(status.speaker)
  renderLibrary(library.items || [])
  return status
}

async function loadSettings() {
  const data = await requestJson('/api/settings')
  query('#publicBaseUrl').value = data.public_base_url || ''
  query('#metricEndpoint').textContent = data.public_base_url || '未设置'
}

async function saveSettings(event) {
  event.preventDefault()
  try {
    const data = await requestJson('/api/settings', { method: 'PUT', body: JSON.stringify({ public_base_url: query('#publicBaseUrl').value }) })
    query('#publicBaseUrl').value = data.public_base_url
    query('#metricEndpoint').textContent = data.public_base_url || '未设置'
    showToast('音箱访问地址已保存')
  } catch (error) { showToast(error.message) }
}

async function pollJob(jobId, title) {
  if (state.jobTimers.has(jobId)) return
  const poll = async () => {
    try {
      const job = await requestJson(`/api/jobs/${encodeURIComponent(jobId)}`)
      if (job.status === 'queued' || job.status === 'downloading') {
        state.jobTimers.set(jobId, window.setTimeout(poll, 1600))
        return
      }
      state.jobTimers.delete(jobId)
      showToast(job.status === 'done' ? `${title} 已开始播放` : (job.message || '播放任务失败'))
      await refreshStatus()
    } catch (error) {
      state.jobTimers.delete(jobId)
      showToast(error.message)
    }
  }
  state.jobTimers.set(jobId, window.setTimeout(poll, 650))
}

async function playItem(title, url) {
  try {
    const result = await requestJson('/api/play', { method: 'POST', body: JSON.stringify({ title, url }) })
    if (result.id && (result.status === 'queued' || result.status === 'downloading')) {
      showToast('已加入播放任务，下载完成后自动播放')
      pollJob(result.id, title)
    } else showToast(result.message || '已发送到音箱')
    await refreshStatus()
  } catch (error) { showToast(error.message) }
}

async function submitSearch(event) {
  event.preventDefault()
  const input = query('#searchInput')
  const text = input.value.trim()
  if (!text) return
  query('#resultsList').innerHTML = '<div class="empty-result"><span class="empty-mark">…</span><strong>正在搜索</strong><span>优先检查本地音频，再查询在线结果。</span></div>'
  try { renderResults(await requestJson('/api/search', { method: 'POST', body: JSON.stringify({ query: text }) })) } catch (error) { showToast(error.message) }
}

async function handleCommand(event) {
  event.preventDefault()
  const input = query('#commandInput')
  const text = input.value.trim()
  if (!text) return
  try {
    const data = await requestJson('/api/command', { method: 'POST', body: JSON.stringify({ text }) })
    if (data.parsed?.intent === 'play' && data.suggested) {
      renderResults(data.search || {})
      await playItem(data.suggested.title, data.suggested.url || data.suggested.webpage_url)
    } else showToast(data.action?.message || data.message)
    input.value = ''
  } catch (error) { showToast(error.message) }
}

async function handleResultClick(event) {
  const button = event.target.closest('button')
  if (!button) return
  const title = decodeURIComponent(button.dataset.title || '')
  if (button.dataset.playLocal || button.dataset.playRemote) {
    await playItem(title, decodeURIComponent(button.dataset.playLocal || button.dataset.playRemote))
    return
  }
  if (button.dataset.blacklist) {
    try {
      await requestJson('/api/blacklist', { method: 'POST', body: JSON.stringify({ id: decodeURIComponent(button.dataset.blacklist), title }) })
      button.closest('.result-item')?.remove()
      showToast('已从结果中跳过')
    } catch (error) { showToast(error.message) }
  }
}

function setQrContent(data) {
  const image = data.qr_image ? `<img src="${data.qr_image}" alt="小米账号登录二维码" />` : '<span>二维码生成失败</span>'
  query('#qrStage').innerHTML = image
  query('#dialogQr').innerHTML = image
  query('#loginUrl').href = data.login_url || '#'
  query('#dialogLoginUrl').href = data.login_url || '#'
  query('#qrMessage').textContent = data.message || '等待扫码确认'
  query('#dialogQrMessage').textContent = data.message || '等待扫码确认'
  query('#qrStep').textContent = data.status === 'waiting' ? '等待扫码' : '生成失败'
}

async function createQr() {
  const buttons = [query('#createQr'), query('#deviceLogin')]
  buttons.forEach((button) => { button.disabled = true })
  query('#qrStep').textContent = '正在生成'
  try {
    const data = await requestJson('/api/auth/qr', { method: 'POST' })
    state.qrSessionId = data.session_id
    setQrContent(data)
    if (data.status === 'waiting') {
      window.clearTimeout(state.qrTimer)
      state.qrTimer = window.setTimeout(pollQr, 900)
    } else buttons.forEach((button) => { button.disabled = false })
  } catch (error) {
    query('#qrMessage').textContent = error.message
    query('#dialogQrMessage').textContent = error.message
    buttons.forEach((button) => { button.disabled = false })
  }
}

async function pollQr() {
  if (!state.qrSessionId) return
  try {
    const data = await requestJson(`/api/auth/qr/${encodeURIComponent(state.qrSessionId)}`)
    query('#qrMessage').textContent = data.message || '等待扫码确认'
    query('#dialogQrMessage').textContent = data.message || '等待扫码确认'
    query('#qrStep').textContent = data.status === 'waiting' ? '等待扫码' : data.status === 'connected' ? '已连接' : '需要重试'
    if (data.status === 'waiting') state.qrTimer = window.setTimeout(pollQr, 2800)
    else {
      queryAll('#createQr, #deviceLogin').forEach((button) => { button.disabled = false })
      if (data.status === 'connected') { showToast(data.message || '音箱已连接'); query('#loginDialog').close(); await refreshStatus() }
    }
  } catch (error) {
    query('#qrMessage').textContent = error.message
    query('#dialogQrMessage').textContent = error.message
    queryAll('#createQr, #deviceLogin').forEach((button) => { button.disabled = false })
  }
}

async function stopPlayback() {
  try { const result = await requestJson('/api/stop', { method: 'POST' }); showToast(result.message); await refreshStatus() } catch (error) { showToast(error.message) }
}

async function nextTrack() {
  try {
    const result = await requestJson('/api/next', { method: 'POST' })
    showToast(result.message || (result.id ? '已加入下一首播放任务' : '队列为空'))
    if (result.id) pollJob(result.id, result.title || '下一首')
    await refreshStatus()
  } catch (error) { showToast(error.message) }
}

async function filterLibrary() {
  const text = query('#librarySearch').value.trim()
  try { renderLibrary((await requestJson(`/api/library?query=${encodeURIComponent(text)}`)).items || []) } catch (error) { showToast(error.message) }
}

function bindEvents() {
  queryAll('[data-view-link]').forEach((link) => link.addEventListener('click', () => openView(link.dataset.viewLink)))
  query('#settingsForm').addEventListener('submit', saveSettings)
  query('#searchForm').addEventListener('submit', submitSearch)
  query('#commandForm').addEventListener('submit', handleCommand)
  query('#resultsList').addEventListener('click', handleResultClick)
  query('#stopButton').addEventListener('click', stopPlayback)
  query('#nextButton').addEventListener('click', nextTrack)
  query('#topbarLogin').addEventListener('click', () => openView('device'))
  query('#deviceLogin').addEventListener('click', () => { query('#loginDialog').showModal(); createQr() })
  query('#closeLogin').addEventListener('click', () => query('#loginDialog').close())
  query('#createQr').addEventListener('click', createQr)
  queryAll('[data-command]').forEach((button) => button.addEventListener('click', () => { query('#commandInput').value = button.dataset.command; query('#commandForm').requestSubmit() }))
  query('#librarySearch').addEventListener('change', filterLibrary)
  query('#librarySearch').addEventListener('keydown', (event) => { if (event.key === 'Enter') filterLibrary() })
}

async function initialize() {
  bindEvents()
  const initialView = window.location.hash.slice(1)
  openView(pageTitleMap[initialView] ? initialView : 'dashboard')
  try { await Promise.all([loadSettings(), refreshStatus()]) } catch (error) { showToast('暂时无法读取 NAS 状态') }
  window.setInterval(() => refreshStatus().catch(() => {}), 12000)
}

initialize()
