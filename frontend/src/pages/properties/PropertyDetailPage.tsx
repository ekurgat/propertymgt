import { ActionIcon, Alert, Anchor, Button, Group, Skeleton, Switch, Text, Tooltip } from '@mantine/core'
import { modals } from '@mantine/modals'
import { IconArchive, IconDoor, IconPencil, IconPlus, IconStack2, IconUserPlus } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { Property, Unit } from '../../api/types'
import { notifyError, notifyOk, unitTypeLabel } from '../../lib'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { BulkUnitsModal } from './BulkUnitsModal'
import { UnitModal } from './UnitModal'

export function PropertyDetailPage() {
  const id = Number(useParams().id)
  const qc = useQueryClient()
  const [archived, setArchived] = useState(false)
  const [editing, setEditing] = useState<Unit | null>(null)
  const [open, setOpen] = useState(false)
  const [bulkOpen, setBulkOpen] = useState(false)
  const property = useQuery({ queryKey: ['property', id], queryFn: () => api<Property>(`/properties/${id}`) })
  const units = useQuery({
    queryKey: ['units', id, { archived }],
    queryFn: () => api<Unit[]>(`/properties/${id}/units${archived ? '?include_archived=true' : ''}`),
  })
  const archive = useMutation({
    mutationFn: (uid: number) => api(`/units/${uid}/archive`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['units', id] })
      void qc.invalidateQueries({ queryKey: ['properties'] })
      notifyOk('Unit archived')
    },
    onError: notifyError,
  })
  const confirmArchive = (u: Unit) =>
    modals.openConfirmModal({
      title: 'Archive unit',
      children: <Text size="sm">Archive unit {u.label}? Records are kept.</Text>,
      labels: { confirm: 'Archive', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => archive.mutate(u.id),
    })

  const columns: DataColumn<Unit>[] = [
    {
      key: 'unit',
      label: 'Unit',
      render: (u) => (
        <>
          <RowKey>{u.label}</RowKey>
          {!u.is_active && (
            <>
              {' '}
              <StatusBadge status="archived" />
            </>
          )}
        </>
      ),
    },
    {
      key: 'tenant',
      label: 'Tenant',
      render: (u) =>
        u.tenant_id && u.tenant_name ? (
          <Anchor component={Link} to={`/tenants/${u.tenant_id}`} className="tenms-anchor" inherit>
            {u.tenant_name}
          </Anchor>
        ) : u.is_active ? (
          <Text span c="dimmed" inherit>
            Vacant
          </Text>
        ) : (
          <Dash />
        ),
    },
    { key: 'type', label: 'Type', render: (u) => unitTypeLabel(u.unit_type), hideOnMobile: true },
    { key: 'rent', label: 'Rent', numeric: true, render: (u) => <Money value={u.default_rent} /> },
    { key: 'meter', label: 'Water meter', render: (u) => u.water_meter_number ?? <Dash /> },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      width: 168,
      render: (u) =>
        u.is_active && (
          <Group gap={4} justify="flex-end" wrap="nowrap">
            {!u.occupied && (
              <Button
                component={Link}
                to={`/tenants/new?property=${id}&unit=${u.id}`}
                size="xs"
                variant="default"
                leftSection={<IconUserPlus size={14} stroke={2} />}
                aria-label={`Enrol a tenant in ${u.label}`}
              >
                Enrol
              </Button>
            )}
            <Tooltip label="Edit">
              <ActionIcon
                aria-label={`Edit ${u.label}`}
                onClick={() => {
                  setEditing(u)
                  setOpen(true)
                }}
              >
                <IconPencil size={18} stroke={1.75} />
              </ActionIcon>
            </Tooltip>
            <Tooltip label="Archive">
              <ActionIcon aria-label={`Archive ${u.label}`} onClick={() => confirmArchive(u)}>
                <IconArchive size={18} stroke={1.75} />
              </ActionIcon>
            </Tooltip>
          </Group>
        ),
    },
  ]
  const occupied = units.data?.filter((u) => u.is_active && u.occupied).length ?? 0
  const active = units.data?.filter((u) => u.is_active).length ?? 0

  if (property.isError)
    return (
      <>
        <PageHeader title="Property" back={{ to: '/properties', label: 'Properties' }} />
        <Alert color="red" variant="light">
          Property not found.
        </Alert>
      </>
    )
  const addButton = (variant: 'filled' | 'default') => (
    <Button
      variant={variant}
      leftSection={<IconPlus size={16} stroke={2} />}
      onClick={() => {
        setEditing(null)
        setOpen(true)
      }}
    >
      Add unit
    </Button>
  )
  const bulkButton = (
    <Button variant="default" leftSection={<IconStack2 size={16} stroke={1.75} />} onClick={() => setBulkOpen(true)}>
      Add several
    </Button>
  )
  return (
    <>
      <PageHeader
        back={{ to: '/properties', label: 'Properties' }}
        title={property.data?.name ?? <Skeleton height={28} width={240} radius="sm" />}
        description={property.data?.location ?? undefined}
        actions={
          <>
            <Switch label="Show archived" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />
            {bulkButton}
            {addButton('filled')}
          </>
        }
      />
      <SectionCard flush title="Units" description={units.data && active > 0 ? `${active} units, ${occupied} occupied, ${active - occupied} vacant` : undefined}>
        {units.isLoading && <TableSkeleton cols={5} />}
        {units.data && units.data.length === 0 && (
          <EmptyState
            icon={<IconDoor size={20} stroke={1.75} />}
            title="No units yet"
            description="Add each rentable unit with its default rent, or several numbered units at once. Tenants are enrolled into units."
            action={
              <Group gap="sm" justify="center">
                {bulkButton}
                {addButton('default')}
              </Group>
            }
          />
        )}
        {units.data && units.data.length > 0 && (
          <DataTable caption="Units" minWidth={760} rows={units.data} rowKey={(u) => u.id} columns={columns} />
        )}
      </SectionCard>
      <UnitModal propertyId={id} unit={editing} opened={open} onClose={() => setOpen(false)} />
      <BulkUnitsModal propertyId={id} opened={bulkOpen} onClose={() => setBulkOpen(false)} />
    </>
  )
}
