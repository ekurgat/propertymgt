import { ActionIcon, Alert, Badge, Button, Group, List, Select, Stack, Text, Tooltip } from '@mantine/core'
import { IconDownload, IconFileTypePdf, IconReceiptTax } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { formatDate } from '../../dates'
import { DataTable, EmptyState, Money, SectionCard, TableSkeleton, type DataColumn } from '../../ui'
import { friendlyError } from '../auth/errors'
import { runsQuery } from './payrollQueries'
import {
  COMPANY_NUMBER_LABELS, downloadReturn, filedMonthOptions, isLeftOut, latestFiledMonth, longDate, returnsQuery, warningText,
  type ReturnRow, type ReturnWarning,
} from './returns'

function Warnings({ rows, warnings }: { rows: ReturnRow[]; warnings: ReturnWarning[] }) {
  if (warnings.length === 0) return null
  const whole = warnings.filter((w) => w.return === 'all')
  const groups = rows.map((r) => ({ row: r, items: warnings.filter((w) => w.return === r.key) })).filter((g) => g.items.length > 0)
  return (
    <SectionCard title="To check before filing" description="Employees left out of a file are not in its total. Add what they owe by hand.">
      <Stack gap="md">
        {whole.map((w) => (
          <Text key={w.code} size="sm">
            {warningText(w)}
          </Text>
        ))}
        {groups.map(({ row, items }) => (
          <div key={row.key}>
            <Text size="sm" fw={600} mb={4}>
              {row.label}
            </Text>
            <List size="sm" spacing={4}>
              {items.map((w, i) => (
                <List.Item key={`${w.employee_id}-${w.code}-${i}`}>
                  {w.employee_id !== null && <Link to={`/hr/employees/${w.employee_id}`}>{w.employee_number ? `${w.name} (${w.employee_number})` : w.name}</Link>} {warningText(w)}
                  {isLeftOut(w) && w.amount !== null && Number(w.amount) > 0 && (
                    <>
                      {' '}
                      Add <Money value={w.amount} /> by hand.
                    </>
                  )}
                </List.Item>
              ))}
            </List>
          </div>
        ))}
      </Stack>
    </SectionCard>
  )
}

export function ReturnsTab() {
  const runs = useQuery(runsQuery())
  const options = useMemo(() => filedMonthOptions(runs.data ?? []), [runs.data])
  const [picked, setPicked] = useState<string | null>(null)
  const latest = latestFiledMonth(runs.data ?? [])
  const value = picked ?? (latest ? `${latest.year}-${latest.month}` : null)
  const [year, month] = value ? value.split('-').map(Number) : [0, 0]
  const overview = useQuery({ ...returnsQuery(year, month), enabled: value !== null })
  const [error, setError] = useState<string | null>(null)

  const download = async (what: ReturnRow | 'summary') => {
    try {
      setError(null)
      await downloadReturn(year, month, what)
    } catch (e) {
      setError(friendlyError(e))
    }
  }

  if (runs.isLoading) return <TableSkeleton cols={5} />
  if (runs.isError)
    return (
      <Alert color="red" variant="light">
        Could not load payroll runs.
      </Alert>
    )
  if (value === null)
    return (
      <SectionCard flush>
        <EmptyState icon={<IconReceiptTax size={20} stroke={1.75} />} title="Approve a payroll to see its returns" description="Returns are prepared from approved payroll runs." />
      </SectionCard>
    )

  const data = overview.data
  const columns: DataColumn<ReturnRow>[] = [
    { key: 'return', label: 'Return', render: (r) => r.label },
    { key: 'employees', label: 'Employees', numeric: true, render: (r) => String(r.employees) },
    { key: 'amount', label: 'Amount due', numeric: true, render: (r) => <Money value={r.amount_due} /> },
    {
      key: 'layout',
      label: 'Layout',
      render: (r) =>
        r.confirmed ? (
          ''
        ) : (
          <Tooltip label="Check this file against your template before filing">
            <Badge color="yellow" variant="light" size="sm">
              Unconfirmed
            </Badge>
          </Tooltip>
        ),
    },
    {
      key: 'download',
      label: '',
      render: (r) => {
        const empty = r.rows_in_file === 0
        return (
          <Tooltip label={empty ? 'Nothing to file for this return' : `Download ${r.file_ext.toUpperCase()}`}>
            {/* a disabled button swallows hover, so the tooltip hangs on a wrapper */}
            <span style={{ display: 'inline-flex' }}>
              <ActionIcon variant="default" aria-label={`Download ${r.label}`} disabled={empty} data-disabled={empty || undefined} onClick={() => void download(r)}>
                <IconDownload size={16} stroke={1.75} />
              </ActionIcon>
            </span>
          </Tooltip>
        )
      },
    },
  ]

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-end">
        <Select
          label="Month"
          allowDeselect={false}
          data={options}
          value={value}
          onChange={(v) => {
            setError(null)
            setPicked(v)
          }}
          w={200}
        />
        <Button variant="default" leftSection={<IconFileTypePdf size={16} stroke={1.75} />} disabled={!data} onClick={() => void download('summary')}>
          Download summary
        </Button>
      </Group>
      {error && (
        <Alert color="red" variant="light">
          {error}
        </Alert>
      )}
      {overview.isError && (
        <Alert color="red" variant="light">
          {friendlyError(overview.error)}
        </Alert>
      )}
      {overview.isLoading && <TableSkeleton cols={5} />}
      {data && (
        <>
          {data.company_numbers_missing.length > 0 && (
            <Alert color="yellow" variant="light" title="Company numbers missing">
              These returns need {data.company_numbers_missing.map((k) => COMPANY_NUMBER_LABELS[k]).join(', ')}. Add {data.company_numbers_missing.length > 1 ? 'them' : 'it'} in{' '}
              <Link to="/settings/company">Company settings</Link>.
            </Alert>
          )}
          <Group gap="xl">
            <Text size="sm" fw={600}>
              Due by {longDate(data.due_date)}
            </Text>
            {data.last_approved_at && (
              <Text size="sm" c="dimmed">
                Payroll last approved on {formatDate(data.last_approved_at)}
              </Text>
            )}
          </Group>
          <SectionCard flush>
            <DataTable caption="Statutory returns" minWidth={640} rows={data.returns} rowKey={(r) => r.key} columns={columns} />
          </SectionCard>
          <Warnings rows={data.returns} warnings={data.warnings} />
        </>
      )}
    </Stack>
  )
}
