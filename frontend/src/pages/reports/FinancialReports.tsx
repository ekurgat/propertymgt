import { Alert, Button, Group, Stack, Text } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState } from 'react'
import { api } from '../../api/client'
import type { Cashflow, FinanceLine, ProfitLoss } from '../../api/types'
import { formatDate, todayISO } from '../../dates'
import { formatKsh } from '../../format'
import { DataTable, Money, SectionCard, TableSkeleton, type DataColumn } from '../../ui'
import { reportPath } from './paths'
import { ReportActions } from './shared'

const ISO = 'YYYY-MM-DD'
interface Period {
  from: string
  to: string
}

/** The preset periods, relative to today (a Nairobi date). */
const PRESETS: { label: string; range: () => Period }[] = [
  { label: 'This month', range: () => ({ from: dayjs(todayISO()).startOf('month').format(ISO), to: dayjs(todayISO()).endOf('month').format(ISO) }) },
  {
    label: 'Last month',
    range: () => {
      const m = dayjs(todayISO()).subtract(1, 'month')
      return { from: m.startOf('month').format(ISO), to: m.endOf('month').format(ISO) }
    },
  },
  {
    label: 'This quarter',
    range: () => {
      const t = dayjs(todayISO())
      const start = t.startOf('month').subtract(t.month() % 3, 'month')
      return { from: start.format(ISO), to: start.add(2, 'month').endOf('month').format(ISO) }
    },
  },
  { label: 'This year', range: () => ({ from: dayjs(todayISO()).startOf('year').format(ISO), to: dayjs(todayISO()).endOf('year').format(ISO) }) },
]

/** One row of a statement: a section heading, a line, or a bold total. */
export interface StatementRow {
  key: string
  label: string
  kind: 'heading' | 'line' | 'total'
  /** A 2-decimal money string; null leaves the amount empty (headings). */
  amount?: string | null
  /** Text shown instead of the amount (brackets for a loss, a percentage, a dash). */
  text?: string
}

const columns: DataColumn<StatementRow>[] = [
  {
    key: 'line',
    label: 'Line',
    render: (r) =>
      r.kind === 'line' ? (
        <Text component="span" inherit pl="md">
          {r.label}
        </Text>
      ) : (
        <Text component="span" inherit fw={r.kind === 'total' ? 700 : 600} c={r.kind === 'heading' ? 'dimmed' : undefined}>
          {r.label}
        </Text>
      ),
  },
  {
    key: 'amount',
    label: 'Amount',
    numeric: true,
    render: (r) => {
      if (r.text !== undefined) return <Text component="span" inherit fw={r.kind === 'total' ? 700 : undefined}>{r.text}</Text>
      if (r.amount == null) return ''
      const money = <Money value={r.amount} bare />
      return r.kind === 'total' ? <b>{money}</b> : money
    },
  },
]

const lines = (items: FinanceLine[]): StatementRow[] => items.map((l) => ({ key: l.code, label: l.label, kind: 'line', amount: l.amount }))

/** Money without "KSh" and without a minus sign: for the bracketed loss. */
const plain = (v: string) => formatKsh(v.replace(/^-/, '')).replace('KSh ', '')
const isLoss = (v: string) => v.trim().startsWith('-') && /[1-9]/.test(v)

/** Period and preset controls, then the statement table, notes and downloads: shared by both statements. */
function StatementCard<T>({
  title,
  base,
  queryKey,
  propertyId,
  build,
  notes,
}: {
  title: string
  base: string
  queryKey: string
  propertyId: string | null
  build: (data: T) => StatementRow[]
  notes: (data: T) => string[]
}) {
  const [period, setPeriod] = useState<Period>(PRESETS[0].range)
  const path = reportPath(base, { date_from: period.from, date_to: period.to, property_id: propertyId })
  const query = useQuery({
    queryKey: ['reports', queryKey, { ...period, propertyId }],
    queryFn: () => api<T>(path),
    placeholderData: keepPreviousData,
  })
  const data = query.data
  return (
    <Stack gap="md">
      <Group gap="sm" wrap="wrap" align="flex-end">
        <DateInput size="xs" label="From" valueFormat="D MMM YYYY" value={period.from} onChange={(v) => v && setPeriod((p) => ({ ...p, from: v }))} maxDate={period.to} w={140} />
        <DateInput size="xs" label="To" valueFormat="D MMM YYYY" value={period.to} onChange={(v) => v && setPeriod((p) => ({ ...p, to: v }))} minDate={period.from} w={140} />
        {PRESETS.map((p) => (
          <Button key={p.label} size="xs" variant="default" onClick={() => setPeriod(p.range())}>
            {p.label}
          </Button>
        ))}
      </Group>
      <SectionCard
        flush
        title={title}
        description={`${formatDate(period.from)} to ${formatDate(period.to)}`}
        actions={<ReportActions path={path} title={title} />}
      >
        {query.isError ? (
          <Alert color="red" variant="light" m="md">
            Could not load the report.
          </Alert>
        ) : !data ? (
          <TableSkeleton cols={2} />
        ) : (
          <>
            <DataTable caption={title} numbered={false} pageSize={0} exportable minWidth={320} rows={build(data)} rowKey={(r) => r.key} columns={columns} />
            {notes(data).length > 0 && (
              <Stack gap={2} p="md">
                {notes(data).map((n) => (
                  <Text key={n} size="xs" c="dimmed">
                    {n}
                  </Text>
                ))}
              </Stack>
            )}
          </>
        )}
      </SectionCard>
    </Stack>
  )
}

function profitLossRows(d: ProfitLoss): StatementRow[] {
  const loss = isLoss(d.net)
  return [
    { key: 'h-income', label: 'Income', kind: 'heading' },
    ...lines(d.income),
    { key: 'income-total', label: 'Total income', kind: 'total', amount: d.income_total },
    { key: 'h-costs', label: 'Costs', kind: 'heading' },
    ...lines(d.expenses),
    ...lines(d.staff),
    { key: 'costs-total', label: 'Total costs', kind: 'total', amount: d.costs_total },
    loss ? { key: 'net', label: 'Net loss', kind: 'total', text: `(${plain(d.net)})` } : { key: 'net', label: 'Net profit', kind: 'total', amount: d.net },
    { key: 'margin', label: 'Margin', kind: 'line', text: d.margin_pct === null ? '–' : `${d.margin_pct}%` },
  ]
}

function cashflowRows(d: Cashflow): StatementRow[] {
  return [
    { key: 'h-in', label: 'Money in', kind: 'heading' },
    ...lines(d.money_in),
    { key: 'in-total', label: 'Total in', kind: 'total', amount: d.in_total },
    { key: 'h-out', label: 'Money out', kind: 'heading' },
    ...lines(d.money_out),
    { key: 'out-total', label: 'Total out', kind: 'total', amount: d.out_total },
    { key: 'net', label: 'Net cash movement', kind: 'total', amount: d.net_movement },
    ...(d.opening !== null ? [{ key: 'opening', label: 'Opening cash', kind: 'line' as const, amount: d.opening }] : []),
    ...(d.closing !== null ? [{ key: 'closing', label: 'Closing cash', kind: 'line' as const, amount: d.closing }] : []),
    { key: 'deposits', label: 'Tenant deposits held today', kind: 'line', amount: d.deposits_held },
  ]
}

export function ProfitLossReport({ propertyId }: { propertyId: string | null }) {
  return (
    <StatementCard<ProfitLoss>
      title="Profit and loss"
      base="/reports/profit-loss"
      queryKey="profit-loss"
      propertyId={propertyId}
      build={(d) => profitLossRows(d)}
      notes={(d) => d.warnings}
    />
  )
}

export function CashflowReport({ propertyId }: { propertyId: string | null }) {
  return (
    <StatementCard<Cashflow>
      title="Cashflow"
      base="/reports/cashflow"
      queryKey="cashflow"
      propertyId={propertyId}
      build={(d) => cashflowRows(d)}
      notes={(d) => d.notes}
    />
  )
}
