import { Alert, Anchor, Button, FileInput, Group, SimpleGrid, Stack, Text } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { IconDownload, IconFileImport, IconFileSpreadsheet } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState } from 'react'
import { formatMonth, todayISO } from '../../dates'
import { ApiError, api } from '../../api/client'
import type { EmployeeImport, EmployeeImportRow } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { formatKsh, toSignedMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { confirmAction } from '../../ui/confirm'
import { friendlyError } from '../auth/errors'
import { plural } from '../payments/payments'

/** Served with the session cookie, so a plain download link works. */
export const EMPLOYEE_TEMPLATE_URL = '/api/hr/import/template'

/** "full_name" -> "Full name" */
const columnLabel = (c: string) => {
  const t = c.replace(/_/g, ' ')
  return t.charAt(0).toUpperCase() + t.slice(1)
}

const ERROR_LABELS: Record<string, string> = {
  required: 'required',
  invalid: 'not a valid value',
  duplicate_in_file: 'appears on an earlier row',
  unknown_property: 'not one of your properties',
  unknown_grade: 'not a grade in your salary scale',
  amount_outside_grade: 'outside the grade range',
  invalid_year: 'not a valid year',
  invalid_phone: 'not a valid Kenyan phone number',
  invalid_kra_pin: 'must be 11 characters, like A123456789Z',
  kra_pin_taken: 'already used by another employee',
  id_number_taken: 'already used by another employee',
  mpesa_number_required: 'needed to pay by M-Pesa',
  bank_details_required: 'bank, account number and account name are needed to pay by bank',
  instalment_exceeds_principal: 'more than the amount lent',
  opening_recovered_exceeds_principal: 'must be less than the amount lent',
}
const rowErrorText = (e: { field: string; code: string }) => `${columnLabel(e.field)}: ${ERROR_LABELS[e.code] ?? e.code.replace(/_/g, ' ')}`

/** A money cell as typed in the file: formatted when it parses, else the raw text. */
function CellMoney({ value }: { value: string | null | undefined }) {
  if (!value) return <Dash />
  const m = toSignedMoneyString(value)
  return <>{m ? formatKsh(m).replace(/^KSh\s*/, '') : value}</>
}

const text = (v: string | null | undefined) => v ?? <Dash />

const rowColumns: DataColumn<EmployeeImportRow>[] = [
  { key: 'line', label: 'Row', render: (r) => <RowKey>Row {r.line}</RowKey> },
  {
    key: 'check',
    label: 'Check',
    render: (r) =>
      r.errors.length ? (
        <Stack gap={2} align="flex-start">
          <StatusBadge status="invalid" />
          {r.errors.map((e) => (
            <Text key={`${e.field}-${e.code}`} size="xs" c="red">
              {rowErrorText(e)}
            </Text>
          ))}
        </Stack>
      ) : (
        <StatusBadge status="ready" />
      ),
  },
  { key: 'name', label: 'Name', render: (r) => text(r.data.full_name) },
  { key: 'start', label: 'Start date', render: (r) => text(r.data.start_date) },
  { key: 'property', label: 'Property', render: (r) => text(r.data.property) },
  { key: 'pay', label: 'Pay method', render: (r) => text(r.data.pay_method) },
  { key: 'basis', label: 'Basis', render: (r) => text(r.data.pay_basis) },
  { key: 'amount', label: 'Amount', numeric: true, render: (r) => <CellMoney value={r.data.amount} /> },
  { key: 'grade', label: 'Grade', render: (r) => text(r.data.grade) },
  { key: 'ytd', label: 'YTD gross', numeric: true, hideOnMobile: true, render: (r) => <CellMoney value={r.data.ytd_gross} /> },
  { key: 'loan', label: 'Loan', numeric: true, hideOnMobile: true, render: (r) => <CellMoney value={r.data.loan_principal} /> },
  { key: 'advance', label: 'Advance', numeric: true, hideOnMobile: true, render: (r) => <CellMoney value={r.data.advance_outstanding} /> },
]

function UploadCard({ primary, onUploaded }: { primary: boolean; onUploaded: (imp: EmployeeImport) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const upload = useMutation({
    mutationFn: (f: File) => {
      const fd = new FormData()
      fd.append('file', f)
      return api<EmployeeImport>('/hr/import/preview', { method: 'POST', body: fd })
    },
    onSuccess: (imp) => {
      setFile(null)
      onUploaded(imp)
    },
    onError: (err) => {
      const missing = err instanceof ApiError && Array.isArray(err.extra.columns) ? (err.extra.columns as string[]) : []
      setError(missing.length ? `Missing columns: ${missing.map(columnLabel).map((c) => c.toLowerCase()).join(', ')}.` : friendlyError(err))
    },
  })
  return (
    <SectionCard title="Upload a spreadsheet" description="One row per employee. You check every row before anything is imported.">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (!file) setError('Choose the spreadsheet file')
          else upload.mutate(file)
        }}
        noValidate
      >
        <Stack gap="md">
          <Text size="sm" maw="70ch">
            Fill in the template: the employee's details, start date, pay method and payment details, and the basic pay (gross or net). Optional columns bring in a
            grade, the year-to-date figures when you start part-way through a tax year, and any staff loan or advance still being recovered. Properties and grades
            are matched by name or code.
          </Text>
          <Anchor href={EMPLOYEE_TEMPLATE_URL} download size="sm" w="fit-content">
            <Group gap={6} wrap="nowrap">
              <IconDownload size={16} stroke={1.75} aria-hidden />
              Download the template (CSV)
            </Group>
          </Anchor>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <FileInput
              label="Spreadsheet"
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
          </SimpleGrid>
          <Group>
            <Button type="submit" variant={primary ? 'filled' : 'default'} loading={upload.isPending}>
              Preview
            </Button>
          </Group>
        </Stack>
      </form>
    </SectionCard>
  )
}

/** Bring existing staff in from a spreadsheet (a tab on the Employees page). Needs hr.manage and payroll.run. */
export function EmployeeImportPage() {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const allowed = can('hr.manage') && can('payroll.run')
  const [imp, setImp] = useState<EmployeeImport | null>(null)
  const [firstMonth, setFirstMonth] = useState<string | null>(todayISO())
  const firstPayrollMonth = firstMonth ? dayjs(firstMonth).startOf('month').format('YYYY-MM-DD') : null
  const commit = useMutation({
    mutationFn: (id: number) => api<EmployeeImport>(`/hr/import/${id}/commit`, { method: 'POST', json: { first_payroll_month: firstPayrollMonth } }),
    onSuccess: (next) => {
      setImp(next)
      void qc.invalidateQueries({ queryKey: ['hr'] })
      void qc.invalidateQueries({ queryKey: ['payroll'] })
      notifyOk(`Imported ${plural(next.summary.valid, 'employee')}`)
    },
    onError: notifyError,
  })

  if (!allowed)
    return (
      <Alert color="gray" variant="light">
        Your role does not include importing employees. It needs both the manage-employees and run-payroll permissions. Ask a company admin if you need it.
      </Alert>
    )

  const preview = imp?.status === 'preview' ? imp : null
  const canCommit = !!preview && preview.summary.invalid === 0 && preview.summary.valid > 0
  const confirmCommit = (p: EmployeeImport) => {
    const s = p.summary
    confirmAction({
      title: `Import ${plural(s.valid, 'employee')}?`,
      message: `Adds ${plural(s.valid, 'employee')} to the register with their pay${s.opening_ytd ? `, ${plural(s.opening_ytd, 'year-to-date figure')}` : ''}${
        s.loans + s.advances ? `, and ${plural(s.loans + s.advances, 'loan or advance')} with an outstanding balance of ${formatKsh(s.loan_balance)}` : ''
      }${s.loans + s.advances && firstPayrollMonth ? `, recovered from the ${formatMonth(firstPayrollMonth)} payroll` : ''}. Pay applies from each employee's start month. Nothing in the file is imported partly, and an import cannot be rolled back.`,
      confirm: 'Import',
      onConfirm: () => commit.mutate(p.id),
    })
  }

  return (
    <Stack gap="lg">
      <UploadCard primary={!preview} onUploaded={setImp} />
      {imp && (
        <>
          <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing={{ base: 'md', sm: 'lg' }}>
            <StatCard label="Ready" value={imp.summary.valid} hint={`Of ${plural(imp.summary.rows, 'row')} in ${imp.filename}`} />
            <StatCard label="With errors" value={imp.summary.invalid} tone={imp.summary.invalid > 0 ? 'debit' : 'default'} hint="Fix these in the spreadsheet" />
            <StatCard label="Year-to-date rows" value={imp.summary.opening_ytd} hint="Brought forward for the tax year" />
            <StatCard label="Loans and advances" value={imp.summary.loans + imp.summary.advances} hint={`Balance ${formatKsh(imp.summary.loan_balance)}`} />
          </SimpleGrid>
          {preview && preview.summary.invalid > 0 && (
            <Alert color="red" variant="light" title={`${plural(preview.summary.invalid, 'row')} with errors`}>
              Fix them in your spreadsheet and upload it again. Nothing is imported until every row is valid.
            </Alert>
          )}
          {imp.status === 'committed' && (
            <Alert color="green" variant="light" title="Import complete">
              {plural(imp.summary.valid, 'employee')} added to the register.
            </Alert>
          )}
          <SectionCard
            flush
            title="Rows"
            description={`${plural(imp.summary.rows, 'row')} read from ${imp.filename}, in file order.`}
            actions={
              preview && (
                <Group gap="sm" align="flex-end" wrap="nowrap">
                  <DateInput
                    size="xs"
                    w={150}
                    label="First payroll month"
                    title="Imported loans and advances are first recovered in this month's payroll"
                    valueFormat="MMM YYYY"
                    value={firstMonth}
                    onChange={(v) => setFirstMonth(v ? String(v) : null)}
                  />
                  <Button size="xs" leftSection={<IconFileImport size={14} stroke={2} />} disabled={!canCommit || !firstPayrollMonth} loading={commit.isPending} onClick={() => confirmCommit(preview)}>
                    Commit import
                  </Button>
                </Group>
              )
            }
          >
            <DataTable caption="Import rows" minWidth={1100} rows={imp.rows} rowKey={(r) => r.line} columns={rowColumns} />
          </SectionCard>
        </>
      )}
    </Stack>
  )
}
