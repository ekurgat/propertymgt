import { Text } from '@mantine/core'
import { modals } from '@mantine/modals'

export interface ConfirmOptions {
  /** The question, naming the action: "Record this payment?". */
  title: string
  /** One optional line on what will happen. */
  message?: string
  /** The confirm button's label: the action's own verb ("Record payment"). */
  confirm: string
  /** A destructive or hard-to-undo action: the confirm button turns red. */
  danger?: boolean
  onConfirm: () => void
}

/** Asks before a record is created, changed or removed; nothing is sent until the person confirms. */
export function confirmAction({ title, message, confirm, danger, onConfirm }: ConfirmOptions): void {
  modals.openConfirmModal({
    title,
    children: (
      <Text size="sm" c={message ? undefined : 'dimmed'}>
        {message ?? 'Nothing is saved until you confirm.'}
      </Text>
    ),
    labels: { confirm, cancel: 'Cancel' },
    confirmProps: danger ? { color: 'red' } : undefined,
    onConfirm,
  })
}
