import dayjs from 'dayjs'
import timezone from 'dayjs/plugin/timezone'
import utc from 'dayjs/plugin/utc'

dayjs.extend(utc)
dayjs.extend(timezone)

/** Business dates are Nairobi dates, whatever the browser's zone. */
export const BUSINESS_TZ = 'Africa/Nairobi'

/** Today's business date as the API wants it: YYYY-MM-DD. */
export function todayISO(): string {
  return dayjs().tz(BUSINESS_TZ).format('YYYY-MM-DD')
}

/** "16 Nov 2026" for an API date (YYYY-MM-DD) or timestamp. */
export function formatDate(value: string): string {
  return value.length === 10 ? dayjs(value).format('D MMM YYYY') : dayjs(value).tz(BUSINESS_TZ).format('D MMM YYYY')
}

/** "November 2026" for a period date. */
export function formatMonth(value: string): string {
  return dayjs(value).format('MMMM YYYY')
}

/** The 1st of next month in Nairobi: the default billing-run period. */
export function nextMonthISO(): string {
  return dayjs(todayISO()).add(1, 'month').startOf('month').format('YYYY-MM-DD')
}

/**
 * A payment date as the API's naive Nairobi timestamp: today at the current Nairobi time,
 * an earlier day at midday (only its Nairobi date matters for the ledger).
 */
export function paidAtFor(date: string): string {
  return date === todayISO() ? `${date}T${dayjs().tz(BUSINESS_TZ).format('HH:mm:ss')}` : `${date}T12:00:00`
}

/** "2 Oct 2026, 23:30" (Nairobi) for an API timestamp. */
export function formatDateTime(value: string): string {
  return dayjs(value).tz(BUSINESS_TZ).format('D MMM YYYY, HH:mm')
}
