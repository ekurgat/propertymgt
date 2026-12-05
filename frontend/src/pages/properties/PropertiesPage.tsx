import { ActionIcon, Alert, Button, Group, Modal, Stack, Switch, Table, Text, TextInput, Tooltip, VisuallyHidden } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconArchive, IconBuildingCommunity, IconPlus } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { Property } from '../../api/types'
import { notifyError, notifyOk } from '../../lib'
import { DataTable, EmptyState, NumTd, NumTh, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton } from '../../ui'

function NewPropertyModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { name: '', location: '' },
    validate: { name: (v) => (v.trim() ? null : 'Name is required') },
  })
  const create = useMutation({
    mutationFn: (v: { name: string; location: string }) =>
      api<Property>('/properties', { method: 'POST', json: { name: v.name.trim(), location: v.location.trim() } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['properties'] })
      notifyOk('Property created')
      form.reset()
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened={opened} onClose={onClose} title="New property">
      <form onSubmit={form.onSubmit((v) => create.mutate(v))}>
        <Stack gap="md">
          <TextInput label="Name" required data-autofocus {...form.getInputProps('name')} />
          <TextInput label="Location" {...form.getInputProps('location')} />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={create.isPending}>
              Create
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function PropertiesPage() {
  const qc = useQueryClient()
  const [archived, setArchived] = useState(false)
  const [creating, setCreating] = useState(false)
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

  const newButton = (variant: 'filled' | 'default') => (
    <Button variant={variant} leftSection={<IconPlus size={16} stroke={2} />} onClick={() => setCreating(true)}>
      New property
    </Button>
  )

  return (
    <>
      <PageHeader
        title="Properties"
        description="Buildings and their units. Open a property to manage its units, rents and water meters."
        actions={
          <>
            <Switch label="Show archived" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />
            {newButton('filled')}
          </>
        }
      />
      <SectionCard flush>
        {isLoading && <TableSkeleton cols={5} />}
        {isError && (
          <Alert color="red" variant="light" m="md">
            Could not load properties.
          </Alert>
        )}
        {data && data.length === 0 && (
          <EmptyState
            icon={<IconBuildingCommunity size={20} stroke={1.75} />}
            title="No properties yet."
            description="Add your first building, then add its units with their rent and water meter."
            action={newButton('default')}
          />
        )}
        {data && data.length > 0 && (
          <DataTable minWidth={560}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Name</Table.Th>
                <Table.Th>Location</Table.Th>
                <NumTh>Units</NumTh>
                <NumTh>Occupied</NumTh>
                <Table.Th w={56}>
                  <VisuallyHidden>Actions</VisuallyHidden>
                </Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.map((p) => (
                <Table.Tr key={p.id}>
                  <Table.Td>
                    <RowKey to={`/properties/${p.id}`}>{p.name}</RowKey>
                    {!p.is_active && (
                      <>
                        {' '}
                        <StatusBadge status="archived" />
                      </>
                    )}
                  </Table.Td>
                  <Table.Td c={p.location ? undefined : 'dimmed'}>{p.location ?? '—'}</Table.Td>
                  <NumTd>{p.unit_count}</NumTd>
                  <NumTd>{p.occupied_count}</NumTd>
                  <Table.Td ta="right">
                    {p.is_active && (
                      <Tooltip label="Archive">
                        <ActionIcon variant="subtle" color="gray" aria-label={`Archive ${p.name}`} onClick={() => confirmArchive(p)}>
                          <IconArchive size={18} stroke={1.75} />
                        </ActionIcon>
                      </Tooltip>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </DataTable>
        )}
      </SectionCard>
      <NewPropertyModal opened={creating} onClose={() => setCreating(false)} />
    </>
  )
}
