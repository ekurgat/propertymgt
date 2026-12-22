import { Button, Group, Stack, Text } from '@mantine/core'
import { IconPlus } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import type { Expense, MaintenanceRequest } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { formatDate } from '../../dates'
import { DataTable, Money, StatusBadge, type DataColumn } from '../../ui'
import { expensesQuery, expenseStatus } from './expenses'

/**
 * What this request has cost: its expenses and their total, with Add expense. The form itself is
 * rendered by the caller, outside the request's own <form> (submit events bubble through portals).
 */
export function RequestCosts({ request, onAdd }: { request: MaintenanceRequest; onAdd: () => void }) {
  const { can } = usePermissions()
  const costs = useQuery(expensesQuery({ maintenance_request_id: request.id }))
  const columns: DataColumn<Expense>[] = [
    { key: 'date', label: 'Date', render: (e) => formatDate(e.expense_date) },
    { key: 'description', label: 'Description', render: (e) => e.description },
    { key: 'amount', label: 'Amount', numeric: true, render: (e) => <Money value={e.amount} /> },
    { key: 'status', label: 'Status', render: (e) => <StatusBadge status={expenseStatus(e)} /> },
  ]
  const rows = costs.data?.rows ?? []
  return (
    <Stack gap="xs" aria-label="Costs">
      <Group justify="space-between" gap="sm">
        <Text fw={600} size="sm">
          Costs
        </Text>
        {can('expenses.manage') && (
          <Button size="compact-xs" variant="default" leftSection={<IconPlus size={14} stroke={2} aria-hidden />} onClick={onAdd}>
            Add expense
          </Button>
        )}
      </Group>
      {costs.isError ? (
        <Text size="sm" c="red">
          Could not load the costs.
        </Text>
      ) : rows.length === 0 ? (
        <Text size="sm" c="dimmed">
          {costs.isLoading ? 'Loading costs…' : 'No costs recorded for this request.'}
        </Text>
      ) : (
        <>
          <DataTable caption="Costs" rows={rows} rowKey={(e) => e.id} columns={columns} pageSize={0} exportable={false} />
          <Text size="sm">
            Total cost <Money value={costs.data!.total} fw={600} />
          </Text>
        </>
      )}
    </Stack>
  )
}
