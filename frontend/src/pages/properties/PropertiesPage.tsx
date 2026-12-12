import { ActionIcon, Alert, Button, Group, Switch, Text, Tooltip } from '@mantine/core'
import { modals } from '@mantine/modals'
import { IconArchive, IconBuildingCommunity, IconDoor, IconPencil, IconPlus } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { Property } from '../../api/types'
import { notifyError, notifyOk } from '../../lib'
import { PropertyFormModal } from './PropertyFormModal'
import { Dash, DataTable, EmptyState, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { usePermissions } from '../../auth/permissions'

export function PropertiesPage() {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const [archived, setArchived] = useState(false)
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState<Property | null>(null)
  const { data, isLoading, isError } = useQuery({
    queryKey: ['properties', { archived }],
    queryFn: () => api<Property[]>(`/properties${archived ? '?include_archived=true' : ''}`),
  })
  const archive = useMutation({
    mutationFn: (id: number) => api(`/properties/${id}/archive`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['properties'] })
      notifyOk('Property archived')
    },
    onError: notifyError,
  })
  const confirmArchive = (p: Property) =>
    modals.openConfirmModal({
      title: 'Archive property',
      children: <Text size="sm">Archive {p.name}? Its units will be archived too. Records are kept.</Text>,
      labels: { confirm: 'Archive', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => archive.mutate(p.id),
    })

  const columns: DataColumn<Property>[] = [
    {
      key: 'name',
      label: 'Name',
      render: (p) => (
        <>
          <RowKey to={`/properties/${p.id}`}>{p.name}</RowKey>
          {!p.is_active && (
            <>
              {' '}
              <StatusBadge status="archived" />
            </>
          )}
        </>
      ),
    },
    { key: 'estate', label: 'Estate', render: (p) => p.estate ?? <Dash /> },
    { key: 'location', label: 'Location', render: (p) => p.location ?? <Dash /> },
    { key: 'sub_county', label: 'Sub-county', render: (p) => p.sub_county ?? <Dash /> },
    { key: 'county', label: 'County', render: (p) => p.county ?? <Dash /> },
    { key: 'units', label: 'Units', numeric: true, render: (p) => p.unit_count },
    { key: 'occupied', label: 'Occupied', numeric: true, render: (p) => p.occupied_count },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      width: 226,
      render: (p) =>
        p.is_active && (
          <Group gap={6} justify="flex-end" wrap="nowrap">
          <Button
            component={Link}
            to={`/properties/${p.id}`}
            size="compact-sm"
            variant="light"
            leftSection={<IconDoor size={15} stroke={1.75} />}
            aria-label={`Manage units of ${p.name}`}
          >
            Manage units
          </Button>
          {can('properties.manage') && (
            <>
          <Tooltip label="Edit">
            <ActionIcon variant="subtle" color="gray" aria-label={`Edit ${p.name}`} onClick={() => setEditing(p)}>
              <IconPencil size={18} stroke={1.75} />
            </ActionIcon>
          </Tooltip>
          <Tooltip label="Archive">
            <ActionIcon variant="subtle" color="gray" aria-label={`Archive ${p.name}`} onClick={() => confirmArchive(p)}>
              <IconArchive size={18} stroke={1.75} />
            </ActionIcon>
          </Tooltip>
            </>
          )}
          </Group>
        ),
    },
  ]

  const newButton = (variant: 'filled' | 'default') =>
    can('properties.manage') && (
    <Button variant={variant} leftSection={<IconPlus size={16} stroke={2} />} onClick={() => setCreating(true)}>
      New property
    </Button>
  )

  return (
    <>
      <PageHeader
        title="Properties"
        actions={
          <>
            <Switch label="Show archived" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />
            {newButton('filled')}
          </>
        }
      />
      <SectionCard flush>
        {isLoading && <TableSkeleton cols={8} />}
        {isError && (
          <Alert color="red" variant="light" m="md">
            Could not load properties.
          </Alert>
        )}
        {data && data.length === 0 && (
          <EmptyState
            icon={<IconBuildingCommunity size={20} stroke={1.75} />}
            title="No properties yet"
            description="Add your first building, then add its units with their rent and water meter."
            action={newButton('default')}
          />
        )}
        {data && data.length > 0 && (
          <DataTable caption="Properties" minWidth={900} rows={data} rowKey={(p) => p.id} columns={columns} />
        )}
      </SectionCard>
      <PropertyFormModal opened={creating} onClose={() => setCreating(false)} />
      <PropertyFormModal opened={editing !== null} property={editing} onClose={() => setEditing(null)} />
    </>
  )
}
