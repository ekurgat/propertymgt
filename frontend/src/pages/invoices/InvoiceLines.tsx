import { confirmAction } from '../../ui/confirm'
import { ActionIcon, Box, Button, Group, Modal, Select, SimpleGrid, Stack, Text, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { InvoiceLine, LineCategory } from '../../api/types'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, Money, StatusBadge, type DataColumn } from '../../ui'
import { effectiveAmount, emptyLine, LINE_CATEGORIES, lineCategoryLabel, lineCreateBody, lineErrors, linePatchBody, lineToDraft, type LineDraft } from './lines'
import { usePermissions } from '../../auth/permissions'

const KSH = (
  <Text size="xs" c="dimmed">
    KSh
  </Text>
)

/** Everything a line change can move: the run review, the invoice, the lists, the tenancy tabs. */
function useInvalidateInvoice(invoiceId: number) {
  const qc = useQueryClient()
  return () => {
    void qc.invalidateQueries({ queryKey: ['billing-run'] })
    void qc.invalidateQueries({ queryKey: ['billing-runs'] })
    void qc.invalidateQueries({ queryKey: ['invoice', invoiceId] })
    void qc.invalidateQueries({ queryKey: ['invoices'] })
    void qc.invalidateQueries({ queryKey: ['tenancy'] })
    void qc.invalidateQueries({ queryKey: ['tenant'] })
    void qc.invalidateQueries({ queryKey: ['tenants'] })
  }
}

type Editing = { mode: 'add' } | { mode: 'edit'; line: InvoiceLine } | null

function LineModal({ invoiceId, editing, onClose }: { invoiceId: number; editing: Exclude<Editing, null>; onClose: () => void }) {
  const invalidate = useInvalidateInvoice(invoiceId)
  const form = useForm<LineDraft>({
    initialValues: editing.mode === 'edit' ? lineToDraft(editing.line) : emptyLine(),
    validate: (v) => lineErrors(v),
  })
  const save = useMutation({
    mutationFn: (v: LineDraft) =>
      editing.mode === 'edit'
        ? api<InvoiceLine>(`/invoice-lines/${editing.line.id}`, { method: 'PATCH', json: linePatchBody(v) })
        : api<InvoiceLine>(`/invoices/${invoiceId}/lines`, { method: 'POST', json: lineCreateBody(v) }),
    onSuccess: () => {
      invalidate()
      notifyOk(editing.mode === 'edit' ? 'Line updated' : 'Line added')
      onClose()
    },
    onError: notifyError,
  })
  const computed = !form.values.amount.trim() ? effectiveAmount(form.values) : null
  return (
    <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Save this invoice line?', confirm: 'Save line', onConfirm: () => save.mutate(v) }))} noValidate>
      <Stack gap="md">
        <Select
          label="Category"
          data={LINE_CATEGORIES}
          allowDeselect={false}
          disabled={editing.mode === 'edit'}
          {...form.getInputProps('category')}
          onChange={(v) => v && form.setFieldValue('category', v as LineCategory)}
        />
        <TextInput label="Description" required data-autofocus {...form.getInputProps('description')} />
        <SimpleGrid cols={{ base: 1, xs: 2 }}>
          <TextInput label="Quantity" inputMode="decimal" {...form.getInputProps('quantity')} />
          <TextInput label="Rate" inputMode="decimal" leftSection={KSH} leftSectionWidth={44} {...form.getInputProps('rate')} />
        </SimpleGrid>
        <TextInput
          label="Amount"
          inputMode="decimal"
          leftSection={KSH}
          leftSectionWidth={44}
          description={
            computed ? (
              <>
                Blank: quantity × rate = <Money value={computed} />
              </>
            ) : (
              'Leave blank to use quantity × rate. Other and damages lines may be negative (a credit).'
            )
          }
          {...form.getInputProps('amount')}
        />
        <Group justify="flex-end" gap="sm" mt="xs">
          <Button variant="default" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={save.isPending}>
            {editing.mode === 'edit' ? 'Save line' : 'Add line'}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** An invoice's lines. Draft invoices (`editable`) get add, edit and delete. */
export function InvoiceLines({ invoiceId, lines, editable, caption = 'Invoice lines' }: { invoiceId: number; lines: InvoiceLine[]; editable: boolean; caption?: string }) {
  const { can } = usePermissions()
  const [editing, setEditing] = useState<Editing>(null)
  const invalidate = useInvalidateInvoice(invoiceId)
  const remove = useMutation({
    mutationFn: (line: InvoiceLine) => api(`/invoice-lines/${line.id}`, { method: 'DELETE' }),
    onSuccess: () => {
      invalidate()
      notifyOk('Line removed')
    },
    onError: notifyError,
  })
  const confirmRemove = (line: InvoiceLine) =>
    modals.openConfirmModal({
      title: 'Remove this line?',
      children: (
        <Text size="sm">
          {line.description} (<Money value={line.amount} />) is removed from the draft invoice.
        </Text>
      ),
      labels: { confirm: 'Remove line', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => remove.mutate(line),
    })

  const columns: DataColumn<InvoiceLine>[] = [
    {
      key: 'description',
      label: 'Line',
      render: (l) => l.description,
    },
    {
      key: 'category',
      label: 'Category',
      render: (l) => (
        <Group gap={6} wrap="nowrap">
          <span>{lineCategoryLabel(l.category)}</span>
          {l.flags.map((f) => (
            <StatusBadge key={f} status={f} />
          ))}
        </Group>
      ),
    },
    { key: 'quantity', label: 'Qty', numeric: true, hideOnMobile: true, render: (l) => l.quantity ?? <Dash /> },
    { key: 'rate', label: 'Rate', numeric: true, hideOnMobile: true, render: (l) => (l.rate ? <Money value={l.rate} /> : <Dash />) },
    { key: 'amount', label: 'Amount', numeric: true, render: (l) => <Money value={l.amount} /> },
  ]
  const canEdit = editable && can('invoices.edit')
  if (canEdit)
    columns.push({
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      width: 88,
      render: (l) => (
        <Group gap={4} justify="flex-end" wrap="nowrap">
          <ActionIcon aria-label={`Edit ${l.description}`} onClick={() => setEditing({ mode: 'edit', line: l })}>
            <IconPencil size={16} stroke={1.75} />
          </ActionIcon>
          <ActionIcon aria-label={`Remove ${l.description}`} onClick={() => confirmRemove(l)}>
            <IconTrash size={16} stroke={1.75} />
          </ActionIcon>
        </Group>
      ),
    })

  return (
    <>
      {lines.length > 0 ? (
        <DataTable pageSize={0} caption={caption} minWidth={560} rows={lines} rowKey={(l) => l.id} columns={columns} />
      ) : (
        <Text size="sm" c="dimmed" px="md" py="sm">
          No lines on this invoice.
        </Text>
      )}
      {canEdit && (
        <Box px="md" py="sm">
          <Button variant="default" size="xs" leftSection={<IconPlus size={14} stroke={2} />} onClick={() => setEditing({ mode: 'add' })}>
            Add line
          </Button>
        </Box>
      )}
      <Modal opened={editing !== null} onClose={() => setEditing(null)} title={editing?.mode === 'edit' ? 'Edit line' : 'Add line'}>
        {editing && <LineModal invoiceId={invoiceId} editing={editing} onClose={() => setEditing(null)} />}
      </Modal>
    </>
  )
}

/** B/F → new charges → total → paid → balance due, as label: value pairs. */
export function InvoiceSummary(props: { charges: string; balance_bf: string; bf_provisional: boolean; total: string; paid?: string; balance_due?: string }) {
  return (
    <dl className="tenms-stack-pairs tenms-invoice-summary">
      <div className="tenms-stack-pair">
        <dt>Balance B/F{props.bf_provisional ? ' (provisional)' : ''}</dt>
        <dd className="tenms-num">
          <Money value={props.balance_bf} kind="balance" />
        </dd>
      </div>
      <div className="tenms-stack-pair">
        <dt>New charges</dt>
        <dd className="tenms-num">
          <Money value={props.charges} />
        </dd>
      </div>
      <div className="tenms-stack-pair tenms-invoice-total">
        <dt>Total</dt>
        <dd className="tenms-num">
          <Money value={props.total} kind="balance" />
        </dd>
      </div>
      {props.paid !== undefined && (
        <div className="tenms-stack-pair">
          <dt>Paid</dt>
          <dd className="tenms-num">
            <Money value={props.paid} />
          </dd>
        </div>
      )}
      {props.balance_due !== undefined && (
        <div className="tenms-stack-pair tenms-invoice-total">
          <dt>Balance due</dt>
          <dd className="tenms-num">
            <Money value={props.balance_due} kind="balance" />
          </dd>
        </div>
      )}
    </dl>
  )
}
