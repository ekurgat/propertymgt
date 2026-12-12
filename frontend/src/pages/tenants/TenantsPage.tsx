import { Alert, Button, Group, SegmentedControl, Text, TextInput } from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { IconSearch, IconUserPlus, IconUsers } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { TenantListItem } from '../../api/types'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { usePermissions } from '../../auth/permissions'

type StatusFilter = 'active' | 'ended' | 'all'

const columns: DataColumn<TenantListItem>[] = [
  {
    key: 'tenant',
    label: 'Tenant',
    render: (t) => <RowKey to={`/tenants/${t.id}`}>{t.full_name}</RowKey>,
  },
  { key: 'phone', label: 'Phone', render: (t) => t.phone ?? <Dash /> },
  { key: 'email', label: 'Email', render: (t) => t.email ?? <Dash /> },
  { key: 'account', label: 'Account', render: (t) => t.account_number ?? <Dash /> },
  {
    key: 'unit',
    label: 'Unit',
    render: (t) =>
      t.unit_label ? (
        <>
          {t.unit_label}
          <Text span c="dimmed" inherit>
            {' · '}
            {t.property_name}
          </Text>
        </>
      ) : (
        <Dash />
      ),
  },
  {
    key: 'status',
    label: 'Status',
    render: (t) => (t.tenancy_status ? <StatusBadge status={t.tenancy_status} /> : <StatusBadge status="none" label="No tenancy" />),
  },
  { key: 'balance', label: 'Balance', numeric: true, render: (t) => (t.balance === null ? <Dash /> : <Money value={t.balance} kind="arrears" />) },
]

export function TenantsPage() {
  const { can } = usePermissions()
  const [q, setQ] = useState('')
  const [status, setStatus] = useState<StatusFilter>('active')
  const [debounced] = useDebouncedValue(q.trim(), 250)
  const { data, isLoading, isError, isPlaceholderData } = useQuery({
    queryKey: ['tenants', { q: debounced, status }],
    queryFn: () => {
      const params = new URLSearchParams({ status })
      if (debounced) params.set('q', debounced)
      return api<TenantListItem[]>(`/tenants?${params}`)
    },
    placeholderData: keepPreviousData,
  })
  const filtered = debounced !== '' || status !== 'active'

  return (
    <>
      <PageHeader
        title="Tenants"
        actions={
          can('tenants.manage') && (
            <Button component={Link} to="/tenants/new" leftSection={<IconUserPlus size={16} stroke={2} />}>
              Enrol tenant
            </Button>
          )
        }
      />
      <SectionCard flush>
        <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="sm" role="search">
          <TextInput
            aria-label="Search tenants"
            placeholder="Name, phone, account or unit"
            leftSection={<IconSearch size={16} stroke={1.75} />}
            value={q}
            onChange={(e) => setQ(e.currentTarget.value)}
            style={{ flex: '1 1 220px', maxWidth: 420 }}
          />
          <SegmentedControl
            aria-label="Tenancy status"
            value={status}
            onChange={(v) => setStatus(v as StatusFilter)}
            data={[
              { value: 'active', label: 'Active' },
              { value: 'ended', label: 'Ended' },
              { value: 'all', label: 'All' },
            ]}
          />
        </Group>
        {isLoading && <TableSkeleton cols={5} />}
        {isError && (
          <Alert color="red" variant="light" m="md">
            Could not load tenants.
          </Alert>
        )}
        {data && data.length === 0 && !filtered && (
          <EmptyState
            icon={<IconUsers size={20} stroke={1.75} />}
            title="No tenants yet"
            description="Enrol a tenant into a vacant unit. TenMS issues the move-in invoice and starts their statement."
            action={
              can('tenants.manage') && (
                <Button component={Link} to="/tenants/new" variant="default">
                  Enrol tenant
                </Button>
              )
            }
          />
        )}
        {data && data.length === 0 && filtered && (
          <EmptyState title="No tenants match" description="Try a different name, phone, account number or unit, or show all tenancies." />
        )}
        {data && data.length > 0 && (
          <div style={{ opacity: isPlaceholderData ? 0.6 : 1, transition: 'opacity 150ms ease-out' }}>
            <DataTable caption="Tenants" minWidth={960} rows={data} rowKey={(t) => t.id} columns={columns} />
          </div>
        )}
      </SectionCard>
    </>
  )
}
