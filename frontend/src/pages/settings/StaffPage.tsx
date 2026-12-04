import { ActionIcon, Badge, Button, Group, Loader, Modal, Select, Stack, Table, Text, TextInput, Title } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconUserOff } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { StaffInvitation, StaffMember } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { notifyError, notifyOk, ROLE_LABELS } from '../../lib'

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
        <Stack>
          <TextInput label="Full name" required {...form.getInputProps('full_name')} />
          <TextInput label="Email" required {...form.getInputProps('email')} />
          <Select
            label="Role"
            allowDeselect={false}
            data={[{ value: 'company_staff', label: 'Staff' }, { value: 'company_admin', label: 'Admin' }]}
            {...form.getInputProps('role')}
          />
          <Button type="submit" loading={invite.isPending}>
            Send invitation
          </Button>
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
  const { data, isLoading } = useQuery({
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

  return (
    <Stack>
      <Group justify="space-between">
        <Title order={2}>Staff</Title>
        {isAdmin && <Button onClick={() => setInviting(true)}>Invite staff</Button>}
      </Group>
      {isLoading && <Loader />}
      {data && (
        <>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Name</Table.Th>
                <Table.Th>Email</Table.Th>
                <Table.Th>Role</Table.Th>
                <Table.Th>Status</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.members.map((m) => (
                <Table.Tr key={m.membership_id}>
                  <Table.Td>{m.full_name}</Table.Td>
                  <Table.Td>{m.email}</Table.Td>
                  <Table.Td>{ROLE_LABELS[m.role] ?? m.role}</Table.Td>
                  <Table.Td>
                    <Badge color={m.is_active ? 'teal' : 'gray'}>{m.is_active ? 'Active' : 'Inactive'}</Badge>
                  </Table.Td>
                  <Table.Td>
                    {isAdmin && m.is_active && (
                      <ActionIcon variant="subtle" color="red" aria-label={`Deactivate ${m.full_name}`} onClick={() => confirmDeactivate(m)}>
                        <IconUserOff size={18} />
                      </ActionIcon>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
          <Title order={4}>Pending invitations</Title>
          <Table>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Name</Table.Th>
                <Table.Th>Email</Table.Th>
                <Table.Th>Role</Table.Th>
                <Table.Th>Expires</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {data.invitations.map((i) => (
                <Table.Tr key={i.invitation_id}>
                  <Table.Td>{i.full_name ?? '—'}</Table.Td>
                  <Table.Td>{i.email}</Table.Td>
                  <Table.Td>{ROLE_LABELS[i.role] ?? i.role}</Table.Td>
                  <Table.Td>{new Date(i.expires_at).toLocaleDateString()}</Table.Td>
                </Table.Tr>
              ))}
              {data.invitations.length === 0 && (
                <Table.Tr>
                  <Table.Td colSpan={4}>
                    <Text c="dimmed">No pending invitations.</Text>
                  </Table.Td>
                </Table.Tr>
              )}
            </Table.Tbody>
          </Table>
        </>
      )}
      <InviteModal opened={inviting} onClose={() => setInviting(false)} />
    </Stack>
  )
}
