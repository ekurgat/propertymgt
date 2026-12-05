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
