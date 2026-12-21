import { Group, Select } from '@mantine/core'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState } from 'react'
import { api } from '../../api/client'
import type { PayrollLoanRow, PayrollPropertyRow, PayrollSummaryRow } from '../../api/types'
import { formatMonth, todayISO } from '../../dates'
import { formatKsh } from '../../format'
import { DataTable, EmptyState, Money, RowKey, SectionCard, type DataColumn } from '../../ui'
import { plural } from '../payments/payments'
import { MONTH_OPTIONS, monthLabel } from '../payroll/payrollQueries'
import { reportPath, sumCents } from './paths'
import { ReportActions, ReportBody } from './shared'

/** The money columns the monthly summary and the by-property report share. */
type Figures = Omit<PayrollSummaryRow, 'month'>

function figureColumns<T extends Figures>(): DataColumn<T>[] {
  const money = (key: keyof Figures, label: string, hideOnMobile = false): DataColumn<T> => ({
    key,
    label,
    numeric: true,
    hideOnMobile,
    render: (r) => <Money value={r[key] as string} bare />,
  })
  return [
    { key: 'headcount', label: 'Staff', numeric: true, render: (r) => r.headcount },
    money('gross', 'Gross'),
    money('nssf', 'NSSF', true),
    money('shif', 'SHIF', true),
    money('levy', 'Housing levy', true),
    money('paye', 'PAYE'),
    money('other_deductions', 'Other deductions', true),
    money('net', 'Net pay'),
    money('employer_nssf', 'Employer NSSF', true),
    money('employer_levy', 'Employer levy', true),
  ]
}

const thisYear = () => dayjs(todayISO()).year()
const YEARS = () => Array.from({ length: 6 }, (_, i) => String(thisYear() - 4 + i))

function YearSelect({ year, onChange }: { year: string; onChange: (y: string) => void }) {
  return <Select size="xs" aria-label="Year" data={YEARS()} value={year} onChange={(v) => v && onChange(v)} allowDeselect={false} w={100} />
}

export function PayrollSummaryReport() {
  const [year, setYear] = useState(String(thisYear()))
  const path = reportPath('/payroll/reports/summary', { year })
  const query = useQuery({ queryKey: ['reports', 'payroll', 'summary', { year }], queryFn: () => api<PayrollSummaryRow[]>(path), placeholderData: keepPreviousData })
  const columns: DataColumn<PayrollSummaryRow>[] = [
    { key: 'month', label: 'Month', render: (r) => <RowKey>{monthLabel(Number(year), r.month)}</RowKey> },
    ...figureColumns<PayrollSummaryRow>(),
  ]
  const rows = query.data ?? []
  return (
    <SectionCard
      flush
      title="Payroll summary"
      description={rows.length ? `Net pay ${formatKsh(sumCents(rows, (r) => r.net))} across ${plural(rows.length, 'month')} of approved and paid runs in ${year}.` : `Approved and paid runs, month by month, for ${year}.`}
      actions={
        <>
          <YearSelect year={year} onChange={setYear} />
          <ReportActions path={path} title={`Payroll summary ${year}`} csv={false} />
        </>
      }
    >
      <ReportBody query={query} cols={8} empty={<EmptyState title="No approved payroll" description={`No payroll run was approved in ${year}. Pick another year.`} />}>
        {(r) => <DataTable caption="Payroll summary" minWidth={1000} rows={r} rowKey={(x) => x.month} columns={columns} />}
      </ReportBody>
    </SectionCard>
  )
}

export function PayrollByPropertyReport() {
  const now = dayjs(todayISO())
  const [year, setYear] = useState(String(now.year()))
  const [month, setMonth] = useState(String(now.month() + 1))
  const path = reportPath('/payroll/reports/by-property', { year, month })
  const query = useQuery({ queryKey: ['reports', 'payroll', 'by-property', { year, month }], queryFn: () => api<PayrollPropertyRow[]>(path), placeholderData: keepPreviousData })
  const columns: DataColumn<PayrollPropertyRow>[] = [
    { key: 'property', label: 'Property', render: (r) => (r.property_id ? <RowKey to={`/properties/${r.property_id}`}>{r.property}</RowKey> : <RowKey>{r.property}</RowKey>) },
    ...figureColumns<PayrollPropertyRow>(),
  ]
  const title = monthLabel(Number(year), Number(month))
  return (
    <SectionCard
      flush
      title="Payroll by property"
      description={`${title}: each employee counted at the property they were assigned when the run was approved; unassigned staff are under Head office.`}
      actions={
        <Group gap="xs" wrap="nowrap">
          <Select size="xs" aria-label="Month" data={MONTH_OPTIONS} value={month} onChange={(v) => v && setMonth(v)} allowDeselect={false} w={130} />
          <YearSelect year={year} onChange={setYear} />
          <ReportActions path={path} title={`Payroll by property ${title}`} csv={false} />
        </Group>
      }
    >
      <ReportBody query={query} cols={8} empty={<EmptyState title="No approved payroll" description={`No payroll run was approved for ${title}. Pick another month.`} />}>
        {(r) => <DataTable caption="Payroll by property" minWidth={1000} rows={r} rowKey={(x) => x.property_id ?? 'head-office'} columns={columns} />}
      </ReportBody>
    </SectionCard>
  )
}

const loanColumns: DataColumn<PayrollLoanRow>[] = [
  { key: 'number', label: 'Number', render: (r) => r.employee_number },
  { key: 'name', label: 'Employee', render: (r) => <RowKey to={`/hr/employees/${r.employee_id}`}>{r.employee_name}</RowKey> },
  { key: 'kind', label: 'Kind', render: (r) => (r.kind === 'advance' ? 'Advance' : 'Loan') },
  { key: 'start', label: 'Start', render: (r) => formatMonth(r.start_month) },
  { key: 'principal', label: 'Lent', numeric: true, render: (r) => <Money value={r.principal} bare /> },
  { key: 'instalment', label: 'Instalment', numeric: true, render: (r) => <Money value={r.instalment} bare /> },
  { key: 'recovered', label: 'Recovered', numeric: true, render: (r) => <Money value={r.recovered} bare /> },
  { key: 'balance', label: 'Balance', numeric: true, render: (r) => <Money value={r.balance} kind="arrears" bare /> },
]

export function PayrollLoansReport() {
  const path = '/payroll/reports/loans'
  const query = useQuery({ queryKey: ['reports', 'payroll', 'loans'], queryFn: () => api<PayrollLoanRow[]>(path) })
  const rows = query.data ?? []
  return (
    <SectionCard
      flush
      title="Staff loans and advances"
      description={rows.length ? `${plural(rows.length, 'open loan or advance', 'open loans and advances')} with ${formatKsh(sumCents(rows, (r) => r.balance))} still to recover.` : 'Open loans and advances with what is still to recover.'}
      actions={<ReportActions path={path} title="Staff loans and advances" csv={false} />}
    >
      <ReportBody query={query} cols={8} empty={<EmptyState title="No open loans or advances" description="Nothing is being recovered from staff pay." />}>
        {(r) => <DataTable caption="Staff loans" minWidth={820} rows={r} rowKey={(x) => x.loan_id} columns={loanColumns} />}
      </ReportBody>
    </SectionCard>
  )
}
