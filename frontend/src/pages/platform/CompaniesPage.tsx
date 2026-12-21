import { confirmAction } from '../../ui/confirm'
import { Button, Switch, Tabs } from '@mantine/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { PlatformCompany } from '../../api/types'
import { notifyError, notifyOk } from '../../lib'
import { formatDate } from '../../dates'
import { Dash, DataTable, EmptyState, PageHeader, RowKey, SectionCard, TableSkeleton, type DataColumn } from '../../ui'

const TABS = [
  { value: 'pending', label: 'Pending', action: 'approve', actionLabel: 'Approve' },
  { value: 'active', label: 'Active', action: 'suspend', actionLabel: 'Suspend' },
  { value: 'suspended', label: 'Suspended', action: 'reactivate', actionLabel: 'Reactivate' },
] as const

export function CompaniesPage() {
  const qc = useQueryClient()
  const [tab, setTab] = useState<string>('pending')
  const current = TABS.find((t) => t.value === tab) ?? TABS[0]
  const { data, isLoading, isError } = useQuery({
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
  const setHr = useMutation({
    mutationFn: ({ id, enabled }: { id: number; enabled: boolean }) => api(`/platform/companies/${id}/hr`, { method: 'POST', json: { enabled } }),
    onSuccess: (_, v) => {
      void qc.invalidateQueries({ queryKey: ['platform-companies'] })
      notifyOk(`HR & Payroll switched ${v.enabled ? 'on' : 'off'}`)
    },
    onError: notifyError,
  })
  const confirmHr = (c: PlatformCompany, enabled: boolean) =>
    confirmAction({
      title: `Switch ${enabled ? 'on' : 'off'} HR & Payroll for ${c.name}?`,
      message: enabled
        ? 'Their staff with HR permissions get the Employees and Payroll pages, the salary scale and the payroll reports.'
        : 'This hides employees, payroll runs and payroll reports from every user of the company. Nothing is deleted: switching it back on restores everything.',
      confirm: enabled ? 'Switch on' : 'Switch off',
      danger: !enabled,
      onConfirm: () => setHr.mutate({ id: c.id, enabled }),
    })
  const columns: DataColumn<PlatformCompany>[] = [
    { key: 'name', label: 'Company', render: (c) => <RowKey>{c.name}</RowKey> },
    { key: 'admin', label: 'Admin', render: (c) => c.admin_email ?? <Dash /> },
    { key: 'phone', label: 'Phone', render: (c) => c.phone ?? <Dash /> },
    {
      key: 'hr',
      label: 'HR & Payroll',
      render: (c) => (
        <Switch
          size="sm"
          aria-label={`HR & Payroll for ${c.name}`}
          checked={c.hr_enabled}
          disabled={setHr.isPending && setHr.variables?.id === c.id}
          onChange={(e) => confirmHr(c, e.currentTarget.checked)}
        />
      ),
    },
    { key: 'signed_up', label: 'Signed up', numeric: true, render: (c) => formatDate(c.created_at) },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      render: (c) => (
        <Button size="xs" variant="default" loading={act.isPending && act.variables === c.id} onClick={() => confirmAction({ title: `${current.actionLabel} ${c.name}?`, confirm: current.actionLabel, onConfirm: () => act.mutate(c.id) })}>
          {current.actionLabel}
        </Button>
      ),
    },
  ]

  return (
    <>
      <PageHeader title="Companies" />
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
        {isError && <EmptyState title="Could not load companies" description="Refresh the page to try again." />}
        {data && data.length === 0 && <EmptyState title={`No ${current.label.toLowerCase()} companies`} />}
        {data && data.length > 0 && (
          <DataTable caption={`${current.label} companies`} minWidth={680} rows={data} rowKey={(c) => c.id} columns={columns} />
        )}
      </SectionCard>
    </>
  )
}
