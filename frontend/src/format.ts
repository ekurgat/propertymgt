/** The amount of a 2-decimal money string, grouped, without its sign or "KSh": "19,000.00". */
export function formatMoneyDigits(value: string): string {
  const [intRaw = '0', fracRaw = ''] = value.trim().replace(/^[-+]/, '').split('.')
  const int = (intRaw.replace(/\D/g, '') || '0').replace(/^0+(?=\d)/, '')
  const frac = (fracRaw.replace(/\D/g, '') + '00').slice(0, 2)
  return `${int.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${frac}`
}

/** Format a 2-decimal money string (never via floats) as "KSh 19,000.00". */
export function formatKsh(value: string): string {
  return `${value.trim().startsWith('-') ? '-' : ''}KSh ${formatMoneyDigits(value)}`
}

/** A non-zero amount below zero ("-0.00" is not). */
export function isNegativeMoney(value: string): boolean {
  const v = value.trim()
  return v.startsWith('-') && /[1-9]/.test(v)
}

/** Money as in a financial statement: "19,000.00", a negative in brackets "(19,000.00)". */
export function formatAccounts(value: string): string {
  const digits = formatMoneyDigits(value)
  return isNegativeMoney(value) ? `(${digits})` : digits
}

/** Normalise user input like "19000" or "0.5" to a 2-decimal string, or null if invalid. */
export function toMoneyString(input: string): string | null {
  const s = input.trim().replace(/,/g, '')
  if (!/^\d{1,10}(\.\d{1,2})?$/.test(s)) return null
  const [i, f = ''] = s.split('.')
  return `${i}.${(f + '00').slice(0, 2)}`
}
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

/** Like toMoneyString, but allows a leading minus (credit lines). "-0" normalises to "0.00". */
export function toSignedMoneyString(input: string): string | null {
  const s = input.trim().replace(/\s/g, '')
  const neg = s.startsWith('-')
  const abs = toMoneyString(neg ? s.slice(1) : s)
  if (abs === null) return null
  return neg && toCents(abs) !== 0 ? `-${abs}` : abs
}

/** quantity × rate as a 2-decimal string, rounded half-up like the backend (exact, via BigInt). */
export function multiplyMoney(quantity: string, rate: string): string {
  const product = BigInt(toCents(quantity)) * BigInt(toCents(rate)) // in 1/10000
  const neg = product < 0n
  const abs = neg ? -product : product
  const cents = Number((abs + 50n) / 100n)
  return fromCents(neg ? -cents : cents)
}

/** 1 -> "1st", 2 -> "2nd", 3 -> "3rd", 11 -> "11th", 21 -> "21st". */
export function ordinal(n: number): string {
  const teen = n % 100 >= 11 && n % 100 <= 13
  const suffix = teen ? 'th' : ({ 1: 'st', 2: 'nd', 3: 'rd' } as Record<number, string>)[n % 10] ?? 'th'
  return `${n}${suffix}`
}
