import { Button, Group, Modal, NumberInput, Select, Stack, Switch, Text, TextInput } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { IconCalendarOff, IconPlus, IconTrash } from '@tabler/icons-react'
import { ActionIcon, Tooltip } from '@mantine/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState } from 'react'
import { api } from '../../api/client'
import type { Employee, EmployeeLoan, EmployeeLoanIn, EmployeePay, EmployeePayIn, PayGrade, PayItemKind, RecurringItem, RecurringItemIn } from '../../api/types'
import { formatDate, formatMonth, todayISO } from '../../dates'
import { formatKsh, toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { usePermissions } from '../../auth/permissions'
import { Dash, DataTable, EmptyState, Money, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { confirmAction } from '../../ui/confirm'
import { employeeItemsKey, employeeItemsQuery, employeeLoansKey, employeeLoansQuery, employeePayKey, employeePayQuery, gradesQuery, invalidateEmployees, orNull, PAY_BASES, payBasisLabel } from './hrQueries'

const monthStart = (d: string | null) => (d ? dayjs(d).startOf('month').format('YYYY-MM-DD') : null)
const KIND_LABEL: Record<PayItemKind, string> = { earning: 'Earning', deduction: 'Deduction', relief: 'Relief' }

function Section({ title, description, action, loading, children }: { title: string; description: string; action?: React.ReactNode; loading: boolean; children: React.ReactNode }) {
  return (
    <SectionCard flush title={title} description={description} actions={action}>
      {loading ? <TableSkeleton cols={5} /> : children}
    </SectionCard>
  )
}

// ---------------------------------------------------------------- pay history

function PayModal({ employee, grades, history, onClose }: { employee: Employee; grades: PayGrade[]; history: EmployeePay[]; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { effective_from: todayISO() as string | null, pay_basis: 'gross', amount: employee.basic ?? '', grade_id: null as string | null, step: '' as number | string, reason: '' },
    validate: {
      effective_from: (v) => (v ? null : 'Choose when the pay takes effect'),
      amount: (v) => (Number(toMoneyString(v)) > 0 ? null : 'Enter an amount above zero'),
    },
  })
  const save = useMutation({
    mutationFn: (body: EmployeePayIn) => api<EmployeePay>(`/hr/employees/${employee.id}/pay`, { method: 'POST', json: body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: employeePayKey(employee.id) })
      invalidateEmployees(qc, employee.id)
      notifyOk(replaces ? 'Pay for that month replaced' : 'Pay change saved')
      onClose()
    },
    onError: notifyError,
  })
  // One entry per month: saving for a month that already has one corrects it.
  const month = monthStart(form.values.effective_from)
  const replaces = history.find((p) => p.effective_from === month)
  return (
    <Modal opened onClose={onClose} title="Change pay">
      <form
        noValidate
        onSubmit={form.onSubmit((v) =>
          confirmAction({
            title: replaces ? `Replace the pay for ${formatMonth(month!)}?` : 'Save this pay change?',
            message: replaces ? `${formatKsh(replaces.amount)} ${payBasisLabel(replaces.pay_basis).toLowerCase()} is already set from ${formatMonth(month!)}. Saving replaces it. Approved payrolls do not change.` : undefined,
            confirm: replaces ? 'Replace pay' : 'Save pay change',
            onConfirm: () =>
              save.mutate({
                effective_from: monthStart(v.effective_from)!,
                pay_basis: v.pay_basis as 'gross' | 'net',
                amount: toMoneyString(v.amount)!,
                grade_id: v.grade_id ? Number(v.grade_id) : null,
                step: v.grade_id && v.step !== '' ? Number(v.step) : null,
                reason: orNull(v.reason),
              }),
          }),
        )}
      >
        <Stack gap="sm">
          <DateInput label="From month" description="Pay changes start on the 1st of a month" required valueFormat="MMM YYYY" {...form.getInputProps('effective_from')} />
          <Group grow align="flex-start">
            <Select label="Pay basis" allowDeselect={false} data={PAY_BASES} {...form.getInputProps('pay_basis')} />
            <TextInput label="Amount" required inputMode="decimal" {...form.getInputProps('amount')} />
          </Group>
          <Group grow align="flex-start">
            <Select label="Grade" clearable data={grades.map((g) => ({ value: String(g.id), label: `${g.code} ${g.name}` }))} {...form.getInputProps('grade_id')} />
            <NumberInput label="Step" min={1} allowDecimal={false} disabled={!form.values.grade_id} {...form.getInputProps('step')} />
          </Group>
          <TextInput label="Reason" {...form.getInputProps('reason')} />
          {replaces && (
            <Text size="sm" c="dimmed">
              {formatMonth(month!)} already has a pay entry. Saving replaces it; pick a later month to add a new change instead.
            </Text>
          )}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Save pay change
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function PayTab({ employee }: { employee: Employee }) {
  const { can } = usePermissions()
  const [adding, setAdding] = useState(false)
  const pay = useQuery(employeePayQuery(employee.id))
  const grades = useQuery(gradesQuery())
  const gradeLabel = (id: number | null) => {
    const g = grades.data?.find((x) => x.id === id)
    return g ? g.code : <Dash />
  }
  const columns: DataColumn<EmployeePay>[] = [
    { key: 'from', label: 'Effective from', render: (p) => formatDate(p.effective_from) },
    { key: 'basis', label: 'Basis', render: (p) => payBasisLabel(p.pay_basis) },
    { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} /> },
    { key: 'grade', label: 'Grade', render: (p) => gradeLabel(p.grade_id) },
    { key: 'step', label: 'Step', numeric: true, render: (p) => p.step ?? <Dash /> },
    { key: 'reason', label: 'Reason', render: (p) => p.reason ?? <Dash /> },
  ]
  const rows = [...(pay.data ?? [])].sort((a, b) => b.effective_from.localeCompare(a.effective_from) || b.id - a.id)
  return (
    <Section
      title="Pay history"
      description="Each change takes effect from its date; payroll uses the latest one on or before the pay month."
      loading={pay.isLoading}
      action={
        can('payroll.run') &&
        employee.status === 'active' && (
          <Button size="xs" variant="default" leftSection={<IconPlus size={14} stroke={2} />} onClick={() => setAdding(true)}>
            Change pay
          </Button>
        )
      }
    >
      {rows.length === 0 ? <EmptyState title="No pay set" description="Set this employee's pay so they can be included in payroll." /> : <DataTable caption="Pay history" rows={rows} rowKey={(p) => p.id} columns={columns} minWidth={640} />}
      {adding && <PayModal employee={employee} grades={grades.data ?? []} history={pay.data ?? []} onClose={() => setAdding(false)} />}
    </Section>
  )
}

// ---------------------------------------------------------------- recurring items

function ItemModal({ employee, onClose }: { employee: Employee; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { kind: 'earning' as PayItemKind, name: '', amount: '', taxable: true, reduces_taxable: false, from_month: todayISO() as string | null, to_month: null as string | null },
    validate: {
      name: (v) => (v.trim() ? null : 'Name the item'),
      amount: (v) => (Number(toMoneyString(v)) > 0 ? null : 'Enter an amount above zero'),
      from_month: (v) => (v ? null : 'Choose the first month'),
    },
  })
  const save = useMutation({
    mutationFn: (body: RecurringItemIn) => api<RecurringItem>(`/hr/employees/${employee.id}/items`, { method: 'POST', json: body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: employeeItemsKey(employee.id) })
      notifyOk('Item added')
      onClose()
    },
    onError: notifyError,
  })
  const kind = form.values.kind
  return (
    <Modal opened onClose={onClose} title="Add recurring item">
      <form
        noValidate
        onSubmit={form.onSubmit((v) =>
          confirmAction({
            title: 'Add this recurring item?',
            confirm: 'Add item',
            onConfirm: () =>
              save.mutate({
                kind: v.kind,
                name: v.name.trim(),
                amount: toMoneyString(v.amount)!,
                taxable: v.kind === 'earning' ? v.taxable : false,
                reduces_taxable: v.kind === 'deduction' ? v.reduces_taxable : false,
                relief_type: v.kind === 'relief' ? 'insurance' : null,
                from_month: monthStart(v.from_month)!,
                to_month: monthStart(v.to_month),
              }),
          }),
        )}
      >
        <Stack gap="sm">
          <Group grow align="flex-start">
            <Select label="Kind" allowDeselect={false} data={Object.entries(KIND_LABEL).map(([value, label]) => ({ value, label: value === 'relief' ? 'Insurance relief' : label }))} {...form.getInputProps('kind')} />
            <TextInput label="Name" required placeholder="House allowance" {...form.getInputProps('name')} />
            <TextInput label="Amount" required inputMode="decimal" {...form.getInputProps('amount')} />
          </Group>
          <Group grow align="flex-start">
            <DateInput label="From month" required valueFormat="MMM YYYY" {...form.getInputProps('from_month')} />
            <DateInput label="To month" description="Blank = ongoing" clearable valueFormat="MMM YYYY" {...form.getInputProps('to_month')} />
          </Group>
          {kind === 'earning' && <Switch label="Taxable" {...form.getInputProps('taxable', { type: 'checkbox' })} />}
          {kind === 'deduction' && <Switch label="Reduces taxable pay (e.g. pension)" {...form.getInputProps('reduces_taxable', { type: 'checkbox' })} />}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Add item
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function ItemsTab({ employee }: { employee: Employee }) {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const [adding, setAdding] = useState(false)
  const [ending, setEnding] = useState<RecurringItem | null>(null)
  const items = useQuery(employeeItemsQuery(employee.id))
  const remove = useMutation({
    mutationFn: (id: number) => api(`/hr/items/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: employeeItemsKey(employee.id) })
      notifyOk('Item removed')
    },
    onError: notifyError,
  })
  const columns: DataColumn<RecurringItem>[] = [
    { key: 'name', label: 'Name', render: (i) => i.name },
    { key: 'kind', label: 'Kind', render: (i) => KIND_LABEL[i.kind] },
    { key: 'amount', label: 'Amount', numeric: true, render: (i) => <Money value={i.amount} /> },
    { key: 'from', label: 'From', render: (i) => formatMonth(i.from_month) },
    { key: 'to', label: 'To', render: (i) => (i.to_month ? formatMonth(i.to_month) : 'Ongoing') },
    ...(can('payroll.run')
      ? [
          {
            key: 'actions',
            label: 'Actions',
            hideLabel: true,
            render: (i: RecurringItem) => (
              <Group gap={4} wrap="nowrap" justify="flex-end">
                <Tooltip label="End from a month">
                  <ActionIcon variant="subtle" color="gray" aria-label={`End ${i.name}`} onClick={() => setEnding(i)}>
                    <IconCalendarOff size={16} stroke={1.75} />
                  </ActionIcon>
                </Tooltip>
                <Tooltip label="Remove item">
                  <ActionIcon
                    variant="subtle"
                    color="red"
                    aria-label={`Remove ${i.name}`}
                    onClick={() =>
                      confirmAction({
                        title: `Remove ${i.name}?`,
                        message: 'Only for an item entered by mistake: draft payroll runs drop it now. An item already paid in an approved payroll cannot be removed; end it from a month instead.',
                        confirm: 'Remove item',
                        danger: true,
                        onConfirm: () => remove.mutate(i.id),
                      })
                    }
                  >
                    <IconTrash size={16} stroke={1.75} />
                  </ActionIcon>
                </Tooltip>
              </Group>
            ),
          },
        ]
      : []),
  ]
  return (
    <Section
      title="Recurring items"
      description="Allowances, deductions and reliefs added to this employee's pay every month in range."
      loading={items.isLoading}
      action={
        can('payroll.run') &&
        employee.status === 'active' && (
          <Button size="xs" variant="default" leftSection={<IconPlus size={14} stroke={2} />} onClick={() => setAdding(true)}>
            Add item
          </Button>
        )
      }
    >
      {(items.data ?? []).length === 0 ? <EmptyState title="No recurring items" description="Housing allowance, SACCO deductions and similar go here." /> : <DataTable caption="Recurring items" rows={items.data ?? []} rowKey={(i) => i.id} columns={columns} minWidth={640} />}
      {adding && <ItemModal employee={employee} onClose={() => setAdding(false)} />}
      {ending && <EndItemModal employee={employee} item={ending} onClose={() => setEnding(null)} />}
    </Section>
  )
}

/** Stop a recurring item: it is paid up to and including the chosen month (its `to_month`). */
function EndItemModal({ employee, item, onClose }: { employee: Employee; item: RecurringItem; onClose: () => void }) {
  const qc = useQueryClient()
  const [last, setLast] = useState<string | null>(item.to_month ?? todayISO())
  const save = useMutation({
    mutationFn: (to_month: string) => api<RecurringItem>(`/hr/items/${item.id}`, { method: 'PATCH', json: { to_month } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: employeeItemsKey(employee.id) })
      notifyOk('Item end month saved')
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title={`End ${item.name}`}>
      <Stack gap="sm">
        <DateInput
          label="Last month paid"
          description="Paid up to and including this month; payroll runs after it leave the item out."
          required
          valueFormat="MMM YYYY"
          minDate={item.from_month}
          value={last}
          onChange={(v) => setLast(v ? String(v) : null)}
        />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            Cancel
          </Button>
          <Button
            disabled={!last}
            loading={save.isPending}
            onClick={() =>
              confirmAction({
                title: `End ${item.name}?`,
                message: `${item.name} is last paid in ${formatMonth(monthStart(last)!)}.`,
                confirm: 'End item',
                onConfirm: () => save.mutate(monthStart(last)!),
              })
            }
          >
            End item
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}

// ---------------------------------------------------------------- loans

function LoanModal({ employee, onClose }: { employee: Employee; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { kind: 'loan' as 'loan' | 'advance', principal: '', instalment: '', start_month: todayISO() as string | null, opening_recovered: '', notes: '' },
    validate: {
      principal: (v) => (Number(toMoneyString(v)) > 0 ? null : 'Enter the amount lent'),
      instalment: (v, all) => (all.kind === 'advance' || (Number(toMoneyString(v)) > 0) ? null : 'Enter the monthly instalment'),
      opening_recovered: (v) => (!v.trim() || toMoneyString(v) ? null : 'Enter an amount'),
      start_month: (v) => (v ? null : 'Choose the first recovery month'),
    },
  })
  const save = useMutation({
    mutationFn: (body: EmployeeLoanIn) => api<EmployeeLoan>(`/hr/employees/${employee.id}/loans`, { method: 'POST', json: body }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: employeeLoansKey(employee.id) })
      notifyOk('Loan recorded')
      onClose()
    },
    onError: notifyError,
  })
  const advance = form.values.kind === 'advance'
  return (
    <Modal opened onClose={onClose} title="Add loan or advance">
      <form
        noValidate
        onSubmit={form.onSubmit((v) =>
          confirmAction({
            title: `Record this ${v.kind}?`,
            confirm: 'Record',
            onConfirm: () =>
              save.mutate({
                kind: v.kind,
                principal: toMoneyString(v.principal)!,
                instalment: v.kind === 'loan' ? toMoneyString(v.instalment) : null,
                start_month: monthStart(v.start_month)!,
                opening_recovered: toMoneyString(v.opening_recovered) ?? '0.00',
                notes: orNull(v.notes),
              }),
          }),
        )}
      >
        <Stack gap="sm">
          <Group grow align="flex-start">
            <Select label="Type" allowDeselect={false} data={[{ value: 'loan', label: 'Loan' }, { value: 'advance', label: 'Salary advance' }]} {...form.getInputProps('kind')} />
            <TextInput label="Amount lent" required inputMode="decimal" {...form.getInputProps('principal')} />
          </Group>
          <Group grow align="flex-start">
            {!advance && <TextInput label="Monthly instalment" required inputMode="decimal" {...form.getInputProps('instalment')} />}
            <DateInput label="First recovery month" required valueFormat="MMM YYYY" {...form.getInputProps('start_month')} />
          </Group>
          {!advance && <TextInput label="Already recovered" description="For a loan that started before TenMS" inputMode="decimal" {...form.getInputProps('opening_recovered')} />}
          {advance && <Text size="xs" c="dimmed">A salary advance is recovered in full in its first month.</Text>}
          <TextInput label="Notes" {...form.getInputProps('notes')} />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Record
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function LoansTab({ employee }: { employee: Employee }) {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const [adding, setAdding] = useState(false)
  const loans = useQuery(employeeLoansQuery(employee.id))
  const writeOff = useMutation({
    mutationFn: (id: number) => api<EmployeeLoan>(`/hr/loans/${id}/write-off`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: employeeLoansKey(employee.id) })
      notifyOk('Balance written off')
    },
    onError: notifyError,
  })
  const columns: DataColumn<EmployeeLoan>[] = [
    { key: 'kind', label: 'Type', render: (l) => (l.kind === 'advance' ? 'Advance' : 'Loan') },
    { key: 'start', label: 'Starts', render: (l) => formatMonth(l.start_month) },
    { key: 'principal', label: 'Lent', numeric: true, render: (l) => <Money value={l.principal} /> },
    { key: 'instalment', label: 'Instalment', numeric: true, render: (l) => <Money value={l.instalment} /> },
    { key: 'recovered', label: 'Recovered', numeric: true, render: (l) => <Money value={l.recovered} /> },
    { key: 'balance', label: 'Balance', numeric: true, render: (l) => <Money value={l.balance} /> },
    { key: 'status', label: 'Status', render: (l) => <StatusBadge status={l.status} label={l.status === 'written_off' ? 'Written off' : l.status === 'cleared' ? 'Cleared' : undefined} /> },
    ...(can('payroll.approve')
      ? [
          {
            key: 'actions',
            label: 'Actions',
            hideLabel: true,
            render: (l: EmployeeLoan) =>
              l.status === 'active' ? (
                <Button
                  size="compact-xs"
                  variant="default"
                  color="red"
                  onClick={() => confirmAction({ title: 'Write off this balance?', message: `The remaining ${formatKsh(l.balance)} is no longer recovered through payroll.`, confirm: 'Write off', danger: true, onConfirm: () => writeOff.mutate(l.id) })}
                >
                  Write off
                </Button>
              ) : null,
          },
        ]
      : []),
  ]
  return (
    <Section
      title="Loans and advances"
      description="Instalments are deducted automatically in each payroll run until the balance is cleared."
      loading={loans.isLoading}
      action={
        can('payroll.run') &&
        employee.status === 'active' && (
          <Button size="xs" variant="default" leftSection={<IconPlus size={14} stroke={2} />} onClick={() => setAdding(true)}>
            Add loan
          </Button>
        )
      }
    >
      {(loans.data ?? []).length === 0 ? <EmptyState title="No loans or advances" description="Staff loans and salary advances recorded here are recovered through payroll." /> : <DataTable caption="Loans" rows={loans.data ?? []} rowKey={(l) => l.id} columns={columns} minWidth={800} />}
      {adding && <LoanModal employee={employee} onClose={() => setAdding(false)} />}
    </Section>
  )
}
