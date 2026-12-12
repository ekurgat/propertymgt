import { confirmAction } from '../../ui/confirm'
import { Button, FileInput, Group, Modal, SegmentedControl, Input, SimpleGrid, Stack, Text, TextInput, Textarea } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { IconFileSpreadsheet } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { ApiError, api } from '../../api/client'
import type { PaymentIn, PaymentMethod, PaymentRow, StatementImport } from '../../api/types'
import { formatDate, paidAtFor, todayISO } from '../../dates'
import { formatKsh, toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { friendlyError } from '../auth/errors'
import { Money } from '../../ui'
import { METHOD_LABELS, amountError, invalidatePaymentData } from './payments'
import { TenancyPicker } from './TenancyPicker'

const METHODS = (Object.keys(METHOD_LABELS) as PaymentMethod[]).map((value) => ({ value, label: METHOD_LABELS[value] }))

function payerLine(p: PaymentRow) {
  return [p.payer_name, p.payer_phone].filter(Boolean).join(' · ')
}

export interface RecordPaymentFor {
  tenancyId: number
  /** Shown in place of the tenant search: "Wanjiru Kamau · A1001". */
  label: string
  /** Prefilled amount, e.g. the invoice's balance due. */
  amount?: string
}

/** Record a payment. With `tenancy` (from an invoice or tenant page) the tenant is fixed. */
export function RecordPaymentModal({ onClose, tenancy }: { onClose: () => void; tenancy?: RecordPaymentFor }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: {
      tenancy_id: tenancy ? String(tenancy.tenancyId) : (null as string | null),
      amount: tenancy?.amount ?? '',
      date: todayISO() as string | null,
      method: 'mpesa' as PaymentMethod,
      reference: '',
    },
    validate: {
      tenancy_id: (v) => (v ? null : 'Pick the tenant who paid'),
      amount: amountError,
      date: (v) => (!v ? 'Enter the payment date' : v > todayISO() ? 'The payment date cannot be in the future' : null),
      reference: (v, values) => (values.method === 'mpesa' && !v.trim() ? 'Enter the M-Pesa receipt number' : null),
    },
  })
  const save = useMutation({
    mutationFn: (body: PaymentIn) => api<PaymentRow>('/payments', { method: 'POST', json: body }),
    onSuccess: (p) => {
      invalidatePaymentData(qc)
      notifyOk(`${formatKsh(p.amount)} recorded for ${p.tenant_name ?? 'the tenant'}`)
      onClose()
    },
    onError: (err) => {
      const field =
        err instanceof ApiError
          ? ({ duplicate_reference: 'reference', paid_at_in_future: 'date', invalid_amount: 'amount' } as Record<string, string>)[err.code]
          : undefined
      if (field) form.setFieldError(field, friendlyError(err))
      else notifyError(err)
    },
  })
  const submit = form.onSubmit((v) => {
    const reference = v.reference.trim()
    const body = {
      tenancy_id: Number(v.tenancy_id),
      amount: toMoneyString(v.amount)!,
      paid_at: paidAtFor(v.date!),
      method: v.method,
      reference: reference || null,
    }
    confirmAction({ title: 'Record this payment?', confirm: 'Record payment', onConfirm: () => save.mutate(body) })
  })
  return (
    <Modal opened onClose={onClose} title="Record payment" size="lg">
      <form onSubmit={submit} noValidate>
        <Stack gap="md">
          {tenancy ? (
            <TextInput label="Tenant" value={tenancy.label} readOnly />
          ) : (
            <TenancyPicker data-autofocus {...form.getInputProps('tenancy_id')} />
          )}
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
            <TextInput
              data-autofocus={tenancy ? true : undefined}
              label="Amount"
              required
              inputMode="decimal"
              leftSection={<Text size="xs" c="dimmed">KSh</Text>}
              leftSectionWidth={44}
              styles={{ input: { fontVariantNumeric: 'tabular-nums' } }}
              {...form.getInputProps('amount')}
            />
            <DateInput label="Date paid" required valueFormat="D MMM YYYY" maxDate={todayISO()} {...form.getInputProps('date')} />
          </SimpleGrid>
          <Input.Wrapper label="Method">
            <SegmentedControl fullWidth aria-label="Payment method" data={METHODS} {...form.getInputProps('method')} />
          </Input.Wrapper>
          <TextInput
            label="Reference"
            required={form.values.method === 'mpesa'}
            description={form.values.method === 'mpesa' ? 'The M-Pesa receipt number, e.g. SLK4H7XQ2P' : 'Cheque, slip or receipt number, if any'}
            {...form.getInputProps('reference')}
          />
          <Text size="sm" c="dimmed">
            The payment is matched to the tenant&apos;s open invoice and posted to their statement. Tenants with an email get a receipt.
          </Text>
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Record payment
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function AssignModal({ payment, onClose }: { payment: PaymentRow; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { tenancy_id: null as string | null },
    validate: { tenancy_id: (v) => (v ? null : 'Pick the tenant this payment belongs to') },
  })
  const assign = useMutation({
    mutationFn: (tenancyId: number) => api<PaymentRow>(`/payments/${payment.id}/assign`, { method: 'POST', json: { tenancy_id: tenancyId } }),
    onSuccess: (p) => {
      invalidatePaymentData(qc)
      notifyOk(`${formatKsh(p.amount)} assigned to ${p.tenant_name ?? 'the tenant'}`)
      onClose()
    },
    onError: notifyError,
  })
  const payer = payerLine(payment)
  return (
    <Modal opened onClose={onClose} title="Assign payment" size="lg">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Assign this payment to the tenant?', confirm: 'Assign payment', onConfirm: () => assign.mutate(Number(v.tenancy_id)) }))} noValidate>
        <Stack gap="md">
          <Text size="sm">
            <Money value={payment.amount} fw={700} /> paid {formatDate(payment.paid_at)}
            {payment.reference && <> · {payment.reference}</>}
            {payer && <> · {payer}</>}
            {payment.account_ref && (
              <>
                . The payer typed account <b>{payment.account_ref}</b>.
              </>
            )}
          </Text>
          <TenancyPicker data-autofocus {...form.getInputProps('tenancy_id')} />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={assign.isPending}>
              Assign
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function ReverseModal({ payment, onClose }: { payment: PaymentRow; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { reason: '' },
    validate: { reason: (v) => (v.trim() ? null : 'Say why the payment is being reversed') },
  })
  const reverse = useMutation({
    mutationFn: (reason: string) => api<PaymentRow>(`/payments/${payment.id}/reverse`, { method: 'POST', json: { reason } }),
    onSuccess: (p) => {
      invalidatePaymentData(qc)
      notifyOk(`${formatKsh(p.amount)} reversed`)
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title="Reverse payment">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Reverse this payment?', confirm: 'Reverse payment', danger: true, onConfirm: () => reverse.mutate(v.reason.trim()) }))} noValidate>
        <Stack gap="md">
          <Text size="sm">
            Adds <Money value={payment.amount} /> back to {payment.tenant_name ?? 'the tenant'}&apos;s balance
            {payment.reference && <> for {payment.reference}</>}. The payment stays on record as reversed; this cannot be undone.
          </Text>
          <Textarea label="Reason" required rows={3} placeholder="Cheque bounced" data-autofocus {...form.getInputProps('reason')} />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" color="red" loading={reverse.isPending}>
              Reverse payment
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function UploadStatementModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const upload = useMutation({
    mutationFn: (f: File) => {
      const fd = new FormData()
      fd.append('file', f)
      return api<StatementImport>('/statements', { method: 'POST', body: fd })
    },
    onSuccess: (imp) => {
      qc.setQueryData(['statement', imp.id], imp)
      onClose()
      navigate(`/payments/statements/${imp.id}`)
    },
    onError: (err) => setError(friendlyError(err)),
  })
  return (
    <Modal opened onClose={onClose} title="Upload M-Pesa statement">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (!file) setError('Choose the statement file')
          else upload.mutate(file)
        }}
        noValidate
      >
        <Stack gap="md">
          <Text size="sm">
            Download the PayBill statement from M-Pesa as CSV or Excel. You will see every row matched to a tenant before anything is imported.
          </Text>
          <FileInput
            label="Statement file"
            required
            placeholder="Choose a .csv or .xlsx file"
            accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
            leftSection={<IconFileSpreadsheet size={16} stroke={1.75} />}
            description="Up to 5 MB"
            value={file}
            onChange={(f) => {
              setFile(f)
              setError(null)
            }}
            error={error}
            clearable
          />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={upload.isPending}>
              Preview
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
