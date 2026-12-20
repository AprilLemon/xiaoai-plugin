const $ = (selector) => document.querySelector(selector)

function showToast(message) {
  const toast = $('#toast')
  toast.textContent = message || '操作没有完成'
  toast.classList.add('show')
  window.clearTimeout(showToast.timer)
  showToast.timer = window.setTimeout(() => toast.classList.remove('show'), 3200)
}

async function requestJson(url, options = {}) {
  const response = await fetch(url, { headers: { 'Content-Type': 'application/json' }, ...options })
  const data = await response.json()
  if (!response.ok) throw new Error(data.detail || '请求失败')
  return data
}

function escapeHtml(value) {
  return String(value || '').replace(/[&<>'"]/g, (char) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', "'": '&#39;', '"': '&quot;' })[char])
}

function renderResults(data) {
  const localList = data.local || []
  const resultList = data.results || []
  $('#resultCount').textContent = `${localList.length} 本地 · ${resultList.length} 在线`
  const items = [...localList.map((item) => ({ ...item, type: 'local' })), ...resultList.map((item) => ({ ...item, type: 'remote' }))]
  $('#resultsList').innerHTML = items.length ? items.map((item, index) => {
    const action = item.type === 'local' ? `<button class="small-button" data-play-local="${encodeURIComponent(item.url)}" data-title="${encodeURIComponent(item.title)}">播放</button>` : `<button class="small-button" data-play-url="${encodeURIComponent(item.url || item.webpage_url)}" data-title="${encodeURIComponent(item.title)}">下载并播放</button>`
    return `<article class="result-item"><span class="result-index">${String(index + 1).padStart(2, '0')}</span><div class="result-main"><strong>${escapeHtml(item.title)}</strong><span>${item.type === 'local' ? '本地音频 · 可直接播放' : `${escapeHtml(item.uploader || 'Bilibili')} · ${item.duration || '在线内容'}`}</span></div><div class="result-actions">${action}<button class="small-button mute" data-blacklist="${encodeURIComponent(item.id || item.url || item.title)}" data-title="${encodeURIComponent(item.title)}">跳过</button></div></article>`
  }).join('') : '<div class="empty-state"><strong>没有找到结果</strong><span>换一个短一点的关键词试试</span></div>'
}

function renderLibrary(list) {
  $('#libraryCount').textContent = `${list.length} 首`
  $('#libraryList').innerHTML = list.slice(0, 8).map((item) => `<div class="library-item"><strong>${escapeHtml(item.title)}</strong><span>本地</span></div>`).join('') || '<div class="empty-state"><span>还没有下载内容</span></div>'
}

function updateConnection(speaker) {
  const connected = Boolean(speaker.connected)
  $('#connectionPill').innerHTML = `<span class="status-dot"></span>${connected ? '音箱已连接' : '等待连接'}`
  $('#connectionPill').style.color = connected ? '#147b4c' : 'var(--muted)'
  $('#accountName').textContent = connected ? speaker.device_name : '等待扫码登录'
  $('#accountMeta').textContent = connected ? '已登录 · Mina 服务可用' : '还没有可用的 Xiaomi 账号'
  $('#accountState').textContent = connected ? '正常' : '未连接'
  $('#accountState').classList.toggle('online', connected)
  $('#deviceName').textContent = connected ? speaker.device_name : '尚未发现音箱'
  $('#deviceMeta').textContent = connected ? '在线 · 可控制' : '扫码登录后会显示设备'
  $('#deviceState').textContent = connected ? '在线' : '离线'
  $('#deviceState').classList.toggle('online', connected)
  $('#playbackDevice').textContent = connected ? `${speaker.device_name} · Mina 服务可用` : '等待连接音箱'
  $('#playbackState').textContent = speaker.playing ? '播放中' : '空闲'
  $('#playbackState').classList.toggle('online', speaker.playing)
  $('#currentTitle').textContent = speaker.current_title || '等待播放'
  $('#toolConnection').textContent = connected ? '音箱已连接' : '等待连接'
}

async function refreshStatus() {
  const data = await requestJson('/api/status')
  updateConnection(data.speaker)
  const localResult = await requestJson('/api/search', { method: 'POST', body: JSON.stringify({ query: '__local_only__' }) })
  renderLibrary(localResult.local || [])
}

async function saveBaseUrl() {
  try {
    const data = await requestJson('/api/settings', { method: 'PUT', body: JSON.stringify({ public_base_url: $('#publicBaseUrl').value }) })
    $('#publicBaseUrl').value = data.public_base_url
    $('#toolBaseUrl').textContent = data.public_base_url
    showToast('服务器地址已保存')
  } catch (error) { showToast(error.message) }
}

async function loadBaseUrl() {
  const data = await requestJson('/api/settings')
  $('#publicBaseUrl').value = data.public_base_url
  $('#toolBaseUrl').textContent = data.public_base_url || '未设置'
}

async function handlePlay(title, url) {
  $('#currentTitle').textContent = title
  try {
    const result = await requestJson('/api/play', { method: 'POST', body: JSON.stringify({ title, url }) })
    showToast(result.message)
    await refreshStatus()
  } catch (error) { showToast(error.message); await refreshStatus().catch(() => {}) }
}

function openSection(sectionId, title) {
  document.querySelectorAll('.section-view').forEach((section) => { section.hidden = section.id !== sectionId })
  document.querySelectorAll('.nav-item').forEach((item) => item.classList.toggle('active', item.dataset.section === sectionId))
  $('#pageTitle').textContent = title
  const subtitles = { 设备: '管理登录账号、音箱和服务器地址', 播放: '搜索内容、管理当前曲目和本地音频', 语音: '用一句话搜索并控制播放', 定时: '安排播放规则和查看执行记录', 工具箱: '检查连接、查看接口状态和维护本地数据' }
  $('#pageSubtitle').textContent = subtitles[title] || ''
}

document.querySelectorAll('.nav-item').forEach((item) => item.addEventListener('click', () => openSection(item.dataset.section, item.dataset.title)))
$('#saveSettings').addEventListener('click', saveBaseUrl)
$('#refreshStatus').addEventListener('click', () => refreshStatus().catch((error) => showToast(error.message)))
$('#toolRefresh').addEventListener('click', () => refreshStatus().then(() => showToast('连接状态已刷新')).catch((error) => showToast(error.message)))
$('#toolSettings').addEventListener('click', () => openSection('deviceSection', '设备'))
$('#searchForm').addEventListener('submit', async (event) => { event.preventDefault(); const query = $('#searchInput').value.trim(); if (!query) return; try { renderResults(await requestJson('/api/search', { method: 'POST', body: JSON.stringify({ query }) })) } catch (error) { showToast(error.message) } })
$('#resultsList').addEventListener('click', async (event) => {
  const button = event.target.closest('button')
  if (!button) return
  const title = decodeURIComponent(button.dataset.title || '')
  if (button.dataset.playLocal) await handlePlay(title, decodeURIComponent(button.dataset.playLocal))
  if (button.dataset.playUrl) await handlePlay(title, decodeURIComponent(button.dataset.playUrl))
  if (button.dataset.blacklist) { const result = await requestJson('/api/blacklist', { method: 'POST', body: JSON.stringify({ id: decodeURIComponent(button.dataset.blacklist), title }) }); if (result.ok) { button.closest('.result-item').remove(); showToast('已从结果中跳过') } }
})
$('#stopButton').addEventListener('click', async () => { try { const result = await requestJson('/api/stop', { method: 'POST' }); showToast(result.message); await refreshStatus() } catch (error) { showToast(error.message) } })
$('#nextButton').addEventListener('click', async () => { try { const result = await requestJson('/api/next', { method: 'POST' }); showToast(result.message || '队列为空'); await refreshStatus() } catch (error) { showToast(error.message) } })
$('#commandForm').addEventListener('submit', async (event) => {
  event.preventDefault()
  const text = $('#commandInput').value.trim()
  if (!text) return
  try {
    const data = await requestJson('/api/command', { method: 'POST', body: JSON.stringify({ text }) })
    if (data.parsed?.intent === 'play' && data.suggested) { await handlePlay(data.suggested.title, data.suggested.url || data.suggested.webpage_url); renderResults(data.search || {}) } else if (data.action) showToast(data.action.message); else showToast(data.message)
  } catch (error) { showToast(error.message) }
})
document.querySelectorAll('[data-command]').forEach((button) => button.addEventListener('click', () => { $('#commandInput').value = button.dataset.command; $('#commandForm').requestSubmit() }))

$('#openLogin').addEventListener('click', () => $('#loginDialog').showModal())
$('#closeLogin').addEventListener('click', () => $('#loginDialog').close())
$('#createQrInline').addEventListener('click', () => { $('#loginDialog').showModal(); $('#createQr').click() })
$('#createQr').addEventListener('click', async () => {
  const button = $('#createQr')
  button.disabled = true
  button.textContent = '正在生成…'
  try {
    const data = await requestJson('/api/auth/qr', { method: 'POST' })
    $('#qrFrame').innerHTML = data.qr_image ? `<img src="${data.qr_image}" alt="小米账号登录二维码" />` : '<div class="qr-placeholder">二维码生成失败</div>'
    $('#loginUrl').href = data.login_url
    $('#qrMessage').textContent = data.message
    $('#qrInline').classList.add('show')
    $('#qrInline').innerHTML = data.qr_image ? `<img src="${data.qr_image}" alt="小米账号登录二维码" />` : '<span>二维码生成失败</span>'
    $('#qrInlineMessage').textContent = data.message
    if (data.status === 'waiting') {
      const poll = async () => {
        try {
          const status = await requestJson(`/api/auth/qr/${data.session_id}`)
          $('#qrMessage').textContent = status.message || '等待扫码确认'
          $('#qrInlineMessage').textContent = status.message || '等待扫码确认'
          if (status.status === 'waiting') window.setTimeout(poll, 3000)
          else if (status.status === 'connected') { showToast(status.message); $('#loginDialog').close(); button.disabled = false; button.textContent = '重新生成二维码'; await refreshStatus() }
          else { button.disabled = false; button.textContent = '重新生成二维码' }
        } catch (error) { $('#qrMessage').textContent = error.message; button.disabled = false; button.textContent = '重新生成二维码' }
      }
      window.setTimeout(poll, 1000)
    } else { button.disabled = false; button.textContent = '重新生成二维码' }
  } catch (error) { showToast(error.message); button.disabled = false; button.textContent = '生成二维码' }
})

loadBaseUrl().catch(() => {})
refreshStatus().catch(() => {})
