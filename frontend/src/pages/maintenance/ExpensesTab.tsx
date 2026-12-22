import { Alert, Button, Group, Modal, SegmentedControl, Select, SimpleGrid, Stack, Text, TextInput } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { IconPlus, IconReceipt } from '@tabler/icons-react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api, ApiError } from '../../api/client'
import type { Expense, ExpensePayMethod, Property } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { formatDate, todayISO } from '../../dates'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, Money, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { confirmAction } from '../../ui/confirm'
import { PdfPreviewModal } from '../../ui/PdfPreviewModal'
import { friendlyError } from '../auth/errors'
import { orNull, propertiesQuery } from '../hr/hrQueries'
import { ExpenseFormModal } from './ExpenseFormModal'
import { categoryLabel, expenseCategoriesQuery, expenseStatus, expensesQuery, invalidateExpenses, PAY_METHOD_OPTIONS, receiptPath, STATE_OPTIONS, thisMonth, type ExpenseState } from './expenses'

/** Mark an unpaid expense paid: date, method and reference in one small dialog. */
function MarkPaidModal({ expense, onClose }: { expense: Expense; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { paid_on: todayISO() as string | null, pay_method: 'mpesa' as ExpensePayMethod, reference: '' },
    validate: { paid_on: (v) => (!v ? 'Enter the date it was paid' : v > todayISO() ? 'The payment date cannot be in the future' : null) },
  })
  const pay = useMutation({
    mutationFn: (v: typeof form.values) =>
      api<Expense>(`/expenses/${expense.id}/pay`, { method: 'POST', json: { paid_on: v.paid_on, pay_method: v.pay_method, reference: orNull(v.reference) } }),
    onSuccess: () => {
      invalidateExpenses(qc)
      notifyOk('Expense marked as paid')
      onClose()
    },
    onError: (err) => {
      if (err instanceof ApiError && (err.code === 'paid_on_in_future' || err.code === 'paid_on_required')) form.setFieldError('paid_on', friendlyError(err))
      else notifyError(err)
    },
  })
  return (
    <Modal opened onClose={onClose} title="Mark as paid" size="md">
      <form noValidate onSubmit={form.onSubmit((v) => confirmAction({ title: 'Mark this expense as paid?', message: expense.description, confirm: 'Mark paid', onConfirm: () => pay.mutate(v) }))}>
        <Stack gap="sm">
          <Text size="sm" c="dimmed">
            {expense.description}
          </Text>
          <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm">
            <DateInput label="Paid on" required valueFormat="D MMM YYYY" maxDate={todayISO()} {...form.getInputProps('paid_on')} />
            <Select label="Paid by" allowDeselect={false} data={PAY_METHOD_OPTIONS} {...form.getInputProps('pay_method')} />
          </SimpleGrid>
          <TextInput label="Reference" placeholder="M-Pesa code, cheque number" {...form.getInputProps('reference')} />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={pay.isPending}>
              Save payment
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

/** Void an expense: it leaves both reports and stays in the list under Voided. Needs a reason. */
function VoidModal({ expense, onClose }: { expense: Expense; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({ initialValues: { reason: '' }, validate: { reason: (v) => (v.trim() ? null : 'Give a reason') } })
  const voidIt = useMutation({
    mutationFn: (reason: string) => api<Expense>(`/expenses/${expense.id}/void`, { method: 'POST', json: { reason } }),
    onSuccess: () => {
      invalidateExpenses(qc)
      notifyOk('Expense voided')
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title="Void expense" size="md">
      <form
        noValidate
        onSubmit={form.onSubmit((v) =>
          confirmAction({
            title: 'Void this expense?',
            message: 'It is removed from the profit and loss and the cashflow. It stays in the list under Voided and cannot be restored.',
            confirm: 'Void expense',
            danger: true,
            onConfirm: () => voidIt.mutate(v.reason.trim()),
          }),
        )}
      >
        <Stack gap="sm">
          <Text size="sm" c="dimmed">
            {expense.description}
          </Text>
          <TextInput label="Reason" required maxLength={120} data-autofocus {...form.getInputProps('reason')} />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" color="red" loading={voidIt.isPending}>
              Void
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

type Action = { kind: 'edit' | 'pay' | 'void' | 'receipt'; expense: Expense } | { kind: 'add' }

/** The Expenses tab of the Maintenance page: filters, the list with its totals, and the row actions. */
export function ExpensesTab() {
  const { can } = usePermissions()
  const manage = can('expenses.manage')
  const month = thisMonth()
  const [from, setFrom] = useState<string | null>(month.from)
  const [to, setTo] = useState<string | null>(month.to)
  const [propertyId, setPropertyId] = useState<string | null>(null)
  const [category, setCategory] = useState<string | null>(null)
  const [state, setState] = useState<ExpenseState>('all')
  const [action, setAction] = useState<Action | null>(null)
  const properties = useQuery(propertiesQuery())
  const categories = useQuery(expenseCategoriesQuery())
  const query = useQuery({
    ...expensesQuery({ date_from: from, date_to: to, property_id: propertyId ? Number(propertyId) : null, category, state }),
    placeholderData: keepPreviousData,
  })
  const rows = query.data?.rows ?? []
  const filtered = Boolean(propertyId || category || state !== 'all')

  const columns: DataColumn<Expense>[] = [
    { key: 'date', label: 'Date', render: (e) => formatDate(e.expense_date) },
    { key: 'category', label: 'Category', render: (e) => categoryLabel(categories.data, e.category) },
    { key: 'description', label: 'Description', render: (e) => e.description },
    { key: 'property', label: 'Property', render: (e) => e.property_name ?? 'Whole company' },
    { key: 'payee', label: 'Payee', render: (e) => e.payee ?? <Dash /> },
    { key: 'amount', label: 'Amount', numeric: true, render: (e) => <Money value={e.amount} /> },
    { key: 'status', label: 'Status', render: (e) => <StatusBadge status={expenseStatus(e)} /> },
    { key: 'paid_on', label: 'Paid on', render: (e) => (e.paid_on ? formatDate(e.paid_on) : <Dash />) },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      render: (e) => (
        <Group gap={4} wrap="nowrap">
          {e.has_receipt && (
            <Button size="compact-xs" variant="default" onClick={() => setAction({ kind: 'receipt', expense: e })} aria-label={`View receipt for ${e.description}`}>
              View receipt
            </Button>
          )}
          {manage && !e.voided && (
            <>
              <Button size="compact-xs" variant="default" onClick={() => setAction({ kind: 'edit', expense: e })} aria-label={`Edit ${e.description}`}>
                Edit
              </Button>
              {e.status === 'unpaid' && (
                <Button size="compact-xs" variant="default" onClick={() => setAction({ kind: 'pay', expense: e })} aria-label={`Mark ${e.description} paid`}>
                  Mark paid
                </Button>
              )}
              <Button size="compact-xs" variant="default" color="red" onClick={() => setAction({ kind: 'void', expense: e })} aria-label={`Void ${e.description}`}>
                Void
              </Button>
            </>
          )}
        </Group>
      ),
    },
  ]

  const totals = query.data
  return (
    <>
      <SectionCard
        flush
        title="Expenses"
        description="What the company spends. Not yet paid bills count in the profit and loss; only paid ones count in the cashflow."
        actions={
          manage && (
            <Button size="xs" leftSection={<IconPlus size={14} stroke={2} aria-hidden />} onClick={() => setAction({ kind: 'add' })}>
              Add expense
            </Button>
          )
        }
      >
        <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="xs">
          <DateInput size="xs" aria-label="From" placeholder="From" valueFormat="D MMM YYYY" clearable value={from} onChange={setFrom} maxDate={to ?? undefined} w={130} />
          <DateInput size="xs" aria-label="To" placeholder="To" valueFormat="D MMM YYYY" clearable value={to} onChange={setTo} minDate={from ?? undefined} w={130} />
          <Select
            size="xs"
            aria-label="Property"
            placeholder="All properties"
            clearable
            value={propertyId}
            onChange={setPropertyId}
            data={(properties.data ?? ([] as Property[])).map((p) => ({ value: String(p.id), label: p.name }))}
            w={180}
          />
          <Select
            size="xs"
            aria-label="Category"
            placeholder="All categories"
            clearable
            searchable
            value={category}
            onChange={setCategory}
            data={(categories.data ?? []).map((c) => ({ value: c.code, label: c.label }))}
            w={200}
          />
          <SegmentedControl size="xs" aria-label="State" value={state} onChange={(v) => setState(v as ExpenseState)} data={STATE_OPTIONS} />
        </Group>
        {totals && (
          <Group gap="lg" px="md" py="xs" aria-label="Expense totals">
            <Text size="sm">
              Total <Money value={totals.total} fw={600} />
            </Text>
            <Text size="sm">
              Paid <Money value={totals.paid_total} fw={600} />
            </Text>
            <Text size="sm">
              Not yet paid <Money value={totals.unpaid_total} fw={600} />
            </Text>
          </Group>
        )}
        {query.isLoading ? (
          <TableSkeleton cols={9} />
        ) : query.isError ? (
          <Alert color="red" variant="light" m="md">
            Could not load expenses.
          </Alert>
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<IconReceipt size={20} stroke={1.75} />}
            title={filtered ? 'No expenses match' : 'No expenses in this period'}
            description={filtered ? 'Clear a filter to see more.' : 'Add the repairs, bills and other costs the company pays.'}
          />
        ) : (
          <DataTable caption="Expenses" minWidth={1080} rows={rows} rowKey={(e) => e.id} columns={columns} />
        )}
      </SectionCard>
      {action?.kind === 'add' && <ExpenseFormModal onClose={() => setAction(null)} />}
      {action?.kind === 'edit' && <ExpenseFormModal expense={action.expense} onClose={() => setAction(null)} />}
      {action?.kind === 'pay' && <MarkPaidModal expense={action.expense} onClose={() => setAction(null)} />}
      {action?.kind === 'void' && <VoidModal expense={action.expense} onClose={() => setAction(null)} />}
      {action?.kind === 'receipt' && (
        <PdfPreviewModal opened onClose={() => setAction(null)} title="Receipt" path={receiptPath(action.expense.id)} filename={action.expense.receipt_name ?? undefined} />
      )}
    </>
  )
}
