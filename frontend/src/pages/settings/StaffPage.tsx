import { ActionIcon, Alert, Button, Group, Modal, Select, Stack, Text, TextInput, Tooltip } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconMailPlus, IconUserOff } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { StaffInvitation, StaffMember } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { notifyError, notifyOk, ROLE_LABELS } from '../../lib'
import { formatDate } from '../../dates'
import { Dash, DataTable, EmptyState, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'

function InviteModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { full_name: '', email: '', role: 'company_staff' },
    validate: {
      full_name: (v) => (v.trim() ? null : 'Name is required'),
      email: (v) => (/^\S+@\S+$/.test(v.trim()) ? null : 'Enter a valid email'),
    },
  })
  const invite = useMutation({
    mutationFn: (v: typeof form.values) =>
      api('/staff/invitations', { method: 'POST', json: { ...v, full_name: v.full_name.trim(), email: v.email.trim() } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['staff'] })
      notifyOk('Invitation sent')
      form.reset()
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened={opened} onClose={onClose} title="Invite staff member">
      <form onSubmit={form.onSubmit((v) => invite.mutate(v))}>
        <Stack gap="md">
          <TextInput label="Full name" required data-autofocus {...form.getInputProps('full_name')} />
          <TextInput label="Email" required {...form.getInputProps('email')} />
          <Select
            label="Role"
            allowDeselect={false}
            data={[{ value: 'company_staff', label: 'Staff' }, { value: 'company_admin', label: 'Admin' }]}
            {...form.getInputProps('role')}
          />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={invite.isPending}>
              Send invitation
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function StaffPage() {
  const { me } = useAuth()
  const qc = useQueryClient()
  const isAdmin = me?.companies.find((c) => c.id === me.active_company_id)?.role === 'company_admin'
  const [inviting, setInviting] = useState(false)
  const { data, isLoading, isError } = useQuery({
    queryKey: ['staff'],
    queryFn: () => api<{ members: StaffMember[]; invitations: StaffInvitation[] }>('/staff'),
  })
  const deactivate = useMutation({
    mutationFn: (id: number) => api(`/staff/${id}/deactivate`, { method: 'POST' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['staff'] })
      notifyOk('Member deactivated')
    },
    onError: notifyError,
  })
  const confirmDeactivate = (m: StaffMember) =>
    modals.openConfirmModal({
      title: 'Deactivate member',
      children: <Text size="sm">Deactivate {m.full_name}? They will no longer be able to access this company.</Text>,
      labels: { confirm: 'Deactivate', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => deactivate.mutate(m.membership_id),
    })

  const memberColumns: DataColumn<StaffMember>[] = [
    { key: 'name', label: 'Name', render: (m) => <RowKey>{m.full_name}</RowKey> },
    { key: 'email', label: 'Email', render: (m) => m.email },
    { key: 'role', label: 'Role', render: (m) => ROLE_LABELS[m.role] ?? m.role },
    { key: 'status', label: 'Status', render: (m) => <StatusBadge status={m.is_active ? 'active' : 'inactive'} /> },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      width: 56,
      render: (m) =>
        isAdmin &&
        m.is_active && (
          <Tooltip label="Deactivate">
            <ActionIcon aria-label={`Deactivate ${m.full_name}`} onClick={() => confirmDeactivate(m)}>
              <IconUserOff size={18} stroke={1.75} />
            </ActionIcon>
          </Tooltip>
        ),
    },
  ]
  const inviteColumns: DataColumn<StaffInvitation>[] = [
    { key: 'name', label: 'Name', render: (i) => (i.full_name ? <RowKey>{i.full_name}</RowKey> : <Dash />) },
    { key: 'email', label: 'Email', render: (i) => i.email },
    { key: 'role', label: 'Role', render: (i) => ROLE_LABELS[i.role] ?? i.role },
    { key: 'expires', label: 'Expires', numeric: true, render: (i) => formatDate(i.expires_at) },
  ]

  return (
    <>
      <PageHeader
        title="Staff"
        description="People who can sign in to this company's back office."
        actions={
          isAdmin && (
            <Button leftSection={<IconMailPlus size={16} stroke={2} />} onClick={() => setInviting(true)}>
              Invite staff
            </Button>
          )
        }
      />
      <Stack gap="lg">
        {isError && (
          <Alert color="red" variant="light">
            Could not load the staff list. Refresh the page to try again.
          </Alert>
        )}
        <SectionCard flush title="Members">
          {isLoading && <TableSkeleton cols={5} />}
          {data && (
            <DataTable caption="Members" minWidth={620} rows={data.members} rowKey={(m) => m.membership_id} columns={memberColumns} />
          )}
        </SectionCard>
        <SectionCard flush title="Pending invitations">
          {isLoading && <TableSkeleton cols={4} rows={2} />}
          {data && data.invitations.length === 0 && (
            <EmptyState
              title="No pending invitations"
              description={isAdmin ? 'Invite a colleague and they will get an email link to join this company.' : undefined}
            />
          )}
          {data && data.invitations.length > 0 && (
            <DataTable caption="Pending invitations" minWidth={560} rows={data.invitations} rowKey={(i) => i.invitation_id} columns={inviteColumns} />
          )}
        </SectionCard>
      </Stack>
      <InviteModal opened={inviting} onClose={() => setInviting(false)} />
    </>
  )
}
