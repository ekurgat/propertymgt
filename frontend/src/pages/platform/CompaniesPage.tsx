import { Button, Group, Loader, Stack, Table, Tabs, Text, Title } from '@mantine/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { PlatformCompany } from '../../api/types'
import { notifyError, notifyOk } from '../../lib'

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
    <Stack>
      <Title order={2}>Companies</Title>
      <Tabs value={tab} onChange={(v) => v && setTab(v)}>
        <Tabs.List>
          {TABS.map((t) => (
            <Tabs.Tab key={t.value} value={t.value}>
              {t.label}
            </Tabs.Tab>
          ))}
        </Tabs.List>
      </Tabs>
      {isLoading && <Loader />}
      {data && (
        <Table>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Company</Table.Th>
              <Table.Th>Admin</Table.Th>
              <Table.Th>Phone</Table.Th>
              <Table.Th>Signed up</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.map((c) => (
              <Table.Tr key={c.id}>
                <Table.Td>{c.name}</Table.Td>
                <Table.Td>{c.admin_email ?? '—'}</Table.Td>
                <Table.Td>{c.phone ?? '—'}</Table.Td>
                <Table.Td>{new Date(c.created_at).toLocaleDateString()}</Table.Td>
                <Table.Td>
                  <Group justify="flex-end">
                    <Button size="xs" loading={act.isPending && act.variables === c.id} onClick={() => act.mutate(c.id)}>
                      {current.actionLabel}
                    </Button>
                  </Group>
                </Table.Td>
              </Table.Tr>
            ))}
            {data.length === 0 && (
              <Table.Tr>
                <Table.Td colSpan={5}>
                  <Text c="dimmed">No {current.label.toLowerCase()} companies.</Text>
                </Table.Td>
              </Table.Tr>
            )}
          </Table.Tbody>
        </Table>
      )}
    </Stack>
  )
}
