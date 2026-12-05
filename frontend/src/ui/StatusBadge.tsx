import { Badge } from '@mantine/core'

const STATUSES = {
  // invoices
  draft: { label: 'Draft', color: 'gray' },
  open: { label: 'Open', color: 'dark', variant: 'outline' },
  closed: { label: 'Closed', color: 'green' },
  void: { label: 'Void', color: 'gray' },
  // payments
  matched: { label: 'Matched', color: 'green' },
  unmatched: { label: 'Unmatched', color: 'orange' },
  reversed: { label: 'Reversed', color: 'red' },
  // tenancies, staff and companies
  active: { label: 'Active', color: 'green' },
  ended: { label: 'Ended', color: 'gray' },
  inactive: { label: 'Inactive', color: 'gray' },
  pending: { label: 'Pending', color: 'orange' },
  suspended: { label: 'Suspended', color: 'red' },
  // properties and units
  archived: { label: 'Archived', color: 'gray' },
} as const

export type KnownStatus = keyof typeof STATUSES

export interface StatusBadgeProps {
  /** API status value. Unknown values render as a neutral badge with the raw text. */
  status: KnownStatus | (string & {})
  /** Override the label (keep the colour). */
  label?: string
}

/** The one badge vocabulary for record states across TenMS. */
export function StatusBadge({ status, label }: StatusBadgeProps) {
  const known: { label: string; color: string; variant?: string } | undefined = STATUSES[status as KnownStatus]
  return (
    <Badge
      color={known?.color ?? 'gray'}
      variant={known?.variant ?? 'light'} td={status === 'void' ? 'line-through' : undefined}
    >
      {label ?? known?.label ?? status}
    </Badge>
  )
}
