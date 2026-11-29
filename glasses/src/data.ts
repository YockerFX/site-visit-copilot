export type WeatherCondition = 'clear' | 'night' | 'cloudy' | 'rain' | 'snow' | 'storm'

export type HudViewMode = 'FULL' | 'STEALTH'

export type TopRightWidget = 'BOTH' | 'WEATHER' | 'STEPS'

export interface CalendarEvent {
  id: string
  time: string
  title: string
  dayTag?: string
}

export interface WeatherState {
  tempC: number
  condition: WeatherCondition
  label: string
  city: string
  live: boolean
}

export interface DailyHudData {
  events: CalendarEvent[]
  steps: number
  stepGoal: number
  weather: WeatherState
}

const STORAGE_KEY = 'cyber_hud_state_v2'

export const DEFAULT_EVENTS: CalendarEvent[] = [
  { id: 'ev-1', time: '21:30', title: 'Dinner @ Mitte', dayTag: 'TODAY' },
  { id: 'ev-2', time: '09:30', title: 'Morning Run', dayTag: 'TMW' },
  { id: 'ev-3', time: '14:00', title: 'Coffee w/ Alex', dayTag: 'TMW' },
]

export const DEFAULT_WEATHER: WeatherState = {
  tempC: 6,
  condition: 'night',
  label: 'Clear',
  city: 'Berlin',
  live: false,
}

export function loadPersistedData(): DailyHudData {
  try {
    const raw = window.localStorage.getItem(STORAGE_KEY)
    if (!raw) {
      return {
        events: DEFAULT_EVENTS.map((e) => ({ ...e })),
        steps: 6840,
        stepGoal: 10000,
        weather: { ...DEFAULT_WEATHER },
      }
    }
    const parsed = JSON.parse(raw) as Partial<DailyHudData>
    return {
      events:
        Array.isArray(parsed.events) && parsed.events.length > 0
          ? parsed.events
          : DEFAULT_EVENTS.map((e) => ({ ...e })),
      steps: typeof parsed.steps === 'number' && Number.isFinite(parsed.steps) ? parsed.steps : 6840,
      stepGoal:
        typeof parsed.stepGoal === 'number' && parsed.stepGoal > 0 ? parsed.stepGoal : 10000,
      weather: parsed.weather ? { ...DEFAULT_WEATHER, ...parsed.weather } : { ...DEFAULT_WEATHER },
    }
  } catch {
    return {
      events: DEFAULT_EVENTS.map((e) => ({ ...e })),
      steps: 6840,
      stepGoal: 10000,
      weather: { ...DEFAULT_WEATHER },
    }
  }
}

export function savePersistedData(data: DailyHudData): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, JSON.stringify(data))
  } catch {
    // Ignore storage quota errors in restricted WebViews
  }
}

export function formatTime24(now: Date): { hh: string; mm: string; ss: number } {
  const hh = String(now.getHours()).padStart(2, '0')
  const mm = String(now.getMinutes()).padStart(2, '0')
  return { hh, mm, ss: now.getSeconds() }
}

export function formatDateHeader(now: Date): string {
  const days = ['So', 'Mo', 'Di', 'Mi', 'Do', 'Fr', 'Sa']
  const months = [
    'Jan',
    'Feb',
    'Mrz',
    'Apr',
    'Mai',
    'Jun',
    'Jul',
    'Aug',
    'Sep',
    'Okt',
    'Nov',
    'Dez',
  ]
  const dayName = days[now.getDay()] ?? 'Sa'
  const dayNum = String(now.getDate()).padStart(2, '0')
  const monthName = months[now.getMonth()] ?? 'Nov'
  return `${dayName}, ${dayNum}. ${monthName}`
}

export function formatSteps(steps: number): string {
  return steps.toLocaleString('en-US')
}

function mapWmoCode(code: number, isDay: boolean): { condition: WeatherCondition; label: string } {
  if (code === 0 || code === 1) {
    return { condition: isDay ? 'clear' : 'night', label: 'Clear' }
  }
  if (code === 2 || code === 3 || code === 45 || code === 48) {
    return { condition: 'cloudy', label: code >= 45 ? 'Fog' : 'Cloudy' }
  }
  if ((code >= 51 && code <= 67) || (code >= 80 && code <= 82)) {
    return { condition: 'rain', label: 'Rain' }
  }
  if ((code >= 71 && code <= 77) || (code >= 85 && code <= 86)) {
    return { condition: 'snow', label: 'Snow' }
  }
  if (code >= 95) {
    return { condition: 'storm', label: 'Storm' }
  }
  return { condition: isDay ? 'clear' : 'night', label: 'Clear' }
}

export async function fetchOpenMeteoWeather(
  lat: number,
  lon: number,
  cityLabel: string,
): Promise<WeatherState | null> {
  const url =
    `https://api.open-meteo.com/v1/forecast` +
    `?latitude=${lat.toFixed(4)}&longitude=${lon.toFixed(4)}` +
    `&current=temperature_2m,weather_code,is_day&timezone=auto`

  try {
    const res = await fetch(url, { method: 'GET' })
    if (!res.ok) return null
    const json = (await res.json()) as {
      current?: { temperature_2m?: number; weather_code?: number; is_day?: number }
    }
    const temp = json.current?.temperature_2m
    const code = json.current?.weather_code
    const isDay = json.current?.is_day === 1
    if (typeof temp !== 'number' || typeof code !== 'number') return null
    const mapped = mapWmoCode(code, isDay)
    return {
      tempC: Math.round(temp),
      condition: mapped.condition,
      label: mapped.label,
      city: cityLabel,
      live: true,
    }
  } catch {
    return null
  }
}
