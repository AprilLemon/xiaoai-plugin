const $ = (selector) => document.querySelector(selector)

function showToast(message) {
  const toast = $('#toast')
  toast.textContent = message
  toast.classList.add('show')
  window.clearTimeout(showToast.timer)
  showToast.timer = window.setTimeout(() => toast.classList.remove('show'), 3200)
}

function setHeroStatus(message) { $('#heroStatus span:last-child').textContent = message }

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
  $('#resultCount').textContent = `${localList.length} 个本地命中 · ${resultList.length} 个 B 站结果`
  const items = [...localList.map((item) => ({ ...item, type: 'local' })), ...resultList.map((item) => ({ ...item, type: 'remote' }))]
  $('#resultsList').innerHTML = items.length ? items.map((item, index) => `<article class="result-item ${item.type}"><span class="result-index">${String(index + 1).padStart(2, '0')}</span><div class="result-main"><strong>${escapeHtml(item.title)}</strong><span>${item.type === 'local' ? '本地缓存 · 可直接播放' : `${escapeHtml(item.uploader || 'Bilibili')} · ${item.duration || '合集内容'}`}</span></div><div class="result-actions">${item.type === 'local' ? `<button class="small-button" data-play-local="${encodeURIComponent(item.url)}" data-title="${encodeURIComponent(item.title)}">播放</button>` : `<button class="small-button" data-play-url="${encodeURIComponent(item.url || item.webpage_url)}" data-title="${encodeURIComponent(item.title)}">下载并播放</button>`}<button class="small-button mute" data-blacklist="${encodeURIComponent(item.id || item.url || item.title)}" data-title="${encodeURIComponent(item.title)}">跳过</button></div></article>`).join('') : '<div class="empty-state"><span class="empty-line"></span><p>没有找到结果，试试更短的关键词</p></div>'
}

function renderLibrary(list) {
  $('#libraryCount').textContent = `${list.length} 首`
  $('#libraryList').innerHTML = list.slice(0, 5).map((item) => `<div class="library-item"><strong>${escapeHtml(item.title)}</strong><span>本地</span></div>`).join('') || '<div class="library-item"><span>下载内容会出现在这里</span></div>'
}

async function refreshStatus() {
  const data = await requestJson('/api/status')
  const speaker = data.speaker
  $('#deviceName').textContent = speaker.device_name
  $('#deviceMeta').textContent = speaker.connected ? '已连接 · Mina 服务' : '扫码登录后选择设备'
  $('#currentTitle').textContent = speaker.current_title
  $('#connectionPill').textContent = speaker.connected ? '音箱已连接' : '等待连接'
  $('#connectionPill').style.color = speaker.connected ? 'var(--green)' : 'var(--muted)'
  $('#lastRefresh').textContent = '刚刚'
  const localResult = await requestJson('/api/search', { method: 'POST', body: JSON.stringify({ query: '__local_only__' }) })
  renderLibrary(localResult.local || [])
}

async function handleSearch(query) {
  if (!query.trim()) return
  setHeroStatus(`正在搜索「${query}」`)
  try { renderResults(await requestJson('/api/search', { method: 'POST', body: JSON.stringify({ query }) })); setHeroStatus('结果已准备好，选择一个内容开始播放') } catch (error) { showToast(error.message); setHeroStatus('搜索没有完成，请稍后再试') }
}

async function handlePlay(title, url) {
  setHeroStatus(`正在把「${title}」发送到音箱`)
  try { const result = await requestJson('/api/play', { method: 'POST', body: JSON.stringify({ title, url }) }); showToast(result.message); if (result.ok) { $('#currentTitle').textContent = title; setHeroStatus('正在播放') } } catch (error) { showToast(error.message) }
}

$('#commandForm').addEventListener('submit', async (event) => { event.preventDefault(); const text = $('#commandInput').value; try { const data = await requestJson('/api/command', { method: 'POST', body: JSON.stringify({ text }) }); if (data.parsed.intent === 'play' && data.suggested) { const item = data.suggested; await handlePlay(item.title, item.url || item.webpage_url); renderResults(data.search) } else if (data.action) showToast(data.action.message); else showToast(data.message) } catch (error) { showToast(error.message) } })
$('#searchForm').addEventListener('submit', (event) => { event.preventDefault(); handleSearch($('#searchInput').value) })
document.querySelectorAll('[data-command]').forEach((button) => button.addEventListener('click', () => { $('#commandInput').value = button.dataset.command; $('#commandForm').requestSubmit() }))
$('#resultsList').addEventListener('click', async (event) => { const button = event.target.closest('button'); if (!button) return; const title = decodeURIComponent(button.dataset.title || ''); if (button.dataset.playLocal) await handlePlay(title, decodeURIComponent(button.dataset.playLocal)); if (button.dataset.playUrl) await handlePlay(title, decodeURIComponent(button.dataset.playUrl)); if (button.dataset.blacklist) { const result = await requestJson('/api/blacklist', { method: 'POST', body: JSON.stringify({ id: decodeURIComponent(button.dataset.blacklist), title }) }); showToast('已跳过，下次搜索会自动过滤'); if (result.ok) button.closest('.result-item').remove() } })
$('#stopButton').addEventListener('click', async () => { const result = await requestJson('/api/stop', { method: 'POST' }); showToast(result.message); $('#currentTitle').textContent = '等待播放' })
$('#nextButton').addEventListener('click', async () => { const result = await requestJson('/api/next', { method: 'POST' }); showToast(result.message || '已切换下一首'); if (result.ok) setHeroStatus('正在下载并播放下一首') })
$('#refreshStatus').addEventListener('click', () => refreshStatus().catch((error) => showToast(error.message)))
$('#openLogin').addEventListener('click', () => $('#loginDialog').showModal())
$('#closeLogin').addEventListener('click', () => $('#loginDialog').close())
$('#openSettings').addEventListener('click', async () => {
  const data = await requestJson('/api/settings')
  $('#publicBaseUrl').value = data.public_base_url
  $('#settingsDialog').showModal()
})
$('#closeSettings').addEventListener('click', () => $('#settingsDialog').close())
$('#settingsForm').addEventListener('submit', async (event) => {
  event.preventDefault()
  try {
    const data = await requestJson('/api/settings', { method: 'PUT', body: JSON.stringify({ public_base_url: $('#publicBaseUrl').value }) })
    showToast('设置已保存')
    $('#publicBaseUrl').value = data.public_base_url
    $('#settingsDialog').close()
  } catch (error) { showToast(error.message) }
})
$('#createQr').addEventListener('click', async () => {
  const data = await requestJson('/api/auth/qr', { method: 'POST' })
  $('#qrFrame').innerHTML = data.qr_image ? `<img src="${data.qr_image}" alt="小米账号登录二维码" />` : '<div class="qr-placeholder">二维码生成失败</div>'
  $('#loginUrl').href = data.login_url
  $('#loginUrl').textContent = '打开小米登录页'
  $('#qrMessage').textContent = data.message
  if (data.status === 'waiting') {
    const poll = async () => {
      try {
        const status = await requestJson(`/api/auth/qr/${data.session_id}`)
        $('#qrMessage').textContent = status.message || '等待扫码确认'
        if (status.status === 'waiting') window.setTimeout(poll, 3000)
        else if (status.status === 'connected') { showToast(status.message); $('#loginDialog').close(); refreshStatus() }
      } catch (error) { $('#qrMessage').textContent = error.message }
    }
    window.setTimeout(poll, 1000)
  }
})
refreshStatus().catch(() => setHeroStatus('服务已启动，等待音箱连接'))
