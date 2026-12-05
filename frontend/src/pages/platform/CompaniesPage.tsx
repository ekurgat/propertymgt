import { Button, Group, Table, Tabs, VisuallyHidden } from '@mantine/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { PlatformCompany } from '../../api/types'
import { notifyError, notifyOk } from '../../lib'
import { DataTable, EmptyState, PageHeader, RowKey, SectionCard, TableSkeleton } from '../../ui'

const TABS = [
  { value: 'pending', label: 'Pending', action: 'approve', actionLabel: 'Approve' },
  { value: 'active', label: 'Active', action: 'suspend', actionLabel: 'Suspend' },
  { value: 'suspended', label: 'Suspended', action: 'reactivate', actionLabel: 'Reactivate' },
] as const

export function CompaniesPage() {
  const qc = useQueryClient()
  const [tab, setTab] = useState<string>('pending')
  const current = TABS.find((t) => t.value === tab) ?? TABS[0]
  const { data, isLoading } = useQuery({
    queryKey: ['platform-companies', tab],
    queryFn: () => api<PlatformCompany[]>(`/platform/companies?status=${tab}`),
  })
  const act = useMutation({
    mutationFn: (id: number) => api(`/platform/companies/${id}/${current.action}`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['platform-companies'] })
      notifyOk(`Company ${current.value === 'pending' ? 'approved' : current.value === 'active' ? 'suspended' : 'reactivated'}`)
    },
    onError: notifyError,
  })
  return (
    <>
      <PageHeader title="Companies" description="Approve new sign-ups, and suspend or reactivate company access." />
      <Tabs value={tab} onChange={(v) => v && setTab(v)} mb="md">
        <Tabs.List>
          {TABS.map((t) => (
            <Tabs.Tab key={t.value} value={t.value}>
              {t.label}
            </Tabs.Tab>
          ))}
        </Tabs.List>
      </Tabs>
      <SectionCard flush>
        {isLoading && <TableSkeleton cols={5} />}
        {data && data.length === 0 && <EmptyState title={`No ${current.label.toLowerCase()} companies.`} />}
        {data && data.length > 0 && (
          <DataTable minWidth={680}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Company</Table.Th>
                <Table.Th>Admin</Table.Th>
                <Table.Th>Phone</Table.Th>
                <Table.Th>Signed up</Table.Th>
                <Table.Th>
                  <VisuallyHidden>Actions</VisuallyHidden>
                </Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.map((c) => (
                <Table.Tr key={c.id}>
                  <Table.Td>
                    <RowKey>{c.name}</RowKey>
                  </Table.Td>
                  <Table.Td c={c.admin_email ? undefined : 'dimmed'}>{c.admin_email ?? '—'}</Table.Td>
                  <Table.Td c={c.phone ? undefined : 'dimmed'} style={{ fontVariantNumeric: 'tabular-nums' }}>
                    {c.phone ?? '—'}
                  </Table.Td>
                  <Table.Td style={{ fontVariantNumeric: 'tabular-nums' }}>{new Date(c.created_at).toLocaleDateString()}</Table.Td>
                  <Table.Td>
                    <Group justify="flex-end">
                      <Button
                        size="xs"
                        variant="default"
                        loading={act.isPending && act.variables === c.id}
                        onClick={() => act.mutate(c.id)}
                      >
                        {current.actionLabel}
                      </Button>
                    </Group>
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </DataTable>
        )}
      </SectionCard>
    </>
  )
}
