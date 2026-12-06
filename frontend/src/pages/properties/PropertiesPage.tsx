import { ActionIcon, Alert, Button, Group, Modal, Stack, Switch, Text, TextInput, Tooltip } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconArchive, IconBuildingCommunity, IconDoor, IconPlus } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import type { Property } from '../../api/types'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'

function NewPropertyModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const form = useForm({
    initialValues: { name: '', location: '' },
    validate: { name: (v) => (v.trim() ? null : 'Name is required') },
  })
  const create = useMutation({
    mutationFn: (v: { name: string; location: string }) =>
      api<Property>('/properties', { method: 'POST', json: { name: v.name.trim(), location: v.location.trim() } }),
    onSuccess: (created) => {
      void qc.invalidateQueries({ queryKey: ['properties'] })
      notifyOk('Property created. Now add its units.')
      form.reset()
      onClose()
      // Straight to the new property, where its units are added.
      if (created?.id) navigate(`/properties/${created.id}`)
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
    { key: 'location', label: 'Location', render: (p) => p.location ?? <Dash /> },
    { key: 'units', label: 'Units', numeric: true, render: (p) => p.unit_count },
    { key: 'occupied', label: 'Occupied', numeric: true, render: (p) => p.occupied_count },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      width: 190,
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
          <Tooltip label="Archive">
            <ActionIcon variant="subtle" color="gray" aria-label={`Archive ${p.name}`} onClick={() => confirmArchive(p)}>
              <IconArchive size={18} stroke={1.75} />
            </ActionIcon>
          </Tooltip>
          </Group>
        ),
    },
  ]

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
            title="No properties yet"
            description="Add your first building, then add its units with their rent and water meter."
            action={newButton('default')}
          />
        )}
        {data && data.length > 0 && (
          <DataTable caption="Properties" minWidth={560} rows={data} rowKey={(p) => p.id} columns={columns} />
        )}
      </SectionCard>
      <NewPropertyModal opened={creating} onClose={() => setCreating(false)} />
    </>
  )
}
