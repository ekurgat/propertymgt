import { Alert, Badge, Button, Checkbox, Group, TextInput, Modal, SegmentedControl, Select, Skeleton, Stack, Tabs, Text, Tooltip } from '@mantine/core'
import { IconCash, IconCheck, IconFileText, IconListDetails, IconMail, IconPencil, IconPlayerSkipForward, IconPrinter, IconRefresh, IconRotate, IconUserPlus } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api, apiBlob, type BlobResult } from '../../api/client'
import { formatDate } from '../../dates'
import type { PayMethod, PayrollLine, PayrollRun, PayrollRunDetail, PayslipEmailOut, MarkPaidOut } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, Money, PageHeader, PdfPreviewModal, SectionCard, StatusBadge, type DataColumn } from '../../ui'
import { confirmAction } from '../../ui/confirm'
import { downloadBlob } from '../../ui/tableExport'
import { PAY_METHODS, employeesQuery, payMethodLabel, propertiesQuery } from '../hr/hrQueries'
import { LineItemsModal } from './LineItemsModal'
import { invalidateLoans, invalidateRuns, kindLabel, lineName, linePayMethod, monthLabel, payrollError, runQuery } from './payrollQueries'

type Act = (fn: () => Promise<unknown>, done?: string, loans?: boolean) => void

/** Warnings the server puts on a line's snapshot, shown as badges next to the employee. */
const LINE_WARNINGS: Record<string, { label: string; hint: string }> = {
  no_pay_set: { label: 'No pay set', hint: 'This employee has no basic pay for this month. Add a pay change on their Pay tab, then refresh.' },
  disability_cert_expired: {
    label: 'Disability cert expired',
    hint: 'The disability exemption certificate expired before this month, so PAYE is charged in full. Update the expiry date on the employee, then refresh.',
  },
}

// ---------------------------------------------------------------- lines

function LinesTab({ run, canEdit, act }: { run: PayrollRunDetail; canEdit: boolean; act: Act }) {
  const [editing, setEditing] = useState<number | null>(null)
  const editLine = run.lines.find((l) => l.id === editing) ?? null
  const columns: DataColumn<PayrollLine>[] = [
    {
      key: 'employee',
      label: 'Employee',
      render: (l) => (
        <Group gap={6} wrap="nowrap">
          <span>{lineName(l)}</span>
          {l.skipped && <Badge size="xs" variant="light" color="gray">Skipped</Badge>}
          {l.low_net_warning && !l.skipped && (
            <Tooltip label="Net pay is low compared to gross">
              <Badge size="xs" variant="light" color="orange">Low net</Badge>
            </Tooltip>
          )}
          {l.warnings.map((w) => {
            const known = LINE_WARNINGS[w]
            return (
              <Tooltip key={w} label={known?.hint ?? w}>
                <Badge size="xs" variant="light" color="red">{known?.label ?? w}</Badge>
              </Tooltip>
            )
          })}
        </Group>
      ),
    },
    { key: 'days', label: 'Days', numeric: true, render: (l) => (l.days_worked === null ? <Dash /> : String(l.days_worked)) },
    { key: 'basic', label: 'Basic', numeric: true, render: (l) => <Money value={l.basic} /> },
    { key: 'gross', label: 'Gross', numeric: true, render: (l) => <Money value={l.gross} /> },
    { key: 'nssf', label: 'NSSF', numeric: true, render: (l) => <Money value={l.nssf} /> },
    { key: 'shif', label: 'SHIF', numeric: true, render: (l) => <Money value={l.shif} /> },
    { key: 'levy', label: 'Levy', numeric: true, render: (l) => <Money value={l.levy} /> },
    { key: 'paye', label: 'PAYE', numeric: true, render: (l) => <Money value={l.paye} /> },
    { key: 'deductions', label: 'Deductions', numeric: true, render: (l) => <Money value={l.total_deductions} /> },
    { key: 'net', label: 'Net', numeric: true, render: (l) => <Money value={l.net} /> },
    ...(canEdit
      ? [
          {
            key: 'actions',
            label: 'Actions',
            hideLabel: true,
            render: (l: PayrollLine) => (
              <Group gap={4} wrap="nowrap" justify="flex-end">
                {!l.skipped && (
                  <Button size="compact-xs" variant="default" aria-label={`Edit items for ${lineName(l)}`} leftSection={<IconPencil size={13} stroke={2} />} onClick={() => setEditing(l.id)}>
                    Edit items
                  </Button>
                )}
                <Button
                  size="compact-xs"
                  variant="default"
                  aria-label={`${l.skipped ? 'Restore' : 'Skip'} ${lineName(l)}`}
                  leftSection={<IconPlayerSkipForward size={13} stroke={2} />}
                  onClick={() =>
                    confirmAction({
                      title: l.skipped ? 'Restore this employee?' : 'Skip this employee?',
                      message: l.skipped ? `${lineName(l)} is paid in this run again.` : `${lineName(l)} is left out of this run: no pay, no payslip.`,
                      confirm: l.skipped ? 'Restore employee' : 'Skip employee',
                      danger: !l.skipped,
                      onConfirm: () => act(() => api(`/payroll/lines/${l.id}`, { method: 'PATCH', json: { skipped: !l.skipped } })),
                    })
                  }
                >
                  {l.skipped ? 'Restore' : 'Skip'}
                </Button>
              </Group>
            ),
          } satisfies DataColumn<PayrollLine>,
        ]
      : []),
  ]
  return (
    <>
      {run.lines.length === 0 ? (
        <EmptyState title="No employees on this run" description={run.kind === 'supplementary' ? 'Add the employees to pay in this supplementary run.' : 'Employees with pay set up appear here.'} />
      ) : (
        <DataTable caption="Payroll lines" rows={run.lines} rowKey={(l) => l.id} columns={columns} minWidth={1000} rowTint={(l) => (l.low_net_warning && !l.skipped ? 'orange' : undefined)} />
      )}
      {editLine && <LineItemsModal runId={run.id} line={editLine} onClose={() => setEditing(null)} />}
    </>
  )
}

function AddEmployee({ run, act }: { run: PayrollRunDetail; act: Act }) {
  const [employee, setEmployee] = useState<string | null>(null)
  const employees = useQuery(employeesQuery({ status: 'active' }))
  const onRun = new Set(run.lines.map((l) => l.employee_id))
  const options = (employees.data ?? []).filter((e) => !onRun.has(e.id)).map((e) => ({ value: String(e.id), label: `${e.number} ${e.full_name}` }))
  return (
    <Group gap="xs" align="flex-end" px="md" py="sm">
      <Select label="Add employee" size="xs" w={260} searchable placeholder="Choose an employee" data={options} value={employee} onChange={setEmployee} />
      <Button
        size="xs"
        variant="default"
        leftSection={<IconUserPlus size={14} stroke={2} />}
        disabled={!employee}
        onClick={() =>
          confirmAction({
            title: 'Add this employee to the run?',
            message: 'Their pay is calculated for this supplementary run.',
            confirm: 'Add employee',
            onConfirm: () => {
              act(() => api(`/payroll/runs/${run.id}/lines`, { method: 'POST', json: { employee_id: Number(employee) } }))
              setEmployee(null)
            },
          })
        }
      >
        Add to run
      </Button>
    </Group>
  )
}

// ---------------------------------------------------------------- payslips

const PAY_FILTER = [{ value: 'all', label: 'All' }, ...PAY_METHODS.map((m) => ({ value: m.value, label: m.label }))]

function PrintAllModal({ runId, onClose, onPreview }: { runId: number; onClose: () => void; onPreview: (path: string) => void }) {
  const [perPage, setPerPage] = useState('1')
  const [method, setMethod] = useState('all')
  const [property, setProperty] = useState<string | null>(null)
  const properties = useQuery(propertiesQuery())
  return (
    <Modal opened onClose={onClose} title="Print payslips">
      <Stack gap="sm">
        <div>
          <Text size="sm" fw={500} mb={4}>
            Payslips per page
          </Text>
          <SegmentedControl fullWidth value={perPage} onChange={setPerPage} data={[{ value: '1', label: '1 per page' }, { value: '2', label: '2 per page' }]} />
        </div>
        <div>
          <Text size="sm" fw={500} mb={4}>
            Pay method
          </Text>
          <SegmentedControl fullWidth value={method} onChange={setMethod} data={PAY_FILTER} />
        </div>
        <Select label="Property" clearable placeholder="All properties" data={(properties.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))} value={property} onChange={setProperty} />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={() => onPreview(`/payroll/runs/${runId}/payslips?per_page=${perPage}${method === 'all' ? '' : `&pay_method=${method}`}${property ? `&property_id=${property}` : ''}`)}>Preview</Button>
        </Group>
      </Stack>
    </Modal>
  )
}

function PayslipsTab({ run, fail, canEmail }: { run: PayrollRunDetail; fail: (e: unknown) => void; canEmail: boolean }) {
  const [printing, setPrinting] = useState(false)
  const [preview, setPreview] = useState<{ title: string; path: string; filename: string } | null>(null)
  const [sent, setSent] = useState<PayslipEmailOut | null>(null)
  const qc = useQueryClient()
  const email = useMutation({
    mutationFn: (resend: boolean) => api<PayslipEmailOut>(`/payroll/runs/${run.id}/email-payslips${resend ? '?resend=true' : ''}`, { method: 'POST' }),
    onSuccess: (r) => {
      setSent(r)
      invalidateRuns(qc, run.id)
    },
    onError: fail,
  })
  const rows = run.lines.filter((l) => !l.skipped)
  const columns: DataColumn<PayrollLine>[] = [
    { key: 'number', label: 'Number', render: (l) => String(l.snapshot.number ?? '') || <Dash /> },
    { key: 'employee', label: 'Employee', render: (l) => lineName(l) },
    { key: 'method', label: 'Pay method', render: (l) => payMethodLabel(linePayMethod(l)) },
    { key: 'net', label: 'Net', numeric: true, render: (l) => <Money value={l.net} /> },
    {
      key: 'view',
      label: 'Payslip',
      hideLabel: true,
      render: (l) => (
        <Button
          size="compact-xs"
          variant="default"
          aria-label={`Payslip for ${lineName(l)}`}
          leftSection={<IconFileText size={13} stroke={2} />}
          onClick={() => setPreview({ title: `Payslip: ${lineName(l)}`, path: `/payroll/lines/${l.id}/payslip`, filename: `Payslip-${String(l.snapshot.number ?? l.id)}.pdf` })}
        >
          View
        </Button>
      ),
    },
  ]
  return (
    <SectionCard
      flush
      title="Payslips"
      description="Print, preview or email the payslips of this approved run."
      actions={
        <>
          <Button size="xs" variant="default" leftSection={<IconPrinter size={14} stroke={2} />} onClick={() => setPrinting(true)}>
            Print all
          </Button>
          {canEmail && (
            <Button
              size="xs"
              variant="default"
              leftSection={<IconMail size={14} stroke={2} />}
              loading={email.isPending}
              onClick={() =>
                confirmAction({
                  title: 'Email payslips?',
                  message: 'Each employee with an email address receives their payslip as a PDF. Employees already emailed for this run are skipped.',
                  confirm: 'Send payslips',
                  onConfirm: () => email.mutate(false),
                })
              }
            >
              Email payslips
            </Button>
          )}
        </>
      }
    >
      {sent && (
        <Alert color="green" variant="light" m="md">
          <Group gap="sm" justify="space-between" wrap="nowrap">
            <span>
              {sent.queued} queued, {sent.skipped} already sent. Skipped, no email: {sent.skipped_no_email}.
              {sent.sending_later > 0 && ` ${sent.sending_later} will be sent later by the email job.`}
            </span>
            {sent.skipped > 0 && canEmail && (
              <Button
                size="compact-xs"
                variant="default"
                onClick={() =>
                  confirmAction({
                    title: 'Send payslips again?',
                    message: `The ${sent.skipped} employee${sent.skipped === 1 ? '' : 's'} already emailed receive their payslip a second time.`,
                    confirm: 'Resend payslips',
                    danger: true,
                    onConfirm: () => email.mutate(true),
                  })
                }
              >
                Resend to all
              </Button>
            )}
          </Group>
        </Alert>
      )}
      {rows.length === 0 ? <EmptyState title="No payslips" description="Every employee is skipped in this run." /> : <DataTable caption="Payslips" rows={rows} rowKey={(l) => l.id} columns={columns} minWidth={640} />}
      {printing && (
        <PrintAllModal
          runId={run.id}
          onClose={() => setPrinting(false)}
          onPreview={(path) => {
            setPrinting(false)
            setPreview({ title: `Payslips ${monthLabel(run.year, run.month)}`, path, filename: `Payslips-${run.year}-${String(run.month).padStart(2, '0')}.pdf` })
          }}
        />
      )}
      {preview && <PdfPreviewModal opened onClose={() => setPreview(null)} title={preview.title} path={preview.path} filename={preview.filename} />}
    </SectionCard>
  )
}

// ---------------------------------------------------------------- payments

interface MethodRow {
  method: PayMethod
  label: string
  lines: PayrollLine[]
  net: string
  unpaid: number
}

function PaymentsTab({ run, act, canApprove }: { run: PayrollRunDetail; act: Act; canApprove: boolean }) {
  const [pdf, setPdf] = useState<{ title: string; path: string; filename: string; load: () => Promise<BlobResult> } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [reference, setReference] = useState('')
  const [selected, setSelected] = useState<Set<number>>(new Set())
  const ref = reference.trim() || undefined
  const payable = run.lines.filter((l) => !l.skipped && Number(l.net) > 0)
  const rows: MethodRow[] = useMemo(
    () =>
      PAY_METHODS.map((m) => {
        const lines = run.lines.filter((l) => !l.skipped && Number(l.net) > 0 && linePayMethod(l) === m.value)
        const cents = lines.reduce((s, l) => s + Math.round(Number(l.net) * 100), 0)
        return { method: m.value, label: m.label, lines, net: (cents / 100).toFixed(2), unpaid: lines.filter((l) => !l.paid_at).length }
      }),
    [run.lines],
  )
  const download = async (m: MethodRow, format: 'csv' | 'xlsx') => {
    try {
      setError(null)
      const { blob, filename } = await apiBlob(`/payroll/runs/${run.id}/payment-list?method=${m.method}&format=${format}`)
      downloadBlob(blob, filename ?? `payroll-${run.year}-${String(run.month).padStart(2, '0')}-${m.method}.${format}`)
    } catch (e) {
      setError(payrollError(e, run.lines))
    }
  }
  // The PDF is fetched first so a missing-payment-details error can name the employees; the modal then shows the fetched file.
  const openPdf = async (m: MethodRow) => {
    const path = `/payroll/runs/${run.id}/payment-list?method=${m.method}&format=pdf`
    try {
      setError(null)
      const result = await apiBlob(path)
      setPdf({ title: `${m.label} payroll ${monthLabel(run.year, run.month)}`, path, filename: `Payroll-${run.year}-${String(run.month).padStart(2, '0')}-${m.method}.pdf`, load: () => Promise.resolve(result) })
    } catch (e) {
      setError(payrollError(e, run.lines))
    }
  }
  const markSelected = () => {
    const ids = [...selected].filter((id) => payable.some((l) => l.id === id && !l.paid_at))
    confirmAction({
      title: 'Mark selected lines as paid?',
      message: `${ids.length} employee${ids.length === 1 ? '' : 's'} will be recorded as paid${ref ? ` with reference ${ref}` : ''}.`,
      confirm: 'Mark selected paid',
      onConfirm: () => {
        act(() => api<MarkPaidOut>(`/payroll/runs/${run.id}/mark-paid`, { method: 'POST', json: { line_ids: ids, ...(ref && { reference: ref }) } }), 'Marked as paid')
        setSelected(new Set())
      },
    })
  }
  const lineColumns: DataColumn<PayrollLine>[] = [
    ...(canApprove
      ? [
          {
            key: 'pick',
            label: 'Select',
            hideLabel: true,
            render: (l: PayrollLine) => (
              <Checkbox
                aria-label={`Select ${lineName(l)}`}
                disabled={Boolean(l.paid_at)}
                checked={selected.has(l.id)}
                onChange={(e) => {
                  const next = new Set(selected)
                  if (e.currentTarget.checked) next.add(l.id)
                  else next.delete(l.id)
                  setSelected(next)
                }}
              />
            ),
          } satisfies DataColumn<PayrollLine>,
        ]
      : []),
    { key: 'employee', label: 'Employee', render: (l) => lineName(l) },
    { key: 'method', label: 'Pay method', render: (l) => payMethodLabel(linePayMethod(l)) },
    { key: 'net', label: 'Net pay', numeric: true, render: (l) => <Money value={l.net} /> },
    { key: 'paid', label: 'Paid', render: (l) => (l.paid_at ? formatDate(l.paid_at.slice(0, 10)) : <Dash />) },
  ]
  const columns: DataColumn<MethodRow>[] = [
    { key: 'method', label: 'Pay method', render: (m) => m.label },
    { key: 'count', label: 'Employees', numeric: true, render: (m) => String(m.lines.length) },
    { key: 'net', label: 'Net pay', numeric: true, render: (m) => <Money value={m.net} /> },
    { key: 'unpaid', label: 'Not yet paid', numeric: true, render: (m) => String(m.unpaid) },
    {
      key: 'lists',
      label: 'Payment list',
      render: (m) => (
        <Group gap={4} wrap="nowrap">
          <Button size="compact-xs" variant="default" aria-label={`Download ${m.label} CSV`} disabled={m.lines.length === 0} onClick={() => void download(m, 'csv')}>
            CSV
          </Button>
          <Button size="compact-xs" variant="default" aria-label={`Download ${m.label} Excel`} disabled={m.lines.length === 0} onClick={() => void download(m, 'xlsx')}>
            Excel
          </Button>
          <Button
            size="compact-xs"
            variant="default"
            aria-label={`Download ${m.label} PDF`}
            disabled={m.lines.length === 0}
            onClick={() => void openPdf(m)}
          >
            PDF
          </Button>
        </Group>
      ),
    },
    ...(canApprove
      ? [
          {
            key: 'paid',
            label: 'Mark paid',
            hideLabel: true,
            render: (m: MethodRow) => (
              <Button
                size="compact-xs"
                variant="light"
                aria-label={`Mark ${m.label} paid`}
                leftSection={<IconCheck size={13} stroke={2} />}
                disabled={m.unpaid === 0}
                onClick={() =>
                  confirmAction({
                    title: `Mark ${m.label} payments as paid?`,
                    message: `${m.unpaid} employee${m.unpaid === 1 ? '' : 's'} paid by ${m.label} will be recorded as paid${ref ? ` with reference ${ref}` : ''}.`,
                    confirm: 'Mark paid',
                    onConfirm: () => act(() => api<MarkPaidOut>(`/payroll/runs/${run.id}/mark-paid`, { method: 'POST', json: { method: m.method, ...(ref && { reference: ref }) } }), 'Marked as paid'),
                  })
                }
              >
                Mark paid
              </Button>
            ),
          } satisfies DataColumn<MethodRow>,
        ]
      : []),
  ]
  return (
    <SectionCard flush title="Payments" description="Download the list to upload to M-Pesa or the bank, or to pay cash, then mark it paid.">
      {error && (
        <Alert color="red" variant="light" m="md">
          {error}
        </Alert>
      )}
      {canApprove && (
        <Group px="md" py="sm" align="flex-end" gap="sm">
          <TextInput label="Payment reference" description="Optional: M-Pesa or bank batch reference, kept with the paid lines." size="xs" w={320} maxLength={100} value={reference} onChange={(e) => setReference(e.currentTarget.value)} />
        </Group>
      )}
      <DataTable caption="Payments by method" rows={rows} rowKey={(m) => m.method} columns={columns} minWidth={720} pageSize={0} exportable={false} numbered={false} />
      <Group px="md" py="sm" justify="space-between">
        <Text size="sm" fw={600}>
          Pay individual employees
        </Text>
        {canApprove && (
          <Button size="xs" variant="light" leftSection={<IconCheck size={14} stroke={2} />} disabled={selected.size === 0} onClick={markSelected}>
            Mark selected paid
          </Button>
        )}
      </Group>
      <DataTable caption="Payments by employee" rows={payable} rowKey={(l) => l.id} columns={lineColumns} minWidth={640} exportable={false} />
      {pdf && <PdfPreviewModal opened onClose={() => setPdf(null)} title={pdf.title} path={pdf.path} filename={pdf.filename} load={pdf.load} />}
    </SectionCard>
  )
}

// ---------------------------------------------------------------- page

export function PayrollRunPage() {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const id = Number(useParams().id)
  const [tab, setTab] = useState<string | null>('lines')
  const [error, setError] = useState<string | null>(null)
  const { data: run, isError, isLoading } = useQuery(runQuery(id))

  const write = useMutation({
    mutationFn: ({ fn }: { fn: () => Promise<unknown>; done?: string; loans?: boolean }) => fn(),
    onSuccess: (_, v) => {
      setError(null)
      invalidateRuns(qc, id)
      if (v.loans) invalidateLoans(qc)
      if (v.done) notifyOk(v.done)
    },
    onError: (e) => setError(payrollError(e, run?.lines)),
  })
  const act: Act = (fn, done, loans) => write.mutate({ fn, done, loans })

  if (isError)
    return (
      <>
        <PageHeader title="Payroll run" back={{ to: '/payroll', label: 'Payroll' }} />
        <Alert color="red" variant="light">
          Payroll run not found.
        </Alert>
      </>
    )

  const draft = run?.status === 'draft'
  const canRun = can('payroll.run')
  const canApprove = can('payroll.approve')
  const post = (action: string) => () => api<PayrollRun>(`/payroll/runs/${id}/${action}`, { method: 'POST' })
  const totals = run?.totals as { headcount?: number; gross?: string; net?: string } | null | undefined

  return (
    <div className="tenms-dense">
      <PageHeader
        back={{ to: '/payroll', label: 'Payroll' }}
        title={run ? `${monthLabel(run.year, run.month)} payroll` : <Skeleton height={28} width={240} radius="sm" />}
        description={
          run && (
            <span className="tenms-meta">
              <span>{kindLabel(run.kind)}{run.kind === 'supplementary' ? ` ${run.sequence}` : ''}</span>
              <StatusBadge status={run.status} />
              {totals?.headcount !== undefined && <span>{totals.headcount} employees</span>}
              {totals?.gross && (
                <span>
                  Gross <Money value={totals.gross} />
                </span>
              )}
              {totals?.net && (
                <span>
                  Net <Money value={totals.net} />
                </span>
              )}
            </span>
          )
        }
        actions={
          run && (
            <>
              {draft && canRun && (
                <Button
                  variant="default"
                  leftSection={<IconRefresh size={16} stroke={2} />}
                  onClick={() =>
                    confirmAction({
                      title: 'Refresh this draft?',
                      message: 'Pay is recalculated from the latest pay, items and loans. Items you added to this run are kept.',
                      confirm: 'Refresh draft',
                      onConfirm: () => act(post('refresh'), 'Draft refreshed'),
                    })
                  }
                >
                  Refresh
                </Button>
              )}
              {draft && canApprove && (
                <Button
                  leftSection={<IconCheck size={16} stroke={2} />}
                  onClick={() =>
                    confirmAction({
                      title: 'Approve this payroll run?',
                      message: 'The figures are frozen, loan balances are updated and payslips become available. You can reopen it until payments are recorded.',
                      confirm: 'Approve run',
                      onConfirm: () => act(post('approve'), 'Payroll approved', true),
                    })
                  }
                >
                  Approve
                </Button>
              )}
              {run.status === 'approved' && canApprove && !run.lines.some((l) => l.paid_at) && (
                <Button
                  variant="default"
                  color="red"
                  leftSection={<IconRotate size={16} stroke={2} />}
                  onClick={() =>
                    confirmAction({
                      title: 'Reopen this payroll run?',
                      message: 'The run goes back to draft and loan balances are restored.',
                      confirm: 'Reopen run',
                      danger: true,
                      onConfirm: () => act(post('reopen'), 'Payroll reopened', true),
                    })
                  }
                >
                  Reopen
                </Button>
              )}
            </>
          )
        }
      />
      {error && (
        <Alert color="red" variant="light" mb="sm" withCloseButton onClose={() => setError(null)}>
          {error}
        </Alert>
      )}
      {isLoading && <Skeleton height={120} />}
      {run && (
        <Tabs value={tab} onChange={setTab} keepMounted={false}>
          <Tabs.List mb="sm" style={{ flexWrap: 'wrap' }}>
            <Tabs.Tab value="lines" leftSection={<IconListDetails size={16} stroke={1.75} aria-hidden />}>
              Lines
            </Tabs.Tab>
            {!draft && (
              <>
                <Tabs.Tab value="payslips" leftSection={<IconFileText size={16} stroke={1.75} aria-hidden />}>
                  Payslips
                </Tabs.Tab>
                <Tabs.Tab value="payments" leftSection={<IconCash size={16} stroke={1.75} aria-hidden />}>
                  Payments
                </Tabs.Tab>
              </>
            )}
          </Tabs.List>
          <Tabs.Panel value="lines">
            <SectionCard flush title="Payroll lines" description={draft ? 'A draft: review each employee, adjust items, skip anyone not to be paid, then approve.' : 'Approved figures are frozen. Reopen the run to change them.'}>
              {draft && canRun && run.kind === 'supplementary' && <AddEmployee run={run} act={act} />}
              <LinesTab run={run} canEdit={draft && canRun} act={act} />
            </SectionCard>
          </Tabs.Panel>
          {!draft && (
            <>
              <Tabs.Panel value="payslips">
                <PayslipsTab run={run} fail={(e) => setError(payrollError(e, run.lines))} canEmail={canApprove} />
              </Tabs.Panel>
              <Tabs.Panel value="payments">
                <PaymentsTab run={run} act={act} canApprove={canApprove} />
              </Tabs.Panel>
            </>
          )}
        </Tabs>
      )}
    </div>
  )
}
