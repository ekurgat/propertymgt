import { ActionIcon, Anchor, Button, Group, Loader, Stack, Switch, Table, Text, Title } from '@mantine/core'
import { modals } from '@mantine/modals'
import { IconArchive, IconPencil } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { Property, Unit } from '../../api/types'
import { formatKsh } from '../../format'
import { notifyError, notifyOk, unitTypeLabel } from '../../lib'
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

  if (property.isError) return <Text c="red">Property not found.</Text>
  return (
    <Stack>
      <Anchor component={Link} to="/properties" size="sm">
        ← Properties
      </Anchor>
      <Group justify="space-between">
        <div>
          <Title order={2}>{property.data?.name ?? <Loader size="sm" />}</Title>
          {property.data?.location && <Text c="dimmed">{property.data.location}</Text>}
        </div>
        <Group>
          <Switch label="Show archived" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />
          <Button
            onClick={() => {
              setEditing(null)
              setOpen(true)
            }}
          >
            Add unit
          </Button>
        </Group>
      </Group>
      {units.isLoading && <Loader />}
      {units.data && (
        <Table highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Unit</Table.Th>
              <Table.Th>Type</Table.Th>
              <Table.Th>Rent</Table.Th>
              <Table.Th>Water meter</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {units.data.map((u) => (
              <Table.Tr key={u.id}>
                <Table.Td>
                  {u.label}
                  {!u.is_active && (
                    <Text span c="dimmed" size="xs">
                      {' '}
                      (archived)
                    </Text>
                  )}
                </Table.Td>
                <Table.Td>{unitTypeLabel(u.unit_type)}</Table.Td>
                <Table.Td>{formatKsh(u.default_rent)}</Table.Td>
                <Table.Td>{u.water_meter_number ?? '—'}</Table.Td>
                <Table.Td>
                  {u.is_active && (
                    <Group gap={4} justify="flex-end">
                      <ActionIcon
                        variant="subtle"
                        aria-label={`Edit ${u.label}`}
                        onClick={() => {
                          setEditing(u)
                          setOpen(true)
                        }}
                      >
                        <IconPencil size={18} />
                      </ActionIcon>
                      <ActionIcon variant="subtle" color="red" aria-label={`Archive ${u.label}`} onClick={() => confirmArchive(u)}>
                        <IconArchive size={18} />
                      </ActionIcon>
                    </Group>
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
            {units.data.length === 0 && (
              <Table.Tr>
                <Table.Td colSpan={5}>
                  <Text c="dimmed">No units yet.</Text>
                </Table.Td>
              </Table.Tr>
            )}
          </Table.Tbody>
        </Table>
      )}
      <UnitModal propertyId={id} unit={editing} opened={open} onClose={() => setOpen(false)} />
    </Stack>
  )
}
