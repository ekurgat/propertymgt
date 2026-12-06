import { api } from '../../api/client'
import type { Dashboard } from '../../api/types'

/** The dashboard's default window. The shell's nav badges read the same cache entry. */
export const DASHBOARD_MONTHS = 6

export type DashboardMonths = 6 | 12

export const dashboardQuery = (months: DashboardMonths) => ({
  queryKey: ['dashboard', months] as const,
  queryFn: () => api<Dashboard>(`/dashboard?months=${months}`),
})
