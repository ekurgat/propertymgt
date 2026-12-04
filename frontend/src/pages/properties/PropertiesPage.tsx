import { ActionIcon, Button, Group, Loader, Modal, Stack, Switch, Table, Text, TextInput, Title } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconArchive } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { Property } from '../../api/types'
import { notifyError, notifyOk } from '../../lib'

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
        <Stack>
          <TextInput label="Name" required data-autofocus {...form.getInputProps('name')} />
          <TextInput label="Location" {...form.getInputProps('location')} />
          <Button type="submit" loading={create.isPending}>
            Create
          </Button>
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

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Properties</Title>
        <Group>
          <Switch label="Show archived" checked={archived} onChange={(e) => setArchived(e.currentTarget.checked)} />
          <Button onClick={() => setCreating(true)}>New property</Button>
        </Group>
      </Group>
      {isLoading && <Loader />}
      {isError && <Text c="red">Could not load properties.</Text>}
      {data && (
        <Table highlightOnHover>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Name</Table.Th>
              <Table.Th>Location</Table.Th>
              <Table.Th>Units</Table.Th>
              <Table.Th>Occupied</Table.Th>
              <Table.Th />
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {data.map((p) => (
              <Table.Tr key={p.id}>
                <Table.Td>
                  <Text component={Link} to={`/properties/${p.id}`} fw={500}>
                    {p.name}
                  </Text>
                  {!p.is_active && (
                    <Text span c="dimmed" size="xs">
                      {' '}
                      (archived)
                    </Text>
                  )}
                </Table.Td>
                <Table.Td>{p.location ?? '—'}</Table.Td>
                <Table.Td>{p.unit_count}</Table.Td>
                <Table.Td>{p.occupied_count}</Table.Td>
                <Table.Td>
                  {p.is_active && (
                    <ActionIcon variant="subtle" color="red" aria-label={`Archive ${p.name}`} onClick={() => confirmArchive(p)}>
                      <IconArchive size={18} />
                    </ActionIcon>
                  )}
                </Table.Td>
              </Table.Tr>
            ))}
            {data.length === 0 && (
              <Table.Tr>
                <Table.Td colSpan={5}>
                  <Text c="dimmed">No properties yet.</Text>
                </Table.Td>
              </Table.Tr>
            )}
          </Table.Tbody>
        </Table>
      )}
      <NewPropertyModal opened={creating} onClose={() => setCreating(false)} />
    </Stack>
  )
}
