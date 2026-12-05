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
