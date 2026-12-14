import type { MaintenanceCategory, MaintenanceKind, MaintenancePriority, MaintenanceStatus } from '../../api/types'

export const KIND_OPTIONS: { value: MaintenanceKind; label: string }[] = [
  { value: 'maintenance', label: 'Maintenance' },
  { value: 'complaint', label: 'Complaint' },
]

export const CATEGORY_OPTIONS: { value: MaintenanceCategory; label: string }[] = [
  { value: 'plumbing', label: 'Plumbing' },
  { value: 'electrical', label: 'Electrical' },
  { value: 'water', label: 'Water' },
  { value: 'internet', label: 'Internet' },
  { value: 'security', label: 'Security' },
  { value: 'cleaning', label: 'Cleaning' },
  { value: 'structural', label: 'Structural' },
  { value: 'noise', label: 'Noise' },
  { value: 'other', label: 'Other' },
]

export const PRIORITY_OPTIONS: { value: MaintenancePriority; label: string }[] = [
  { value: 'low', label: 'Low' },
  { value: 'normal', label: 'Normal' },
  { value: 'high', label: 'High' },
  { value: 'urgent', label: 'Urgent' },
]

export const STATUS_OPTIONS: { value: MaintenanceStatus; label: string }[] = [
  { value: 'open', label: 'Open' },
  { value: 'in_progress', label: 'In progress' },
  { value: 'resolved', label: 'Resolved' },
  { value: 'closed', label: 'Closed' },
]

const label = (opts: { value: string; label: string }[], v: string) => opts.find((o) => o.value === v)?.label ?? v
export const kindLabel = (v: string) => label(KIND_OPTIONS, v)
export const categoryLabel = (v: string) => label(CATEGORY_OPTIONS, v)

/** "Today", "1 day", "12 days". */
export const daysLabel = (n: number) => (n <= 0 ? 'Today' : n === 1 ? '1 day' : `${n} days`)

export const maintenanceKeys = {
  all: ['maintenance'] as const,
  list: (filters: Record<string, string | null>) => ['maintenance', 'list', filters] as const,
  portal: ['portal', 'maintenance'] as const,
  /** The portal shell's own copy, for the unseen count: refetched when the tenant has seen them. */
  portalUnseen: ['portal', 'maintenance-unseen'] as const,
}
