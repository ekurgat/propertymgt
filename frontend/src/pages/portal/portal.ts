import { toCents } from '../../format'

/** Where an invoice opens: the invoices page with its detail modal. */
export const invoiceHref = (id: number) => `/portal/invoices?invoice=${id}`

/** Figure tone for a balance: owed reads as debit, credit as credit. Compared in cents. */
export function balanceTone(balance: string): 'default' | 'debit' | 'credit' {
  const c = toCents(balance)
  return c > 0 ? 'debit' : c < 0 ? 'credit' : 'default'
}

/** Case-insensitive match of a search term against any of the given texts. */
export function matches(term: string, ...texts: (string | null | undefined)[]): boolean {
  const t = term.trim().toLowerCase()
  return !t || texts.some((x) => x?.toLowerCase().includes(t))
}

export const portalKeys = {
  overview: ['portal', 'overview'] as const,
  invoices: ['portal', 'invoices'] as const,
  invoice: (id: number) => ['portal', 'invoice', id] as const,
  payments: ['portal', 'payments'] as const,
  water: ['portal', 'water'] as const,
}

/**
 * Copy text for M-Pesa entry. The async Clipboard API is missing on older Android browsers and
 * on plain-http origins, and may reject; fall back to a hidden textarea + execCommand('copy').
 * Resolves false when neither works, so the caller can ask the user to copy by hand.
 */
export async function copyText(value: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(value)
      return true
    }
  } catch {
    /* fall through to the textarea */
  }
  const ta = document.createElement('textarea')
  try {
    ta.value = value
    ta.setAttribute('readonly', '')
    ta.style.position = 'fixed'
    ta.style.top = '0'
    ta.style.opacity = '0'
    document.body.appendChild(ta)
    ta.select()
    return typeof document.execCommand === 'function' && document.execCommand('copy')
  } catch {
    return false
  } finally {
    ta.remove()
  }
}
