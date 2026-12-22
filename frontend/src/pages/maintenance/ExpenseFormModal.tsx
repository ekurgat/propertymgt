import { Alert, Button, FileInput, Group, Modal, Select, SimpleGrid, Stack, Switch, TextInput } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { IconPaperclip } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '../../api/client'
import type { Expense, ExpenseIn, ExpensePayMethod, Unit } from '../../api/types'
import { todayISO } from '../../dates'
import { toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { confirmAction } from '../../ui/confirm'
import { useIsPhone } from '../../ui'
import { friendlyError } from '../auth/errors'
import { orNull, propertiesQuery } from '../hr/hrQueries'
import { categoryLabel, expenseCategoriesQuery, invalidateExpenses, PAY_METHOD_OPTIONS, RECEIPT_ACCEPT, receiptFileError, uploadReceipt } from './expenses'

interface Values {
  expense_date: string | null
  category: string | null
  description: string
  amount: string
  property_id: string | null
  unit_id: string | null
  payee: string
  paid: boolean
  paid_on: string | null
  pay_method: ExpensePayMethod
  reference: string
  receipt: File | null
}

/** What the Maintenance page hands over when it opens the form for one request. */
export interface ExpenseDefaults {
  property_id?: number | null
  unit_id?: number | null
  maintenance_request_id?: number | null
}

const idOrNull = (id: number | null | undefined): string | null => (id ? String(id) : null)

const toValues = (e?: Expense, d?: ExpenseDefaults): Values => ({
  expense_date: e?.expense_date ?? todayISO(),
  category: e?.category ?? null,
  description: e?.description ?? '',
  amount: e?.amount ?? '',
  property_id: idOrNull(e ? e.property_id : d?.property_id),
  unit_id: idOrNull(e ? e.unit_id : d?.unit_id),
  payee: e?.payee ?? '',
  paid: e?.status === 'paid',
  paid_on: e?.paid_on ?? todayISO(),
  pay_method: e?.pay_method ?? 'mpesa',
  reference: e?.reference ?? '',
  receipt: null,
})

/** Unpaid expenses carry no paid_on, pay_method or reference (the API refuses them); on edit they are explicit nulls. */
const toBody = (v: Values, linkedRequest: number | null, edit: boolean): ExpenseIn => ({
  expense_date: v.expense_date!,
  category: v.category!,
  description: v.description.trim(),
  amount: toMoneyString(v.amount) ?? v.amount,
  property_id: v.property_id ? Number(v.property_id) : null,
  unit_id: v.property_id && v.unit_id ? Number(v.unit_id) : null,
  maintenance_request_id: linkedRequest,
  payee: orNull(v.payee),
  status: v.paid ? 'paid' : 'unpaid',
  ...(v.paid
    ? { paid_on: v.paid_on, pay_method: v.pay_method, reference: orNull(v.reference) }
    : edit
      ? { paid_on: null, pay_method: null, reference: null }
      : {}),
})

/** On edit, send only what the person changed, so untouched stored values are never cleared. */
function changedFields(before: ExpenseIn, after: ExpenseIn): Partial<ExpenseIn> {
  const out: Record<string, unknown> = {}
  for (const k of Object.keys(after) as (keyof ExpenseIn)[]) if ((after[k] ?? null) !== (before[k] ?? null)) out[k] = after[k]
  return out as Partial<ExpenseIn>
}

/** Server error codes that belong to one field of the form. */
const FIELD_ERRORS: Record<string, keyof Values> = {
  category_not_available: 'category',
  unit_not_in_property: 'unit_id',
  unit_not_found: 'unit_id',
  property_not_found: 'property_id',
  paid_on_required: 'paid_on',
  paid_on_in_future: 'paid_on',
  pay_method_required: 'pay_method',
}

export const REMITTANCE_NOTE = 'Counts in the cashflow only. It is already part of payroll cost in the profit and loss.'

/** Add an expense, or edit one (pass `expense`). `defaults` prefill a new one from a maintenance request. */
export function ExpenseFormModal({ expense, defaults, onClose }: { expense?: Expense; defaults?: ExpenseDefaults; onClose: () => void }) {
  const qc = useQueryClient()
  const phone = useIsPhone()
  const categories = useQuery(expenseCategoriesQuery())
  const properties = useQuery(propertiesQuery())
  const linkedRequest = expense ? expense.maintenance_request_id : (defaults?.maintenance_request_id ?? null)

  const form = useForm<Values>({
    initialValues: toValues(expense, defaults),
    validate: {
      expense_date: (v) => (v ? null : 'Choose the date'),
      category: (v) => (v ? null : 'Choose a category'),
      description: (v) => (!v.trim() ? 'Describe what was bought' : v.trim().length > 120 ? 'Keep the description to 120 characters' : null),
      amount: (v) => (toMoneyString(v) && Number(toMoneyString(v)) > 0 ? null : 'Enter an amount above zero'),
      paid_on: (v, all) => (!all.paid ? null : !v ? 'Enter the date it was paid' : v > todayISO() ? 'The payment date cannot be in the future' : null),
      receipt: (v) => receiptFileError(v),
    },
  })
  const v = form.values
  const units = useQuery({
    queryKey: ['units', Number(v.property_id)],
    queryFn: () => api<Unit[]>(`/properties/${v.property_id}/units`),
    enabled: Boolean(v.property_id),
  })

  const categoryOptions = (categories.data ?? []).map((c) => ({ value: c.code, label: c.label }))
  // An expense kept under a category that is no longer offered (staff_costs once HR is on) still shows it.
  if (expense && categories.data && !categoryOptions.some((o) => o.value === expense.category))
    categoryOptions.push({ value: expense.category, label: categoryLabel(categories.data, expense.category) })
  const chosen = categories.data?.find((c) => c.code === v.category)

  const save = useMutation({
    mutationFn: async ({ body, file }: { body: Partial<ExpenseIn> | null; file: File | null }) => {
      let saved: Expense | undefined = expense
      if (body) saved = expense ? await api<Expense>(`/expenses/${expense.id}`, { method: 'PATCH', json: body }) : await api<Expense>('/expenses', { method: 'POST', json: body })
      let receiptError: unknown = null
      if (file && saved) {
        try {
          saved = await uploadReceipt(saved.id, file)
        } catch (err) {
          receiptError = err
        }
      }
      return { receiptError }
    },
    onSuccess: ({ receiptError }) => {
      invalidateExpenses(qc)
      if (receiptError) notifications.show({ color: 'red', message: `Expense saved, but the receipt was not uploaded. ${friendlyError(receiptError)}` })
      else notifyOk(expense ? 'Expense saved' : 'Expense added')
      onClose()
    },
    onError: (err) => {
      const field = err instanceof ApiError ? FIELD_ERRORS[err.code] : undefined
      if (field) form.setFieldError(field, friendlyError(err))
      else notifyError(err)
    },
  })

  const submit = (values: Values) => {
    const after = toBody(values, linkedRequest, Boolean(expense))
    const body = expense ? changedFields(toBody(toValues(expense), linkedRequest, true), after) : after
    const nothing = expense && Object.keys(body).length === 0
    if (nothing && !values.receipt) return onClose()
    confirmAction({
      title: expense ? 'Save changes to this expense?' : 'Add this expense?',
      confirm: expense ? 'Save changes' : 'Add expense',
      onConfirm: () => save.mutate({ body: nothing ? null : body, file: values.receipt }),
    })
  }

  return (
    <Modal opened onClose={onClose} title={expense ? 'Edit expense' : 'Add expense'} size="lg" fullScreen={phone}>
      <form noValidate onSubmit={form.onSubmit(submit)}>
        <Stack gap="sm">
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
            <DateInput label="Date" required valueFormat="D MMM YYYY" {...form.getInputProps('expense_date')} />
            <Select label="Category" required searchable data={categoryOptions} {...form.getInputProps('category')} />
          </SimpleGrid>
          {chosen?.cash_only && (
            <Alert color="blue" variant="light" py="xs">
              {REMITTANCE_NOTE}
            </Alert>
          )}
          <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="sm">
            <TextInput label="Description" required maxLength={120} placeholder="Replacement tap" {...form.getInputProps('description')} />
            <TextInput label="Amount" required inputMode="decimal" placeholder="12,500" {...form.getInputProps('amount')} />
            <Select
              label="Property"
              placeholder="Whole company"
              clearable
              searchable
              data={(properties.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
              {...form.getInputProps('property_id')}
              onChange={(val) => {
                form.setFieldValue('property_id', val)
                form.setFieldValue('unit_id', null)
              }}
            />
            <Select
              label="Unit"
              placeholder="No particular unit"
              clearable
              searchable
              disabled={!v.property_id}
              data={(units.data ?? []).filter((u) => u.is_active || String(u.id) === v.unit_id).map((u) => ({ value: String(u.id), label: u.label }))}
              {...form.getInputProps('unit_id')}
            />
            <TextInput label="Payee" placeholder="Who was paid" {...form.getInputProps('payee')} />
          </SimpleGrid>
          <Switch label="Paid" description="Leave off if the bill is still to be paid" {...form.getInputProps('paid', { type: 'checkbox' })} />
          {v.paid && (
            <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="sm">
              <DateInput label="Paid on" required clearable valueFormat="D MMM YYYY" maxDate={todayISO()} {...form.getInputProps('paid_on')} />
              <Select label="Paid by" allowDeselect={false} data={PAY_METHOD_OPTIONS} {...form.getInputProps('pay_method')} />
              <TextInput label="Reference" placeholder="M-Pesa code, cheque number" {...form.getInputProps('reference')} />
            </SimpleGrid>
          )}
          <FileInput
            label="Receipt"
            placeholder="Choose a PDF, JPG or PNG"
            description={expense?.has_receipt ? `Attached: ${expense.receipt_name}. Choose a file to replace it. Up to 4 MB.` : 'Optional. Up to 4 MB.'}
            accept={RECEIPT_ACCEPT}
            clearable
            leftSection={<IconPaperclip size={16} stroke={1.75} />}
            {...form.getInputProps('receipt')}
            onChange={(f) => {
              form.setFieldValue('receipt', f)
              form.setFieldError('receipt', receiptFileError(f))
            }}
          />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              {expense ? 'Save expense' : 'Add expense'}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
