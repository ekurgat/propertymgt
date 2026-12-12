import { confirmAction } from '../../ui/confirm'
import { Alert, Button, Group, Modal, Stack, Text } from '@mantine/core'
import { MonthPickerInput } from '@mantine/dates'
import { IconPlus, IconReceipt2 } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import type { BillingRunDetail, BillingRunSummary } from '../../api/types'
import { formatDate, formatMonth, nextMonthISO } from '../../dates'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { friendlyError } from '../auth/errors'
import { usePermissions } from '../../auth/permissions'

const columns: DataColumn<BillingRunSummary>[] = [
  { key: 'period', label: 'Period', render: (r) => <RowKey to={`/billing/${r.id}`}>{formatMonth(r.period)}</RowKey> },
  { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
  { key: 'invoices', label: 'Invoices', numeric: true, render: (r) => r.invoice_count },
  { key: 'charges', label: 'Charges', numeric: true, render: (r) => <Money value={r.charges} /> },
  { key: 'created', label: 'Generated', render: (r) => formatDate(r.created_at), hideOnMobile: true },
  { key: 'issued', label: 'Issued', render: (r) => (r.issued_at ? formatDate(r.issued_at) : <Dash />) },
]

function GenerateRunModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [period, setPeriod] = useState<string | null>(nextMonthISO())
  const create = useMutation({
    mutationFn: (p: string) => api<BillingRunDetail>('/billing-runs', { method: 'POST', json: { period: p } }),
    onSuccess: (run) => {
      void qc.invalidateQueries({ queryKey: ['billing-runs'] })
      qc.setQueryData(['billing-run', run.id], run)
      onClose()
      navigate(`/billing/${run.id}`)
    },
  })
  return (
    <Modal opened={opened} onClose={onClose} title="Generate billing run">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (period) confirmAction({ title: 'Generate this billing run?', confirm: 'Generate', onConfirm: () => create.mutate(period) })
        }}
      >
        <Stack gap="md">
          <Text size="sm">
            Creates a draft invoice for every active tenancy: rent, recurring charges and water from the latest meter readings. Nothing is sent until you
            review and issue the run.
          </Text>
          <MonthPickerInput
            label="Billing month"
            required
            valueFormat="MMMM YYYY"
            value={period}
            onChange={(p) => {
              setPeriod(p)
              create.reset()
            }}
            error={create.isError ? friendlyError(create.error) : undefined}
            data-autofocus
          />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={create.isPending} disabled={!period}>
              Generate drafts
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function BillingRunsPage() {
  const { can } = usePermissions()
  const [generating, setGenerating] = useState(false)
  const { data, isLoading, isError } = useQuery({ queryKey: ['billing-runs'], queryFn: () => api<BillingRunSummary[]>('/billing-runs') })
  const open = () => setGenerating(true)
  return (
    <>
      <PageHeader
        title="Billing"
        actions={
          can('billing.manage') && (
            <Button leftSection={<IconPlus size={16} stroke={2} />} onClick={open}>
              Generate run
            </Button>
          )
        }
      />
      <SectionCard flush title="Billing runs">
        {isLoading && <TableSkeleton cols={6} />}
        {isError && (
          <Alert color="red" variant="light" m="md">
            Could not load billing runs.
          </Alert>
        )}
        {data && data.length === 0 && (
          <EmptyState
            icon={<IconReceipt2 size={20} stroke={1.75} />}
            title="No billing runs yet"
            description="Generate a run for next month. TenMS drafts an invoice per active tenancy for you to check before issuing."
            action={
              can('billing.manage') && (
                <Button variant="default" onClick={open}>
                  Generate run
                </Button>
              )
            }
          />
        )}
        {data && data.length > 0 && <DataTable caption="Billing runs" minWidth={640} rows={data} rowKey={(r) => r.id} columns={columns} />}
      </SectionCard>
      {generating && <GenerateRunModal opened onClose={() => setGenerating(false)} />}
    </>
  )
}
