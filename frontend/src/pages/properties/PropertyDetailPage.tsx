import { ActionIcon, Alert, Button, Group, Skeleton, Switch, Table, Text, Tooltip, VisuallyHidden } from '@mantine/core'
import { modals } from '@mantine/modals'
import { IconArchive, IconDoor, IconPencil, IconPlus } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { Property, Unit } from '../../api/types'
import { notifyError, notifyOk, unitTypeLabel } from '../../lib'
import { DataTable, EmptyState, Money, NumTd, NumTh, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton } from '../../ui'
import { UnitModal } from './UnitModal'

export function PropertyDetailPage() {
  const id = Number(useParams().id)
  const qc = useQueryClient()
  const [archived, setArchived] = useState(false)
  const [editing, setEditing] = useState<Unit | null>(null)
  const [open, setOpen] = useState(false)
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
  return (
    <>
      <PageHeader
        back={{ to: '/properties', label: 'Properties' }}
        title={property.data?.name ?? <Skeleton height={28} width={240} radius="sm" />}
        description={property.data?.location ?? undefined}
        actions={
          <>
            <Switch label="Show archived" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />
            {addButton('filled')}
          </>
        }
      />
      <SectionCard flush title="Units">
        {units.isLoading && <TableSkeleton cols={5} />}
        {units.data && units.data.length === 0 && (
          <EmptyState
            icon={<IconDoor size={20} stroke={1.75} />}
            title="No units yet."
            description="Add each rentable unit with its default rent and water meter number. Tenants are enrolled into units."
            action={addButton('default')}
          />
        )}
        {units.data && units.data.length > 0 && (
          <DataTable minWidth={600}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Unit</Table.Th>
                <Table.Th>Type</Table.Th>
                <NumTh>Rent</NumTh>
                <Table.Th>Water meter</Table.Th>
                <Table.Th w={96}>
                  <VisuallyHidden>Actions</VisuallyHidden>
                </Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {units.data.map((u) => (
                <Table.Tr key={u.id}>
                  <Table.Td>
                    <RowKey>{u.label}</RowKey>
                    {!u.is_active && (
                      <>
                        {' '}
                        <StatusBadge status="archived" />
                      </>
                    )}
                  </Table.Td>
                  <Table.Td>{unitTypeLabel(u.unit_type)}</Table.Td>
                  <NumTd>
                    <Money value={u.default_rent} />
                  </NumTd>
                  <Table.Td c={u.water_meter_number ? undefined : 'dimmed'}>{u.water_meter_number ?? '—'}</Table.Td>
                  <Table.Td>
                    {u.is_active && (
                      <Group gap={2} justify="flex-end" wrap="nowrap">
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
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </DataTable>
        )}
      </SectionCard>
      <UnitModal propertyId={id} unit={editing} opened={open} onClose={() => setOpen(false)} />
    </>
  )
}
