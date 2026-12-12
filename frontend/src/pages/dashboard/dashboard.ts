import { api } from '../../api/client'
import type { Dashboard } from '../../api/types'

/** The dashboard's default window. The shell's nav badges read the same cache entry. */
export const DASHBOARD_MONTHS = 6

export type DashboardMonths = 6 | 12

/**
 * The company's dashboard, or one property's when `propertyId` is given. The company-wide
 * entry keeps the two-part key the shell's nav badges read.
 */
export const dashboardQuery = (months: DashboardMonths, propertyId?: number | null) => ({
  queryKey: propertyId ? (['dashboard', months, propertyId] as const) : (['dashboard', months] as const),
  queryFn: () => api<Dashboard>(`/dashboard?months=${months}${propertyId ? `&property_id=${propertyId}` : ''}`),
})
