import dayjs from 'dayjs'
import type { ChargeIn, LineCategory } from '../../api/types'

/** Money as integer cents: exact for 2-decimal strings, no float drift. */
export function toCents(value: string): number {
  const neg = value.trim().startsWith('-')
  const [i = '0', f = ''] = value.trim().replace(/^[-+]/, '').split('.')
  const cents = Number(i || '0') * 100 + Number((f + '00').slice(0, 2))
  return neg ? -cents : cents
}

export function fromCents(cents: number): string {
  const abs = Math.abs(cents)
  return `${cents < 0 ? '-' : ''}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, '0')}`
}

export interface PreviewLine {
  /** Position in the invoice, a stable React key. */
  key: number
  category: LineCategory
  description: string
  amount: string
}

export interface MoveInInput {
  startDate: string // YYYY-MM-DD
  monthlyRent: string
  deposit: string
  charges: ChargeIn[]
  mode: 'prorated' | 'full'
  /** Periods (1st of month) of billing runs already issued. */
  issuedPeriods?: string[]
}

/**
 * Client-side estimate of the move-in invoice, mirroring the backend rule (spec §8.5):
 * deposit, then rent and each recurring charge for the rest of the start month pro-rated by
 * (daysInMonth − startDay + 1) / daysInMonth, rounded to 2dp half-up; the full month when the
 * company charges in full or the tenancy starts on the 1st; plus full lines for every later
 * month whose billing run is already issued.
 */
export function moveInPreview({ startDate, monthlyRent, deposit, charges, mode, issuedPeriods = [] }: MoveInInput) {
  const start = dayjs(startDate)
  const dim = start.daysInMonth()
  const days = dim - start.date() + 1
  const full = mode === 'full' || days === dim
  const label = start.format('MMMM YYYY')
  const suffix = full ? '' : ` (${start.date()}–${dim} ${start.format('MMM')}, ${days}/${dim} days)`
  // half-up on non-negative amounts: floor(x + 0.5) in integer arithmetic
  const part = (cents: number) => (full ? cents : Math.floor((2 * cents * days + dim) / (2 * dim)))

  const lines: PreviewLine[] = []
  const push = (l: Omit<PreviewLine, 'key'>) => lines.push({ ...l, key: lines.length })
  if (toCents(deposit) > 0) push({ category: 'deposit', description: 'Deposit', amount: fromCents(toCents(deposit)) })
  push({ category: 'rent', description: `Rent ${label}${suffix}`, amount: fromCents(part(toCents(monthlyRent))) })
  for (const c of charges) push({ category: c.category, description: `${c.name} ${label}${suffix}`, amount: fromCents(part(toCents(c.amount))) })

  const startMonth = start.startOf('month').format('YYYY-MM-DD')
  for (const period of [...issuedPeriods].filter((p) => p > startMonth).sort()) {
    const note = `${dayjs(period).format('MMMM YYYY')} (billing run already issued)`
    push({ category: 'rent', description: `Rent ${note}`, amount: fromCents(toCents(monthlyRent)) })
    for (const c of charges) push({ category: c.category, description: `${c.name} ${note}`, amount: fromCents(toCents(c.amount)) })
  }
  const total = fromCents(lines.reduce((s, l) => s + toCents(l.amount), 0))
  return { lines, total }
}
