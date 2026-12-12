import { ActionIcon, Alert, Anchor, Box, Button, Group, Skeleton, Stack, Switch, Text, Tooltip } from '@mantine/core'
import { modals } from '@mantine/modals'
import { IconArchive, IconBuilding, IconBuildingEstate, IconDoor, IconMap2, IconMapPin, IconPencil, IconPlus, IconStack2, IconUserPlus } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { lazy, Suspense, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { Property, Unit } from '../../api/types'
import { notifyError, notifyOk, unitTypeLabel } from '../../lib'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { BulkUnitsModal } from './BulkUnitsModal'
import { PropertyFormModal } from './PropertyFormModal'
import { UnitModal } from './UnitModal'
import { usePermissions } from '../../auth/permissions'

const PropertyMap = lazy(() => import('./PropertyMap'))

export function PropertyDetailPage() {
  const { can } = usePermissions()
  const id = Number(useParams().id)
  const qc = useQueryClient()
  const [archived, setArchived] = useState(false)
  const [editing, setEditing] = useState<Unit | null>(null)
  const [open, setOpen] = useState(false)
  const [editingProperty, setEditingProperty] = useState(false)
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
            {!u.occupied && can('tenants.manage') && (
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
            {can('properties.manage') && (
              <>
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
              </>
            )}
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
  const addButton = (variant: 'filled' | 'default') =>
    can('properties.manage') && (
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
  const bulkButton = can('properties.manage') && (
    <Button variant="default" leftSection={<IconStack2 size={16} stroke={1.75} />} onClick={() => setBulkOpen(true)}>
      Add several
    </Button>
  )
  const place = property.data
  const area = place && [place.sub_county, place.county && `${place.county} County`].filter(Boolean).join(', ')
  return (
    <div className="tenms-dense">
      <PageHeader
        back={{ to: '/properties', label: 'Properties' }}
        title={property.data?.name ?? <Skeleton height={28} width={240} radius="sm" />}
        lead={
          <span className="tenms-avatar tenms-avatar-lg" aria-hidden>
            <IconBuilding size={22} stroke={1.6} />
          </span>
        }
        description={
          place && (place.estate || place.location || area) ? (
            <span className="tenms-meta">
            {place.estate && (
              <span>
                <IconBuildingEstate size={14} stroke={1.75} aria-hidden />
                {place.estate}
              </span>
            )}
            {place.location && (
              <span>
                <IconMapPin size={14} stroke={1.75} aria-hidden />
                {place.location}
              </span>
            )}
            {area && (
              <span>
                <IconMap2 size={14} stroke={1.75} aria-hidden />
                {area}
              </span>
            )}
          </span>
          ) : undefined
        }
        actions={
          <>
            <Switch label="Show archived" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />
            {property.data?.is_active && can('properties.manage') && (
              <Button variant="default" leftSection={<IconPencil size={16} stroke={1.75} />} onClick={() => setEditingProperty(true)}>
                Edit property
              </Button>
            )}
            {bulkButton}
            {addButton('filled')}
          </>
        }
      />
      <PropertyFormModal opened={editingProperty} property={property.data ?? null} onClose={() => setEditingProperty(false)} />
      {property.data && (property.data.notes || property.data.latitude != null) && (
        <Box mb="md">
        <SectionCard title="Place">
          <Stack gap="md">
            {property.data.notes && (
              <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
                {property.data.notes}
              </Text>
            )}
            {property.data.latitude != null && property.data.longitude != null && (
              <Suspense fallback={<Skeleton height={220} radius="md" />}>
                <PropertyMap value={{ lat: property.data.latitude, lng: property.data.longitude }} height={220} label={`Map showing ${property.data.name}`} />
              </Suspense>
            )}
          </Stack>
        </SectionCard>
        </Box>
      )}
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
    </div>
  )
}
