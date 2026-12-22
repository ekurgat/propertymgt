import { Badge } from '@mantine/core'

const STATUSES = {
  // invoices
  draft: { label: 'Draft', color: 'gray' },
  open: { label: 'Open', color: 'dark', variant: 'outline' },
  closed: { label: 'Closed', color: 'green' },
  void: { label: 'Void', color: 'gray' },
  // TenMS invoices to a company (void as above)
  sent: { label: 'Unpaid', color: 'orange' },
  paid: { label: 'Paid', color: 'green' },
  // payroll runs (draft and paid as above)
  approved: { label: 'Approved', color: 'blue' },
  // payments
  matched: { label: 'Matched', color: 'green' },
  unmatched: { label: 'Unmatched', color: 'orange' },
  reversed: { label: 'Reversed', color: 'red' },
  // statement import rows (matched / unmatched as above)
  duplicate: { label: 'Duplicate', color: 'gray' },
  invalid: { label: 'Invalid', color: 'red' },
  // tenancies, staff and companies
  active: { label: 'Active', color: 'green' },
  ended: { label: 'Ended', color: 'gray' },
  exited: { label: 'Exited', color: 'gray' },
  inactive: { label: 'Inactive', color: 'gray' },
  pending: { label: 'Pending', color: 'orange' },
  suspended: { label: 'Suspended', color: 'red' },
  // properties and units
  archived: { label: 'Archived', color: 'gray' },
  // billing runs
  issued: { label: 'Issued', color: 'green' },
  // portfolio imports (preview as draft) and their rows (invalid as above)
  preview: { label: 'Preview', color: 'gray' },
  committed: { label: 'Imported', color: 'green' },
  rolled_back: { label: 'Rolled back', color: 'gray' },
  ready: { label: 'Ready', color: 'green' },
  // meter-reading and billing flags: something for staff to check before issuing
  no_reading: { label: 'No new reading', color: 'orange' },
  no_previous_reading: { label: 'No previous reading', color: 'orange' },
  lower_than_previous: { label: 'Lower than previous', color: 'orange' },
  unusual_jump: { label: 'Unusual jump', color: 'orange' },
  // M-Pesa (Daraja) callbacks (duplicate and pending as above)
  recorded: { label: 'Recorded', color: 'green' },
  failed: { label: 'Failed', color: 'red' },
  // maintenance requests (open and closed as above)
  in_progress: { label: 'In progress', color: 'orange' },
  resolved: { label: 'Resolved', color: 'green' },
  // expenses (paid as above)
  unpaid: { label: 'Not yet paid', color: 'orange' },
  voided: { label: 'Voided', color: 'gray' },
  // maintenance priority
  urgent: { label: 'Urgent', color: 'red' },
  high: { label: 'High', color: 'orange' },
  normal: { label: 'Normal', color: 'gray' },
  low: { label: 'Low', color: 'gray' },
  // tenant register: a tenant with no tenancy
  none: { label: 'No tenancy', color: 'gray' },
  // rent roll: a unit without a tenant
  vacant: { label: 'Vacant', color: 'gray' },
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
  const color = known?.color ?? 'gray'
  const variant = known?.variant ?? 'light'
  return (
    <Badge
      color={color}
      variant={variant}
      td={status === 'void' ? 'line-through' : undefined}
      // the grey tint is close to the card colour: a hairline keeps it visible there
      className={color === 'gray' && variant === 'light' ? 'tenms-badge-neutral' : undefined}
    >
      {label ?? known?.label ?? status}
    </Badge>
  )
}
