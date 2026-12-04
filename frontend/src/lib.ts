import { notifications } from '@mantine/notifications'
import { friendlyError } from './pages/auth/errors'

export const notifyOk = (message: string) => notifications.show({ color: 'teal', message })
export const notifyError = (err: unknown) => notifications.show({ color: 'red', message: friendlyError(err) })

export const UNIT_TYPES = [
  { value: 'bedsitter', label: 'Bedsitter' },
  { value: 'studio', label: 'Studio' },
  { value: 'one_bedroom', label: '1 bedroom' },
  { value: 'two_bedroom', label: '2 bedroom' },
  { value: 'three_bedroom', label: '3 bedroom' },
  { value: 'four_bedroom_plus', label: '4+ bedroom' },
  { value: 'shop', label: 'Shop' },
  { value: 'office', label: 'Office' },
  { value: 'other', label: 'Other' },
]
export const unitTypeLabel = (v: string) => UNIT_TYPES.find((t) => t.value === v)?.label ?? v

export const ROLE_LABELS: Record<string, string> = { company_admin: 'Admin', company_staff: 'Staff' }
