import {
  AppLocationAccuracy,
  CreateStartUpPageContainer,
  ImageContainerProperty,
  ImageRawDataUpdate,
  MenuContainerProperty,
  MenuItemProperty,
  OsEventTypeList,
  RebuildPageContainer,
  StartUpPageCreateResult,
  TextContainerProperty,
  TextContainerUpgrade,
  waitForEvenAppBridge,
  type EvenAppBridge,
  type EvenHubEvent,
} from '@evenrealities/even_hub_sdk'
import {
  fetchOpenMeteoWeather,
  formatDateHeader,
  formatSteps,
  formatTime24,
  loadPersistedData,
  savePersistedData,
  type DailyHudData,
  type HudViewMode,
  type TopRightWidget,
} from './data'
import {
  renderBottomCorner,
  renderCornerTick,
  renderTopLeftClock,
  renderTopRightCorner,
} from './graphics'
import {
  eventToLogLines,
  loadRcConfig,
  pickOrchestratorSession,
  RcBridgeClient,
  saveRcConfig,
  type RcActiveSession,
  type RcBridgeConfig,
  type RcEvent,
  type RcLogLine,
  type RcPendingPrompt,
} from './rc'

export type HudPage = 'HOME' | 'RC'

export interface RcStateSnapshot {
  config: RcBridgeConfig
  state: 'offline' | 'connecting' | 'live' | 'error'
  statusLabel: string
  sessions: RcActiveSession[]
  activeSession: RcActiveSession | null
  lines: RcLogLine[]
  pendingPrompt: RcPendingPrompt | null
  scrollOffset: number
}

export interface HudSnapshot {
  connected: boolean
  page: HudPage
  mode: HudViewMode
  topRight: TopRightWidget
  selectedIndex: number
  timeStr: string
  dateStr: string
  data: DailyHudData
  statusText: string
  rc: RcStateSnapshot
}

type SnapshotListener = (snap: HudSnapshot) => void

// Home page menu IDs
const MENU_GO_RC = 1
const MENU_TOGGLE_MINIMAL = 2
const MENU_CYCLE_CORNER = 3
const MENU_REFRESH_WEATHER = 4
const MENU_ADD_STEPS = 5

// RC page menu IDs
const MENU_GO_HOME = 10
const MENU_RC_ALLOW = 11
const MENU_RC_DENY = 12
const MENU_RC_INTERRUPT = 13
const MENU_RC_RECONNECT = 14

const TOP_RIGHT_CYCLE: TopRightWidget[] = ['BOTH', 'WEATHER', 'STEPS']
const MAX_TERMINAL_LINES = 80
const VISIBLE_TERMINAL_LINES = 7
const MAX_CHARS_PER_LINE = 46

function wrapForGlasses(lines: RcLogLine[]): string[] {
  const out: string[] = []
  for (const item of lines) {
    const raw = (item.prefix ? `${item.prefix} ${item.text}` : item.text).replace(/\r/g, '')
    for (const para of raw.split('\n')) {
      const clean = para.trimEnd()
      if (!clean) continue
      let rest = clean
      while (rest.length > MAX_CHARS_PER_LINE) {
        let splitAt = rest.lastIndexOf(' ', MAX_CHARS_PER_LINE)
        if (splitAt < 18) splitAt = MAX_CHARS_PER_LINE
        out.push(rest.slice(0, splitAt).trimEnd())
        rest = rest.slice(splitAt).trimStart()
      }
      if (rest) out.push(rest)
    }
  }
  return out
}

export class CyberDailyHud {
  private bridge: EvenAppBridge | null = null
  private data: DailyHudData = loadPersistedData()
  private page: HudPage = 'HOME'
  private mode: HudViewMode = 'FULL'
  private topRight: TopRightWidget = 'BOTH'
  private selectedIndex = 0
  private connected = false
  private statusText = 'Connecting...'
  private listeners = new Set<SnapshotListener>()
  private imageQueue: Promise<void> = Promise.resolve()
  private clockTimer: number | null = null
  private lastMinuteKey = ''
  private hasMountedStartUp = false

  // Page 2: /rc Orchestrator Terminal state
  private rcConfig: RcBridgeConfig = loadRcConfig()
  private rcState: 'offline' | 'connecting' | 'live' | 'error' = 'offline'
  private rcStatusLabel = 'OFFLINE'
  private rcSessions: RcActiveSession[] = []
  private rcActiveSession: RcActiveSession | null = null
  private rcLines: RcLogLine[] = []
  private rcPendingPrompt: RcPendingPrompt | null = null
  private rcScrollOffset = 0 // 0 = pinned to live bottom tail
  private rcLastSeq = 0
  private rcCloseStream: (() => void) | null = null

  public subscribe(listener: SnapshotListener): () => void {
    this.listeners.add(listener)
    listener(this.getSnapshot())
    return () => this.listeners.delete(listener)
  }

  public getSnapshot(): HudSnapshot {
    const now = new Date()
    const { hh, mm } = formatTime24(now)
    return {
      connected: this.connected,
      page: this.page,
      mode: this.mode,
      topRight: this.topRight,
      selectedIndex: this.selectedIndex,
      timeStr: `${hh}:${mm}`,
      dateStr: formatDateHeader(now),
      data: {
        ...this.data,
        events: this.data.events.map((e) => ({ ...e })),
        weather: { ...this.data.weather },
      },
      statusText: this.statusText,
      rc: {
        config: { ...this.rcConfig },
        state: this.rcState,
        statusLabel: this.rcStatusLabel,
        sessions: this.rcSessions.map((s) => ({ ...s })),
        activeSession: this.rcActiveSession ? { ...this.rcActiveSession } : null,
        lines: this.rcLines.slice(-40),
        pendingPrompt: this.rcPendingPrompt ? { ...this.rcPendingPrompt } : null,
        scrollOffset: this.rcScrollOffset,
      },
    }
  }

  private emit(): void {
    const snap = this.getSnapshot()
    this.listeners.forEach((fn) => fn(snap))
  }

  private enqueueImage(task: () => Promise<void>): void {
    this.imageQueue = this.imageQueue.then(task).catch((err: unknown) => {
      console.warn('[HUD] image send skipped:', err)
    })
  }

  public async start(): Promise<void> {
    this.statusText = 'Connecting...'
    this.emit()

    try {
      this.bridge = await waitForEvenAppBridge()
      this.connected = true
      this.statusText = 'Connected'
      this.emit()

      await this.mountHomePage(true)
      this.registerEvents()
      void this.refreshWeather()
      if (this.rcConfig.token) {
        void this.connectRc()
      }

      this.clockTimer = window.setInterval(() => {
        void this.onClockTick()
      }, 15000)
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err)
      this.connected = false
      this.statusText = `Preview (${msg})`
      this.emit()
      void this.refreshWeather()
      if (this.rcConfig.token) {
        void this.connectRc()
      }
    }
  }

  public destroy(): void {
    if (this.clockTimer !== null) {
      window.clearInterval(this.clockTimer)
      this.clockTimer = null
    }
    this.closeRcStream()
  }

  // ---------------------------------------------------------------------------
  // Page Switching (HOME <-> RC)
  // ---------------------------------------------------------------------------

  public async setPage(next: HudPage): Promise<void> {
    if (this.page === next) return
    this.page = next
    this.emit()

    if (next === 'RC' && this.rcState === 'offline') {
      void this.connectRc()
    }

    if (!this.bridge || !this.hasMountedStartUp) return
    if (next === 'HOME') {
      await this.mountHomePage(false)
    } else {
      await this.mountRcPage()
    }
  }

  private async mountHomePage(isStartup: boolean): Promise<void> {
    if (!this.bridge) return

    const imageObject = [
      new ImageContainerProperty({
        containerID: 1,
        containerName: 'c-tl',
        xPosition: 0,
        yPosition: 0,
        width: 168,
        height: 50,
        zOrderIndex: 1,
      }),
      new ImageContainerProperty({
        containerID: 2,
        containerName: 'c-tr',
        xPosition: 392,
        yPosition: 0,
        width: 184,
        height: 36,
        zOrderIndex: 2,
      }),
      new ImageContainerProperty({
        containerID: 3,
        containerName: 'c-bl',
        xPosition: 0,
        yPosition: 264,
        width: 24,
        height: 24,
        zOrderIndex: 3,
      }),
      new ImageContainerProperty({
        containerID: 4,
        containerName: 'c-br',
        xPosition: 552,
        yPosition: 264,
        width: 24,
        height: 24,
        zOrderIndex: 4,
      }),
    ]

    const textObject = [
      new TextContainerProperty({
        containerID: 5,
        containerName: 't-date',
        xPosition: 14,
        yPosition: 50,
        width: 200,
        height: 28,
        zOrderIndex: 10,
        content: formatDateHeader(new Date()),
        textColor: 2,
        isEventCapture: 0,
      }),
      new TextContainerProperty({
        containerID: 6,
        containerName: 't-weather',
        xPosition: 422,
        yPosition: 7,
        width: 140,
        height: 28,
        zOrderIndex: 11,
        content: this.formatTopRightText(),
        textColor: 3,
        isEventCapture: 0,
      }),
      new TextContainerProperty({
        containerID: 7,
        containerName: 't-ev1',
        xPosition: 14,
        yPosition: 222,
        width: 380,
        height: 28,
        zOrderIndex: 12,
        content: this.formatPrimaryEvent(),
        textColor: 4,
        isEventCapture: 1,
      }),
      new TextContainerProperty({
        containerID: 8,
        containerName: 't-ev2',
        xPosition: 14,
        yPosition: 252,
        width: 380,
        height: 28,
        zOrderIndex: 13,
        content: this.formatSecondaryEvent() || ' ',
        textColor: 2,
        isEventCapture: 0,
      }),
      new TextContainerProperty({
        containerID: 9,
        containerName: 't-steps',
        xPosition: 410,
        yPosition: 252,
        width: 152,
        height: 28,
        zOrderIndex: 14,
        content: this.formatBottomRightText() || ' ',
        textColor: 2,
        isEventCapture: 0,
      }),
    ]

    const menuObject = new MenuContainerProperty({
      menuItems: [
        new MenuItemProperty({ itemID: MENU_GO_RC, itemName: 'Orchestrator /rc' }),
        new MenuItemProperty({ itemID: MENU_TOGGLE_MINIMAL, itemName: 'Minimal / Full' }),
        new MenuItemProperty({ itemID: MENU_CYCLE_CORNER, itemName: 'Weather / Steps' }),
        new MenuItemProperty({ itemID: MENU_REFRESH_WEATHER, itemName: 'Refresh Weather' }),
        new MenuItemProperty({ itemID: MENU_ADD_STEPS, itemName: '+500 Steps' }),
      ],
    })

    if (isStartup) {
      const res = await this.bridge.createStartUpPageContainer(
        new CreateStartUpPageContainer({
          containerTotalNum: 9,
          imageObject,
          textObject,
          menuObject,
        }),
      )
      if (res !== StartUpPageCreateResult.success) {
        this.statusText = `HUD err: ${String(res)}`
        this.emit()
        return
      }
      this.hasMountedStartUp = true
    } else {
      await this.bridge.rebuildPageContainer(
        new RebuildPageContainer({
          containerTotalNum: 9,
          imageObject,
          textObject,
          menuObject,
        }),
      )
    }

    this.statusText = 'Live'
    this.emit()
    await this.pushHomeCorners()
  }

  private async mountRcPage(): Promise<void> {
    if (!this.bridge) return

    const imageObject = [
      new ImageContainerProperty({
        containerID: 1,
        containerName: 'rc-tl',
        xPosition: 0,
        yPosition: 0,
        width: 24,
        height: 24,
        zOrderIndex: 1,
      }),
      new ImageContainerProperty({
        containerID: 2,
        containerName: 'rc-tr',
        xPosition: 552,
        yPosition: 0,
        width: 24,
        height: 24,
        zOrderIndex: 2,
      }),
      new ImageContainerProperty({
        containerID: 3,
        containerName: 'rc-bl',
        xPosition: 0,
        yPosition: 264,
        width: 24,
        height: 24,
        zOrderIndex: 3,
      }),
      new ImageContainerProperty({
        containerID: 4,
        containerName: 'rc-br',
        xPosition: 552,
        yPosition: 264,
        width: 24,
        height: 24,
        zOrderIndex: 4,
      }),
    ]

    const textObject = [
      new TextContainerProperty({
        containerID: 5,
        containerName: 'rc-title',
        xPosition: 16,
        yPosition: 6,
        width: 368,
        height: 28,
        zOrderIndex: 10,
        content: this.formatRcHeaderLeft(),
        textColor: 2,
        isEventCapture: 0,
      }),
      new TextContainerProperty({
        containerID: 6,
        containerName: 'rc-status',
        xPosition: 392,
        yPosition: 6,
        width: 168,
        height: 28,
        zOrderIndex: 11,
        content: this.formatRcHeaderRight(),
        textColor: this.rcPendingPrompt ? 4 : 3,
        isEventCapture: 0,
      }),
      new TextContainerProperty({
        containerID: 7,
        containerName: 'rc-body',
        xPosition: 16,
        yPosition: 38,
        width: 544,
        height: 212,
        zOrderIndex: 12,
        content: this.formatRcBody(),
        textColor: 4,
        isEventCapture: 1,
      }),
      new TextContainerProperty({
        containerID: 8,
        containerName: 'rc-foot',
        xPosition: 16,
        yPosition: 254,
        width: 544,
        height: 28,
        zOrderIndex: 13,
        content: this.formatRcFooter(),
        textColor: 2,
        isEventCapture: 0,
      }),
    ]

    const menuObject = new MenuContainerProperty({
      menuItems: [
        new MenuItemProperty({ itemID: MENU_GO_HOME, itemName: 'Home HUD' }),
        new MenuItemProperty({ itemID: MENU_RC_ALLOW, itemName: 'Allow Prompt' }),
        new MenuItemProperty({ itemID: MENU_RC_DENY, itemName: 'Deny Prompt' }),
        new MenuItemProperty({ itemID: MENU_RC_INTERRUPT, itemName: 'Interrupt Turn' }),
        new MenuItemProperty({ itemID: MENU_RC_RECONNECT, itemName: 'Reconnect /rc' }),
      ],
    })

    await this.bridge.rebuildPageContainer(
      new RebuildPageContainer({
        containerTotalNum: 8,
        imageObject,
        textObject,
        menuObject,
      }),
    )

    await this.pushRcCorners()
  }

  // ---------------------------------------------------------------------------
  // Event Handling
  // ---------------------------------------------------------------------------

  private registerEvents(): void {
    if (!this.bridge) return

    this.bridge.onEvenHubEvent((event: EvenHubEvent) => {
      if (event.menuItemClickEvent?.itemID) {
        void this.handleMenu(event.menuItemClickEvent.itemID)
        return
      }

      const rawType = event.textEvent?.eventType ?? event.sysEvent?.eventType
      const hasTapPayload = Boolean(event.textEvent || event.sysEvent)
      const isNonTapSys = Boolean(event.sysEvent?.imuData || event.sysEvent?.systemExitReasonCode)
      const eventType =
        rawType !== undefined
          ? rawType
          : hasTapPayload && !isNonTapSys
            ? OsEventTypeList.CLICK_EVENT
            : undefined

      if (eventType === undefined) return

      if (this.page === 'HOME') {
        this.handleHomeGesture(eventType)
      } else {
        this.handleRcGesture(eventType)
      }
    })
  }

  private handleHomeGesture(eventType: OsEventTypeList): void {
    switch (eventType) {
      case OsEventTypeList.SCROLL_TOP_EVENT:
        this.scrollEvents(-1)
        break
      case OsEventTypeList.SCROLL_BOTTOM_EVENT:
        this.scrollEvents(1)
        break
      case OsEventTypeList.CLICK_EVENT:
        this.toggleMode()
        break
      case OsEventTypeList.DOUBLE_CLICK_EVENT:
        void this.setPage('RC')
        break
      default:
        break
    }
  }

  private handleRcGesture(eventType: OsEventTypeList): void {
    switch (eventType) {
      case OsEventTypeList.SCROLL_TOP_EVENT:
        this.scrollRcLog(3)
        break
      case OsEventTypeList.SCROLL_BOTTOM_EVENT:
        this.scrollRcLog(-3)
        break
      case OsEventTypeList.CLICK_EVENT:
        if (this.rcPendingPrompt) {
          void this.answerRcPrompt('allow')
        } else if (this.rcScrollOffset > 0) {
          this.rcScrollOffset = 0
          this.emit()
          void this.refreshRcText()
        } else {
          void this.connectRc()
        }
        break
      case OsEventTypeList.LONG_PRESS_EVENT:
        if (this.rcPendingPrompt) {
          void this.answerRcPrompt('deny')
        } else {
          void this.interruptRc()
        }
        break
      case OsEventTypeList.DOUBLE_CLICK_EVENT:
        void this.setPage('HOME')
        break
      default:
        break
    }
  }

  private async handleMenu(itemId: number): Promise<void> {
    switch (itemId) {
      case MENU_GO_RC:
        await this.setPage('RC')
        break
      case MENU_GO_HOME:
        await this.setPage('HOME')
        break
      case MENU_TOGGLE_MINIMAL:
        this.toggleMode()
        break
      case MENU_CYCLE_CORNER:
        this.cycleTopRightWidget()
        break
      case MENU_REFRESH_WEATHER:
        await this.refreshWeather()
        break
      case MENU_ADD_STEPS:
        this.adjustSteps(500)
        break
      case MENU_RC_ALLOW:
        await this.answerRcPrompt('allow')
        break
      case MENU_RC_DENY:
        await this.answerRcPrompt('deny')
        break
      case MENU_RC_INTERRUPT:
        await this.interruptRc()
        break
      case MENU_RC_RECONNECT:
        await this.connectRc()
        break
      default:
        break
    }
  }

  // ---------------------------------------------------------------------------
  // Page 1 (HOME) Actions & Rendering
  // ---------------------------------------------------------------------------

  public scrollEvents(delta: number): void {
    const count = this.data.events.length
    if (count === 0) return
    this.selectedIndex = (this.selectedIndex + delta + count) % count
    this.emit()
    if (this.page === 'HOME') {
      void this.refreshEventsText()
    }
  }

  public toggleMode(): void {
    this.mode = this.mode === 'FULL' ? 'STEALTH' : 'FULL'
    this.emit()
    if (this.page === 'HOME') {
      void this.refreshHomeText()
    }
  }

  public cycleTopRightWidget(): void {
    const idx = TOP_RIGHT_CYCLE.indexOf(this.topRight)
    this.topRight = TOP_RIGHT_CYCLE[(idx + 1) % TOP_RIGHT_CYCLE.length] ?? 'BOTH'
    this.emit()
    if (this.page === 'HOME') {
      void this.refreshWeatherAndSteps()
    }
  }

  public adjustSteps(delta: number): void {
    this.data.steps = Math.max(0, this.data.steps + delta)
    savePersistedData(this.data)
    this.emit()
    if (this.page === 'HOME') {
      void this.refreshWeatherAndSteps()
    }
  }

  public addEvent(time: string, title: string, dayTag = 'TODAY'): void {
    const cleanTitle = title.trim()
    const cleanTime = time.trim() || '12:00'
    if (!cleanTitle) return
    this.data.events.push({
      id: `ev-${Date.now()}`,
      time: cleanTime,
      title: cleanTitle,
      dayTag,
    })
    savePersistedData(this.data)
    this.emit()
    if (this.page === 'HOME') {
      void this.refreshEventsText()
    }
  }

  public removeEvent(id: string): void {
    this.data.events = this.data.events.filter((e) => e.id !== id)
    if (this.selectedIndex >= this.data.events.length) {
      this.selectedIndex = Math.max(0, this.data.events.length - 1)
    }
    savePersistedData(this.data)
    this.emit()
    if (this.page === 'HOME') {
      void this.refreshEventsText()
    }
  }

  public async refreshWeather(customLat?: number, customLon?: number, customCity?: string): Promise<void> {
    let lat = customLat ?? 52.52
    let lon = customLon ?? 13.405
    let city = customCity ?? this.data.weather.city ?? 'Berlin'

    if (customLat === undefined && this.bridge) {
      try {
        const loc = await this.bridge.getAppLocation({
          accuracy: AppLocationAccuracy.Low,
          timeoutMs: 3000,
        })
        if (loc) {
          lat = loc.latitude
          lon = loc.longitude
          city = 'Local'
        }
      } catch {
        // Default to Berlin if location permission isn't granted
      }
    }

    const liveWeather = await fetchOpenMeteoWeather(lat, lon, city)
    if (liveWeather) {
      this.data.weather = liveWeather
      savePersistedData(this.data)
      this.emit()
      if (this.page === 'HOME') {
        void this.refreshWeatherAndSteps()
      }
    }
  }

  private async onClockTick(): Promise<void> {
    const now = new Date()
    const { hh, mm } = formatTime24(now)
    const minuteKey = `${hh}:${mm}`
    if (minuteKey === this.lastMinuteKey) return

    this.lastMinuteKey = minuteKey
    this.emit()

    if (!this.bridge || this.page !== 'HOME') return

    this.enqueueImage(async () => {
      if (!this.bridge || this.page !== 'HOME') return
      const clockBytes = await renderTopLeftClock(hh, mm)
      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 1, containerName: 'c-tl', imageData: clockBytes }),
      )
    })

    await this.upgradeText(5, 't-date', formatDateHeader(now), 2)
  }

  private formatTopRightText(): string {
    if (this.topRight === 'STEPS') {
      return `${formatSteps(this.data.steps)} steps`
    }
    return `${this.data.weather.tempC}°  ${this.data.weather.label}`
  }

  private formatBottomRightText(): string {
    if (this.mode === 'STEALTH') return ''
    if (this.topRight === 'WEATHER') return ''
    if (this.topRight === 'STEPS') {
      return `${this.data.weather.tempC}°  ${this.data.weather.label}`
    }
    return `${formatSteps(this.data.steps)} steps`
  }

  private formatPrimaryEvent(): string {
    const ev = this.data.events[this.selectedIndex]
    if (!ev) return ''
    return `${ev.time}  ${ev.title}`
  }

  private formatSecondaryEvent(): string {
    if (this.mode === 'STEALTH') return ''
    if (this.data.events.length < 2) return ''
    const nextIdx = (this.selectedIndex + 1) % this.data.events.length
    const ev = this.data.events[nextIdx]
    if (!ev) return ''
    return `${ev.time}  ${ev.title}`
  }

  // ---------------------------------------------------------------------------
  // Page 2 (/rc Orchestrator Terminal) Actions & Rendering
  // ---------------------------------------------------------------------------

  public updateRcConfig(partial: Partial<RcBridgeConfig>): void {
    this.rcConfig = { ...this.rcConfig, ...partial }
    saveRcConfig(this.rcConfig)
    this.emit()
  }

  public async pinOrchestratorSession(sessionId: string): Promise<void> {
    this.updateRcConfig({ pinnedSessionId: sessionId })
    await this.connectRc()
  }

  private closeRcStream(): void {
    if (this.rcCloseStream) {
      this.rcCloseStream()
      this.rcCloseStream = null
    }
  }

  public async connectRc(): Promise<void> {
    this.closeRcStream()
    this.rcState = 'connecting'
    this.rcStatusLabel = 'SYNC...'
    this.emit()
    if (this.page === 'RC') {
      void this.refreshRcText()
    }

    const client = new RcBridgeClient(this.rcConfig.url, this.rcConfig.token)
    try {
      const sessions = await client.listSessions()
      this.rcSessions = sessions

      const orchestrator = pickOrchestratorSession(
        sessions,
        this.rcConfig.pinnedSessionId,
        this.rcConfig.orchestratorFilter,
      )

      if (!orchestrator) {
        this.rcActiveSession = null
        this.rcState = 'offline'
        this.rcStatusLabel = 'NO /rc'
        this.rcLines = []
        this.rcPendingPrompt = null
        this.emit()
        if (this.page === 'RC') void this.refreshRcText()
        return
      }

      this.rcActiveSession = orchestrator
      const history = await client.getHistory(orchestrator.id, 30)
      this.rcLines = []
      this.rcPendingPrompt = null
      this.rcLastSeq = 0
      this.rcScrollOffset = 0

      for (const ev of history) {
        this.ingestRcEvent(ev)
      }

      this.rcState = 'live'
      this.rcStatusLabel = this.computeRcStatusBadge()
      this.emit()
      if (this.page === 'RC') void this.refreshRcText()

      this.rcCloseStream = client.openStream(
        orchestrator.id,
        this.rcLastSeq,
        (ev) => {
          this.ingestRcEvent(ev)
          this.rcStatusLabel = this.computeRcStatusBadge()
          this.emit()
          if (this.page === 'RC') void this.refreshRcText()
        },
        (errMsg) => {
          this.rcState = 'error'
          this.rcStatusLabel = errMsg.slice(0, 14).toUpperCase()
          this.emit()
          if (this.page === 'RC') void this.refreshRcText()
        },
        () => {
          this.rcState = 'live'
          this.rcStatusLabel = this.computeRcStatusBadge()
          this.emit()
          if (this.page === 'RC') void this.refreshRcText()
        },
      )
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err)
      this.rcState = 'error'
      this.rcStatusLabel = msg.includes('401') ? 'BAD TOKEN' : 'OFFLINE'
      this.rcActiveSession = null
      this.emit()
      if (this.page === 'RC') void this.refreshRcText()
    }
  }

  private ingestRcEvent(ev: RcEvent): void {
    if (typeof ev.sequenceNum === 'number' && ev.sequenceNum > this.rcLastSeq) {
      this.rcLastSeq = ev.sequenceNum
    }

    if (ev.settlesPrompt && ev.requestId && this.rcPendingPrompt?.requestId === ev.requestId) {
      this.rcPendingPrompt = null
    }

    if (ev.isBlockingControl && ev.requestId && ev.permissionRequest) {
      const pr = ev.permissionRequest
      this.rcPendingPrompt = {
        requestId: ev.requestId,
        toolUseId: pr.toolUseId ?? ev.toolUseId,
        title: pr.toolName || 'Permission',
        detail: pr.prompt || JSON.stringify(pr.input ?? {}).slice(0, 80),
      }
    }

    const newLines = eventToLogLines(ev)
    if (newLines.length > 0) {
      this.rcLines.push(...newLines)
      if (this.rcLines.length > MAX_TERMINAL_LINES) {
        this.rcLines = this.rcLines.slice(-MAX_TERMINAL_LINES)
      }
    }
  }

  public async sendRcPrompt(text: string): Promise<void> {
    const clean = text.trim()
    if (!clean || !this.rcActiveSession) return
    const client = new RcBridgeClient(this.rcConfig.url, this.rcConfig.token)
    await client.sendMessage(this.rcActiveSession.id, clean)
    this.rcLines.push({ seq: this.rcLastSeq, prefix: '>', text: clean })
    this.rcScrollOffset = 0
    this.emit()
    if (this.page === 'RC') void this.refreshRcText()
  }

  public async answerRcPrompt(decision: 'allow' | 'deny'): Promise<void> {
    if (!this.rcActiveSession || !this.rcPendingPrompt) return
    const prompt = this.rcPendingPrompt
    const client = new RcBridgeClient(this.rcConfig.url, this.rcConfig.token)
    try {
      await client.answerPermission(this.rcActiveSession.id, prompt, decision)
      this.rcPendingPrompt = null
      this.rcLines.push({
        seq: this.rcLastSeq,
        prefix: '·',
        text: `${decision.toUpperCase()}: ${prompt.title}`,
      })
      this.rcStatusLabel = this.computeRcStatusBadge()
      this.emit()
      if (this.page === 'RC') void this.refreshRcText()
    } catch (err: unknown) {
      this.rcStatusLabel = err instanceof Error ? err.message.slice(0, 12) : 'ERR'
      this.emit()
      if (this.page === 'RC') void this.refreshRcText()
    }
  }

  public async interruptRc(): Promise<void> {
    if (!this.rcActiveSession) return
    const client = new RcBridgeClient(this.rcConfig.url, this.rcConfig.token)
    try {
      await client.interrupt(this.rcActiveSession.id)
      this.rcLines.push({ seq: this.rcLastSeq, prefix: '·', text: 'Interrupted' })
      this.emit()
      if (this.page === 'RC') void this.refreshRcText()
    } catch {
      // Ignore if turn already idle
    }
  }

  public scrollRcLog(deltaLines: number): void {
    const wrapped = wrapForGlasses(this.rcLines)
    const maxOffset = Math.max(0, wrapped.length - VISIBLE_TERMINAL_LINES)
    this.rcScrollOffset = Math.max(0, Math.min(maxOffset, this.rcScrollOffset + deltaLines))
    this.emit()
    if (this.page === 'RC') void this.refreshRcText()
  }

  private computeRcStatusBadge(): string {
    if (this.rcPendingPrompt) return 'ALLOW?'
    const ctxPct = this.rcActiveSession?.context?.percent
    const status = this.rcActiveSession?.workerStatus === 'running' ? 'RUN' : 'LIVE'
    return typeof ctxPct === 'number' ? `${status} · ${Math.round(ctxPct)}%` : status
  }

  private formatRcHeaderLeft(): string {
    const title = this.rcActiveSession?.title?.trim() || 'orchestrator'
    return `/rc · ${title.slice(0, 26)}`
  }

  private formatRcHeaderRight(): string {
    return this.rcStatusLabel
  }

  private formatRcBody(): string {
    if (this.rcState === 'connecting') {
      return 'Connecting to /rc bridge...'
    }
    if (!this.rcActiveSession) {
      return [
        'No active /rc orchestrator session',
        '',
        '1. In Claude Code run:  /rc',
        '2. On Mac run:  claude-remote-bridge',
        '3. Paste token in Phone -> /rc tab',
      ].join('\n')
    }

    const wrapped = wrapForGlasses(this.rcLines)
    if (wrapped.length === 0) {
      return `Connected to ${this.rcActiveSession.title}\nWaiting for orchestrator output...`
    }

    const end = Math.max(VISIBLE_TERMINAL_LINES, wrapped.length - this.rcScrollOffset)
    const start = Math.max(0, end - VISIBLE_TERMINAL_LINES)
    return wrapped.slice(start, end).join('\n')
  }

  private formatRcFooter(): string {
    if (this.rcPendingPrompt) {
      return 'tap: allow   hold: deny   2x: home'
    }
    if (this.rcScrollOffset > 0) {
      return `scroll: history (-${this.rcScrollOffset})   tap: live   2x: home`
    }
    return 'scroll: log   tap: sync   2x: home'
  }

  // ---------------------------------------------------------------------------
  // Low-level Container Updates
  // ---------------------------------------------------------------------------

  private async upgradeText(id: number, name: string, content: string, textColor: number): Promise<void> {
    if (!this.bridge) return
    await this.bridge.textContainerUpgrade(
      new TextContainerUpgrade({
        containerID: id,
        containerName: name,
        content: content || ' ',
        textColor,
      }),
    )
  }

  private async refreshEventsText(): Promise<void> {
    await Promise.all([
      this.upgradeText(7, 't-ev1', this.formatPrimaryEvent(), 4),
      this.upgradeText(8, 't-ev2', this.formatSecondaryEvent(), 2),
    ])
  }

  private async refreshWeatherAndSteps(): Promise<void> {
    await Promise.all([
      this.upgradeText(6, 't-weather', this.formatTopRightText(), 3),
      this.upgradeText(9, 't-steps', this.formatBottomRightText(), 2),
    ])
    this.enqueueImage(async () => {
      if (!this.bridge || this.page !== 'HOME') return
      const trBytes = await renderTopRightCorner(
        this.data.weather.condition,
        this.topRight !== 'STEPS',
      )
      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 2, containerName: 'c-tr', imageData: trBytes }),
      )
    })
  }

  private async refreshHomeText(): Promise<void> {
    await Promise.all([
      this.upgradeText(5, 't-date', formatDateHeader(new Date()), 2),
      this.upgradeText(6, 't-weather', this.formatTopRightText(), 3),
      this.upgradeText(7, 't-ev1', this.formatPrimaryEvent(), 4),
      this.upgradeText(8, 't-ev2', this.formatSecondaryEvent(), 2),
      this.upgradeText(9, 't-steps', this.formatBottomRightText(), 2),
    ])
  }

  private async refreshRcText(): Promise<void> {
    if (!this.bridge || this.page !== 'RC') return
    await Promise.all([
      this.upgradeText(5, 'rc-title', this.formatRcHeaderLeft(), 2),
      this.upgradeText(6, 'rc-status', this.formatRcHeaderRight(), this.rcPendingPrompt ? 4 : 3),
      this.upgradeText(7, 'rc-body', this.formatRcBody(), 4),
      this.upgradeText(8, 'rc-foot', this.formatRcFooter(), 2),
    ])
  }

  private async pushHomeCorners(): Promise<void> {
    if (!this.bridge) return
    const now = new Date()
    const { hh, mm } = formatTime24(now)
    this.lastMinuteKey = `${hh}:${mm}`

    this.enqueueImage(async () => {
      if (!this.bridge || this.page !== 'HOME') return
      const [tl, tr, bl, br] = await Promise.all([
        renderTopLeftClock(hh, mm),
        renderTopRightCorner(this.data.weather.condition, this.topRight !== 'STEPS'),
        renderBottomCorner('left'),
        renderBottomCorner('right'),
      ])

      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 1, containerName: 'c-tl', imageData: tl }),
      )
      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 2, containerName: 'c-tr', imageData: tr }),
      )
      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 3, containerName: 'c-bl', imageData: bl }),
      )
      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 4, containerName: 'c-br', imageData: br }),
      )
    })

    await this.imageQueue
  }

  private async pushRcCorners(): Promise<void> {
    if (!this.bridge) return

    this.enqueueImage(async () => {
      if (!this.bridge || this.page !== 'RC') return
      const [tl, tr, bl, br] = await Promise.all([
        renderCornerTick('tl'),
        renderCornerTick('tr'),
        renderCornerTick('bl'),
        renderCornerTick('br'),
      ])

      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 1, containerName: 'rc-tl', imageData: tl }),
      )
      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 2, containerName: 'rc-tr', imageData: tr }),
      )
      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 3, containerName: 'rc-bl', imageData: bl }),
      )
      await this.bridge.updateImageRawData(
        new ImageRawDataUpdate({ containerID: 4, containerName: 'rc-br', imageData: br }),
      )
    })

    await this.imageQueue
  }
}
