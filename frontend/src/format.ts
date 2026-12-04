/** Format a 2-decimal money string (never via floats) as "KSh 19,000.00". */
export function formatKsh(value: string): string {
  const neg = value.trim().startsWith('-')
  const [intRaw = '0', fracRaw = ''] = value.trim().replace(/^[-+]/, '').split('.')
  const int = (intRaw.replace(/\D/g, '') || '0').replace(/^0+(?=\d)/, '')
  const frac = (fracRaw.replace(/\D/g, '') + '00').slice(0, 2)
  return `${neg ? '-' : ''}KSh ${int.replace(/\B(?=(\d{3})+(?!\d))/g, ',')}.${frac}`
}

/** Normalise user input like "19000" or "0.5" to a 2-decimal string, or null if invalid. */
export function toMoneyString(input: string): string | null {
  const s = input.trim().replace(/,/g, '')
  if (!/^\d{1,10}(\.\d{1,2})?$/.test(s)) return null
  const [i, f = ''] = s.split('.')
  return `${i}.${(f + '00').slice(0, 2)}`
}
