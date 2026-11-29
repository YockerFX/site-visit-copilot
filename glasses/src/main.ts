import './styles.css'
import { formatSteps } from './data'
import { CyberDailyHud, type HudSnapshot } from './hud'

const hud = new CyberDailyHud()
let activeTab: 'HOME' | 'RC' = 'HOME'

function setText(id: string, value: string): void {
  const el = document.getElementById(id)
  if (el) el.textContent = value
}

function setTab(tab: 'HOME' | 'RC'): void {
  activeTab = tab
  document.getElementById('tab-home')?.classList.toggle('active', tab === 'HOME')
  document.getElementById('tab-rc')?.classList.toggle('active', tab === 'RC')
  document.getElementById('panel-home')?.classList.toggle('hidden', tab !== 'HOME')
  document.getElementById('panel-rc')?.classList.toggle('hidden', tab !== 'RC')
}

function renderCompanion(snap: HudSnapshot): void {
  setText('time-readout', snap.timeStr)
  setText('date-readout', `${snap.dateStr} · ${snap.data.weather.city}`)
  setText('weather-readout', `${snap.data.weather.tempC}° ${snap.data.weather.label}`)
  setText('steps-readout', `${formatSteps(snap.data.steps)} / ${formatSteps(snap.data.stepGoal)}`)
  setText('mode-readout', snap.mode)
  setText('widget-readout', snap.topRight)
  setText('page-readout', snap.page === 'HOME' ? 'PAGE 1 · HUD' : 'PAGE 2 · /rc')

  const badge = document.getElementById('link-badge')
  if (badge) {
    badge.textContent = snap.connected ? 'G2 LIVE' : 'PREVIEW'
    badge.dataset.state = snap.connected ? 'on' : 'off'
  }

  // Calendar events
  const list = document.getElementById('event-list')
  if (list) {
    list.replaceChildren()
    snap.data.events.forEach((ev, idx) => {
      const li = document.createElement('li')
      li.className = idx === snap.selectedIndex ? 'event-row active' : 'event-row'

      const info = document.createElement('span')
      info.textContent = `${ev.time}  ${ev.title}`

      const del = document.createElement('button')
      del.type = 'button'
      del.className = 'icon-btn'
      del.textContent = '×'
      del.addEventListener('click', (e) => {
        e.stopPropagation()
        hud.removeEvent(ev.id)
      })

      li.addEventListener('click', () => {
        const delta = idx - snap.selectedIndex
        if (delta !== 0) hud.scrollEvents(delta)
      })

      li.append(info, del)
      list.append(li)
    })
  }

  // Page 2: /rc Orchestrator panel
  setText('rc-state-badge', snap.rc.statusLabel)
  setText(
    'rc-active-title',
    snap.rc.activeSession ? snap.rc.activeSession.title : 'No orchestrator connected',
  )

  const urlInput = document.getElementById('rc-url') as HTMLInputElement | null
  if (urlInput && document.activeElement !== urlInput && !urlInput.value) {
    urlInput.value = snap.rc.config.url
  }
  const tokenInput = document.getElementById('rc-token') as HTMLInputElement | null
  if (tokenInput && document.activeElement !== tokenInput && !tokenInput.value && snap.rc.config.token) {
    tokenInput.value = snap.rc.config.token
  }
  const filterInput = document.getElementById('rc-filter') as HTMLInputElement | null
  if (filterInput && document.activeElement !== filterInput && !filterInput.value) {
    filterInput.value = snap.rc.config.orchestratorFilter
  }

  const promptBox = document.getElementById('rc-prompt-box')
  if (promptBox) {
    if (snap.rc.pendingPrompt) {
      promptBox.classList.remove('hidden')
      setText('rc-prompt-title', `ALLOW? ${snap.rc.pendingPrompt.title}`)
      setText('rc-prompt-detail', snap.rc.pendingPrompt.detail)
    } else {
      promptBox.classList.add('hidden')
    }
  }

  const sessionsEl = document.getElementById('rc-sessions')
  if (sessionsEl) {
    sessionsEl.replaceChildren()
    if (snap.rc.sessions.length === 0) {
      const empty = document.createElement('li')
      empty.className = 'muted'
      empty.textContent = 'No active /rc sessions found.'
      sessionsEl.append(empty)
    } else {
      snap.rc.sessions.forEach((s) => {
        const li = document.createElement('li')
        const isActive = snap.rc.activeSession?.id === s.id
        li.className = isActive ? 'event-row active' : 'event-row'

        const name = document.createElement('span')
        name.textContent = `${s.title} (${s.workerStatus})`

        const pinBtn = document.createElement('button')
        pinBtn.type = 'button'
        pinBtn.className = 'mini-btn'
        pinBtn.textContent = isActive ? 'PINNED' : 'USE'
        pinBtn.addEventListener('click', () => {
          void hud.pinOrchestratorSession(s.id)
        })

        li.append(name, pinBtn)
        sessionsEl.append(li)
      })
    }
  }

  const logEl = document.getElementById('rc-log')
  if (logEl) {
    if (snap.rc.lines.length === 0) {
      logEl.textContent = 'Waiting for /rc orchestrator output...'
    } else {
      logEl.textContent = snap.rc.lines
        .map((l) => (l.prefix ? `${l.prefix} ${l.text}` : l.text))
        .join('\n')
      logEl.scrollTop = logEl.scrollHeight
    }
  }

  if (snap.page !== activeTab && snap.connected) {
    setTab(snap.page)
  }
}

function wireControls(): void {
  document.getElementById('tab-home')?.addEventListener('click', () => {
    setTab('HOME')
    void hud.setPage('HOME')
  })
  document.getElementById('tab-rc')?.addEventListener('click', () => {
    setTab('RC')
    void hud.setPage('RC')
  })

  document.getElementById('btn-mode')?.addEventListener('click', () => hud.toggleMode())
  document.getElementById('btn-widget')?.addEventListener('click', () => hud.cycleTopRightWidget())
  document.getElementById('btn-steps-plus')?.addEventListener('click', () => hud.adjustSteps(500))
  document.getElementById('btn-steps-minus')?.addEventListener('click', () => hud.adjustSteps(-500))
  document.getElementById('btn-weather')?.addEventListener('click', () => {
    void hud.refreshWeather()
  })

  const form = document.getElementById('add-event-form') as HTMLFormElement | null
  form?.addEventListener('submit', (e) => {
    e.preventDefault()
    const timeInput = document.getElementById('ev-time') as HTMLInputElement | null
    const titleInput = document.getElementById('ev-title') as HTMLInputElement | null
    if (!titleInput || !titleInput.value.trim()) return
    hud.addEvent(timeInput?.value || '12:00', titleInput.value)
    titleInput.value = ''
  })

  const rcConnectForm = document.getElementById('rc-connect-form') as HTMLFormElement | null
  rcConnectForm?.addEventListener('submit', (e) => {
    e.preventDefault()
    const urlInput = document.getElementById('rc-url') as HTMLInputElement | null
    const tokenInput = document.getElementById('rc-token') as HTMLInputElement | null
    const filterInput = document.getElementById('rc-filter') as HTMLInputElement | null
    hud.updateRcConfig({
      url: urlInput?.value.trim() || 'http://127.0.0.1:8790',
      token: tokenInput?.value.trim() || '',
      orchestratorFilter: filterInput?.value.trim() || 'orchestrator',
    })
    void hud.connectRc()
  })

  const rcSendForm = document.getElementById('rc-send-form') as HTMLFormElement | null
  rcSendForm?.addEventListener('submit', (e) => {
    e.preventDefault()
    const msgInput = document.getElementById('rc-msg') as HTMLInputElement | null
    if (!msgInput || !msgInput.value.trim()) return
    const text = msgInput.value
    msgInput.value = ''
    void hud.sendRcPrompt(text)
  })

  document.getElementById('btn-rc-allow')?.addEventListener('click', () => {
    void hud.answerRcPrompt('allow')
  })
  document.getElementById('btn-rc-deny')?.addEventListener('click', () => {
    void hud.answerRcPrompt('deny')
  })
  document.getElementById('btn-rc-interrupt')?.addEventListener('click', () => {
    void hud.interruptRc()
  })
}

wireControls()
hud.subscribe(renderCompanion)
void hud.start()
