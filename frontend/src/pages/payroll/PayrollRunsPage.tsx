import { Alert, Button, Group, Modal, NumberInput, Select, Stack, Tabs } from '@mantine/core'
import { IconCalendarPlus, IconReceipt2 } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { PayrollRun, PayrollRunIn, PayrollRunKind } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { todayISO } from '../../dates'
import { DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { confirmAction } from '../../ui/confirm'
import { P9Tab } from './P9Tab'
import { ReturnsTab } from './ReturnsTab'
import { invalidateRuns, kindLabel, MONTH_OPTIONS, monthLabel, payrollError, runsQuery } from './payrollQueries'

function NewRunModal({ onClose }: { onClose: () => void }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const today = todayISO()
  const [year, setYear] = useState<number | string>(Number(today.slice(0, 4)))
  const [month, setMonth] = useState<string | null>(String(Number(today.slice(5, 7))))
  const [kind, setKind] = useState<string | null>('regular')
  const [error, setError] = useState<string | null>(null)
  const create = useMutation({
    mutationFn: (body: PayrollRunIn) => api<PayrollRun>('/payroll/runs', { method: 'POST', json: body }),
    onSuccess: (run) => {
      invalidateRuns(qc)
      onClose()
      navigate(`/payroll/runs/${run.id}`)
    },
    onError: (e) => setError(payrollError(e)),
  })
  const valid = Number(year) >= 2000 && Number(year) <= 2100 && month !== null
  return (
    <Modal opened onClose={onClose} title="New payroll">
      <Stack gap="sm">
        <Group grow align="flex-start">
          <Select label="Month" allowDeselect={false} data={MONTH_OPTIONS} value={month} onChange={setMonth} />
          <NumberInput label="Year" min={2000} max={2100} allowDecimal={false} value={year} onChange={setYear} />
        </Group>
        <Select
          label="Kind"
          description="A supplementary run pays extra amounts for a month that already has an approved regular run."
          allowDeselect={false}
          data={[
            { value: 'regular', label: 'Regular' },
            { value: 'supplementary', label: 'Supplementary' },
          ]}
          value={kind}
          onChange={setKind}
        />
        {error && (
          <Alert color="red" variant="light">
            {error}
          </Alert>
        )}
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            Cancel
          </Button>
          <Button
            loading={create.isPending}
            disabled={!valid}
            onClick={() =>
              confirmAction({
                title: 'Create this payroll run?',
                message: `${monthLabel(Number(year), Number(month))}: regular runs calculate pay for every active employee; a supplementary run starts empty.`,
                confirm: 'Create run',
                onConfirm: () => {
                  setError(null)
                  create.mutate({ year: Number(year), month: Number(month), kind: kind as PayrollRunKind })
                },
              })
            }
          >
            Create payroll
          </Button>
        </Group>
      </Stack>
    </Modal>
  )
}

const TABS = ['runs', 'returns', 'p9'] as const
type PayrollTab = (typeof TABS)[number]

export function PayrollRunsPage() {
  const { can } = usePermissions()
  const [params, setParams] = useSearchParams()
  const requested = params.get('tab')
  const tab: PayrollTab = TABS.find((t) => t === requested) ?? 'runs'
  const setTab = (v: string | null) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (v && v !== 'runs') next.set('tab', v)
        else next.delete('tab')
        return next
      },
      { replace: true },
    )
  const [adding, setAdding] = useState(false)
  const { data, isLoading, isError } = useQuery(runsQuery())

  const columns: DataColumn<PayrollRun>[] = [
    { key: 'month', label: 'Month', render: (r) => <RowKey to={`/payroll/runs/${r.id}`}>{monthLabel(r.year, r.month)}</RowKey> },
    { key: 'kind', label: 'Kind', render: (r) => kindLabel(r.kind) },
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
    { key: 'headcount', label: 'Employees', numeric: true, render: (r) => (r.totals?.headcount !== undefined ? String(r.totals.headcount) : '') },
    { key: 'net', label: 'Net pay', numeric: true, render: (r) => (typeof r.totals?.net === 'string' ? <Money value={r.totals.net} /> : '') },
  ]

  return (
    <>
      <PageHeader
        title="Payroll"
        description="Monthly payroll runs. Open a run to review, approve and pay it."
        actions={
          can('payroll.run') && (
            <Button leftSection={<IconCalendarPlus size={16} stroke={2} />} onClick={() => setAdding(true)}>
              New payroll
            </Button>
          )
        }
      />
      <Tabs value={tab} onChange={setTab} keepMounted={false}>
        <Tabs.List mb="md">
          <Tabs.Tab value="runs">Runs</Tabs.Tab>
          <Tabs.Tab value="returns">Returns</Tabs.Tab>
          <Tabs.Tab value="p9">P9</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="runs">
        <SectionCard flush>
          {isLoading && <TableSkeleton cols={5} />}
          {isError && (
            <Alert color="red" variant="light" m="md">
              Could not load payroll runs.
            </Alert>
          )}
          {data && data.length === 0 && <EmptyState icon={<IconReceipt2 size={20} stroke={1.75} />} title="No payroll runs yet" description="Start a payroll for a month once your employees and their pay are set up." />}
          {data && data.length > 0 && <DataTable caption="Payroll runs" minWidth={640} rows={data} rowKey={(r) => r.id} columns={columns} />}
        </SectionCard>
        </Tabs.Panel>
        <Tabs.Panel value="returns">
          <ReturnsTab />
        </Tabs.Panel>
        <Tabs.Panel value="p9">
          <P9Tab />
        </Tabs.Panel>
      </Tabs>
      {adding && <NewRunModal onClose={() => setAdding(false)} />}
    </>
  )
}
