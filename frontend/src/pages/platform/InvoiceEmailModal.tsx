import { Button, Group, Modal, Stack, Text } from '@mantine/core'
import { IconPaperclip } from '@tabler/icons-react'

export interface InvoiceEmail {
  number: string
  email_subject: string
  email_body: string
}

/** The email that carried a TenMS invoice: subject, text and the attached PDF. */
export function InvoiceEmailModal({ invoice, onClose, onViewInvoice }: { invoice: InvoiceEmail; onClose: () => void; onViewInvoice: () => void }) {
  return (
    <Modal opened onClose={onClose} title={`Email for invoice ${invoice.number}`} size="lg">
      <Stack gap="md">
        <div>
          <Text size="xs" c="dimmed">
            Subject
          </Text>
          <Text fw={600}>{invoice.email_subject}</Text>
        </div>
        <Text size="sm" className="tenms-email-body">
          {invoice.email_body}
        </Text>
        <Group justify="space-between" gap="sm">
          <Button variant="default" leftSection={<IconPaperclip size={16} stroke={1.75} aria-hidden />} onClick={onViewInvoice}>
            Invoice-{invoice.number}.pdf
          </Button>
          <Button variant="default" onClick={onClose}>
            Close
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}
