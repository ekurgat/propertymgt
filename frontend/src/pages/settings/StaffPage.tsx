import { confirmAction } from '../../ui/confirm'
import { ActionIcon, Alert, Button, Group, Modal, PasswordInput, Select, Stack, Text, TextInput, Tooltip } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconUserOff, IconUserPlus } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { RolesOut, StaffInvitation, StaffMember, StaffRole } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { notifyError, notifyOk, ROLE_LABELS } from '../../lib'
import { formatDate } from '../../dates'
import { Dash, DataTable, EmptyState, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'

/** Role choices of the invite form: each staff role, plus Admin for company admins. */
function roleChoices(roles: StaffRole[], withAdmin: boolean) {
  const staff = roles.length > 0 ? roles.map((r) => ({ value: `staff:${r.id}`, label: r.name })) : [{ value: 'company_staff', label: 'Staff' }]
  return withAdmin ? [...staff, { value: 'company_admin', label: 'Admin (can do everything)' }] : staff
}

function InviteModal({ opened, onClose, roles, withAdmin }: { opened: boolean; onClose: () => void; roles: StaffRole[]; withAdmin: boolean }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { full_name: '', email: '', role: '', password: '' },
    validate: {
      full_name: (v) => (v.trim() ? null : 'Name is required'),
      email: (v) => (/^\S+@\S+$/.test(v.trim()) ? null : 'Enter a valid email'),
      password: (v) => (v && v.length < 8 ? 'Use at least 8 characters, or leave it blank to send an invitation' : null),
    },
  })
  const choices = roleChoices(roles, withAdmin)
  const invite = useMutation({
    mutationFn: (v: typeof form.values) => {
      const picked = v.role || choices[0].value
      const role = picked.startsWith('staff:') ? { role: 'company_staff', role_id: Number(picked.slice(6)) } : { role: picked }
      const person = { ...role, full_name: v.full_name.trim(), email: v.email.trim() }
      // With a starting password the user exists at once; without, they get an email link.
      return v.password ? api('/staff', { method: 'POST', json: { ...person, password: v.password } }) : api('/staff/invitations', { method: 'POST', json: person })
    },
    onSuccess: (_, v) => {
      void qc.invalidateQueries({ queryKey: ['staff'] })
      void qc.invalidateQueries({ queryKey: ['roles'] })
      notifyOk(v.password ? 'User added. Give them the starting password.' : 'Invitation sent')
      form.reset()
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened={opened} onClose={onClose} title="Add user">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: v.password ? 'Add this user?' : 'Send this invitation?', confirm: v.password ? 'Add user' : 'Send invitation', onConfirm: () => invite.mutate(v) }))}>
        <Stack gap="md">
          <TextInput label="Full name" required data-autofocus {...form.getInputProps('full_name')} />
          <TextInput label="Email" required {...form.getInputProps('email')} />
          <Select
            label="Role"
            allowDeselect={false}
            data={choices}
            {...form.getInputProps('role')}
            value={form.values.role || choices[0].value}
          />
          <PasswordInput
            label="Starting password"
            description="Set one to add the user right away and pass it on to them. Leave it blank to email an invitation link instead, so they choose their own."
            autoComplete="new-password"
            {...form.getInputProps('password')}
          />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={invite.isPending}>
              {form.values.password ? 'Add user' : 'Send invitation'}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function StaffPage() {
  const qc = useQueryClient()
  const { can, isAdmin } = usePermissions()
  const canManage = can('settings.staff')
  const [inviting, setInviting] = useState(false)
  const { data, isLoading, isError } = useQuery({
    queryKey: ['staff'],
    queryFn: () => api<{ members: StaffMember[]; invitations: StaffInvitation[] }>('/staff'),
  })
  const rolesQuery = useQuery({ queryKey: ['roles'], queryFn: () => api<RolesOut>('/roles'), enabled: canManage || can('settings.roles') })
  const roles = rolesQuery.data?.roles ?? []
  const defaultRole = roles.find((r) => r.is_default)
  const setRole = useMutation({
    mutationFn: ({ id, roleId }: { id: number; roleId: number }) => api(`/staff/${id}/role`, { method: 'PUT', json: { role_id: roleId } }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['staff'] })
      void qc.invalidateQueries({ queryKey: ['roles'] })
      void qc.invalidateQueries({ queryKey: ['my-permissions'] })
      notifyOk('Role changed')
    },
    onError: notifyError,
  })
  /** A member's role: Admin, or the staff role (a picker for those who manage staff). */
  const roleCell = (m: StaffMember) => {
    if (m.role !== 'company_staff') return ROLE_LABELS[m.role] ?? m.role
    const name = m.role_name ?? defaultRole?.name ?? 'Staff'
    if (!canManage || !m.is_active || roles.length < 2) return name
    return (
      <Select
        size="xs"
        w={180}
        aria-label={`Role of ${m.full_name}`}
        data={roles.map((r) => ({ value: String(r.id), label: r.name }))}
        value={String(m.role_id ?? defaultRole?.id ?? '')}
        onChange={(v) => v && confirmAction({ title: `Change the role of ${m.full_name}?`, confirm: 'Change role', onConfirm: () => setRole.mutate({ id: m.membership_id, roleId: Number(v) }) })}
        allowDeselect={false}
        disabled={setRole.isPending}
      />
    )
  }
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
    { key: 'role', label: 'Role', render: roleCell },
    { key: 'status', label: 'Status', render: (m) => <StatusBadge status={m.is_active ? 'active' : 'inactive'} /> },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      width: 56,
      render: (m) =>
        canManage &&
        m.is_active &&
        (isAdmin || m.role !== 'company_admin') && (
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
    {
      key: 'role',
      label: 'Role',
      render: (i) => (i.role === 'company_staff' ? (roles.find((r) => r.id === i.role_id)?.name ?? defaultRole?.name ?? 'Staff') : (ROLE_LABELS[i.role] ?? i.role)),
    },
    { key: 'expires', label: 'Expires', numeric: true, render: (i) => formatDate(i.expires_at) },
  ]

  return (
    <>
      <PageHeader
        title="Users"
        description={canManage ? 'Add the people who work in this company and choose the role each one has.' : undefined}
        actions={
          canManage && (
            <Button leftSection={<IconUserPlus size={16} stroke={2} />} onClick={() => setInviting(true)}>
              Add user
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
              description={canManage ? 'People added without a starting password appear here until they accept their email invitation.' : undefined}
            />
          )}
          {data && data.invitations.length > 0 && (
            <DataTable caption="Pending invitations" minWidth={560} rows={data.invitations} rowKey={(i) => i.invitation_id} columns={inviteColumns} />
          )}
        </SectionCard>
      </Stack>
      <InviteModal opened={inviting} onClose={() => setInviting(false)} roles={roles} withAdmin={isAdmin} />
    </>
  )
}
