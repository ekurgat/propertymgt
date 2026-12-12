import { confirmAction } from '../../ui/confirm'
import { ActionIcon, Alert, Box, Button, Checkbox, Group, Menu, Modal, Select, Stack, Table, Text, TextInput, Tooltip, VisuallyHidden } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconCopy, IconDots, IconLock, IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Fragment, useMemo, useState } from 'react'
import { api } from '../../api/client'
import type { PermissionInfo, PermissionKey, RolesOut, StaffRole } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { notifyError, notifyOk } from '../../lib'
import { plural } from '../payments/payments'
import { PageHeader, SectionCard, TableSkeleton, useIsPhone } from '../../ui'

/** Unsaved ticks: role id to the permissions it would hold after Save. */
type Draft = Record<number, PermissionKey[]>

interface Group {
  name: string
  permissions: PermissionInfo[]
}

/** The catalogue in its own order, split into its groups. */
function groupPermissions(permissions: PermissionInfo[]): Group[] {
  const groups: Group[] = []
  for (const p of permissions) {
    const last = groups[groups.length - 1]
    if (last && last.name === p.group) last.permissions.push(p)
    else groups.push({ name: p.group, permissions: [p] })
  }
  return groups
}

const sameSet = (a: PermissionKey[], b: PermissionKey[]) => a.length === b.length && a.every((k) => b.includes(k))

function RoleFormModal({
  mode,
  role,
  roles,
  onClose,
  onSaved,
}: {
  mode: 'create' | 'rename'
  /** The role being renamed, or the one to copy when creating. */
  role: StaffRole | null
  roles: StaffRole[]
  onClose: () => void
  onSaved: (data: RolesOut) => void
}) {
  const form = useForm({
    initialValues: {
      name: mode === 'rename' ? (role?.name ?? '') : role ? `${role.name} copy` : '',
      copy_from: mode === 'create' && role ? String(role.id) : '',
    },
    validate: {
      name: (v) => {
        const name = v.trim()
        if (!name) return 'Name is required'
        if (name.length > 60) return 'Keep the name under 60 characters'
        const taken = roles.some((r) => r.id !== (mode === 'rename' ? role?.id : undefined) && r.name.toLowerCase() === name.toLowerCase())
        return taken ? 'Another role already has this name' : null
      },
    },
  })
  const save = useMutation({
    mutationFn: (v: typeof form.values) =>
      mode === 'rename'
        ? api<RolesOut>(`/roles/${role!.id}`, { method: 'PATCH', json: { name: v.name.trim() } })
        : api<RolesOut>('/roles', { method: 'POST', json: { name: v.name.trim(), copy_from_id: v.copy_from ? Number(v.copy_from) : null } }),
    onSuccess: (data) => {
      onSaved(data)
      notifyOk(mode === 'rename' ? 'Role renamed' : 'Role created')
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title={mode === 'rename' ? 'Rename role' : 'New role'}>
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Save this role?', confirm: 'Save role', onConfirm: () => save.mutate(v) }))}>
        <Stack gap="md">
          <TextInput label="Role name" placeholder="Caretaker, Accountant, Front desk" required data-autofocus {...form.getInputProps('name')} />
          {mode === 'create' && (
            <Select
              label="Start with"
              description="Copy another role's permissions, or start with none and tick what the role needs."
              data={[{ value: '', label: 'No permissions' }, ...roles.map((r) => ({ value: String(r.id), label: `Same as ${r.name}` }))]}
              allowDeselect={false}
              {...form.getInputProps('copy_from')}
            />
          )}
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              {mode === 'rename' ? 'Rename' : 'Create role'}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

function RoleMenu({ role, onRename, onCopy, onDelete }: { role: StaffRole; onRename: () => void; onCopy: () => void; onDelete: () => void }) {
  return (
    <Menu position="bottom-end" width={200}>
      <Menu.Target>
        <ActionIcon variant="subtle" color="gray" size="sm" aria-label={`Actions for ${role.name}`}>
          <IconDots size={16} stroke={1.75} />
        </ActionIcon>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Item leftSection={<IconPencil size={14} />} onClick={onRename}>
          Rename
        </Menu.Item>
        <Menu.Item leftSection={<IconCopy size={14} />} onClick={onCopy}>
          Duplicate
        </Menu.Item>
        <Menu.Item color="red" leftSection={<IconTrash size={14} />} onClick={onDelete} disabled={role.is_default}>
          {role.is_default ? 'Default role cannot be deleted' : 'Delete'}
        </Menu.Item>
      </Menu.Dropdown>
    </Menu>
  )
}

const membersText = (role: StaffRole) => (role.members === 0 ? 'No one yet' : plural(role.members, 'person', 'people'))

export function RolesPage() {
  const qc = useQueryClient()
  const { can } = usePermissions()
  const phone = useIsPhone()
  const { data, isLoading, isError } = useQuery({ queryKey: ['roles'], queryFn: () => api<RolesOut>('/roles') })
  const [draft, setDraft] = useState<Draft>({})
  const [modal, setModal] = useState<{ mode: 'create' | 'rename'; role: StaffRole | null } | null>(null)
  const [phoneRoleId, setPhoneRoleId] = useState<number | null>(null)

  const roles = useMemo(() => data?.roles ?? [], [data])
  const groups = useMemo(() => groupPermissions(data?.permissions ?? []), [data])
  /** Each permission's number: its place in the catalogue, counted across the groups. */
  const numbers = useMemo(() => new Map((data?.permissions ?? []).map((p, i) => [p.key, i + 1])), [data])
  const held = (role: StaffRole) => draft[role.id] ?? role.permissions
  const changed = roles.filter((r) => draft[r.id] && !sameSet(draft[r.id], r.permissions))
  const changes = changed.reduce(
    (n, r) => n + draft[r.id].filter((k) => !r.permissions.includes(k)).length + r.permissions.filter((k) => !draft[r.id].includes(k)).length,
    0,
  )

  const setHeld = (role: StaffRole, keys: PermissionKey[], on: boolean) =>
    setDraft((d) => {
      const now = new Set(d[role.id] ?? role.permissions)
      for (const k of keys) {
        if (on) now.add(k)
        else now.delete(k)
      }
      return { ...d, [role.id]: [...now] }
    })

  const store = (next: RolesOut) => {
    qc.setQueryData(['roles'], next)
    void qc.invalidateQueries({ queryKey: ['staff'] })
  }
  const save = useMutation({
    mutationFn: () =>
      api<RolesOut>('/roles/permissions', { method: 'PUT', json: { roles: changed.map((r) => ({ id: r.id, permissions: draft[r.id] })) } }),
    onSuccess: (next) => {
      store(next)
      setDraft({})
      void qc.invalidateQueries({ queryKey: ['my-permissions'] })
      notifyOk('Permissions saved')
    },
    onError: notifyError,
  })
  const remove = useMutation({
    mutationFn: (role: StaffRole) => api(`/roles/${role.id}`, { method: 'DELETE' }),
    onSuccess: (_, role) => {
      setDraft(({ [role.id]: _gone, ...rest }) => rest)
      void qc.invalidateQueries({ queryKey: ['roles'] })
      notifyOk('Role deleted')
    },
    onError: notifyError,
  })
  const confirmDelete = (role: StaffRole) =>
    modals.openConfirmModal({
      title: 'Delete role',
      children: (
        <Text size="sm">
          Delete the {role.name} role? {role.members > 0 ? 'Move its people to another role first: a role that is in use cannot be deleted.' : 'This cannot be undone.'}
        </Text>
      ),
      labels: { confirm: 'Delete', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => remove.mutate(role),
    })
  const menu = (role: StaffRole) => (
    <RoleMenu
      role={role}
      onRename={() => setModal({ mode: 'rename', role })}
      onCopy={() => setModal({ mode: 'create', role })}
      onDelete={() => confirmDelete(role)}
    />
  )

  /** One permission's tick for one role. Ticks the user does not hold themselves are locked. */
  const cell = (role: StaffRole, p: PermissionInfo, label?: boolean) => {
    const box = (
      <Checkbox
        checked={held(role).includes(p.key)}
        disabled={!can(p.key)}
        onChange={(e) => setHeld(role, [p.key], e.currentTarget.checked)}
        aria-label={label ? undefined : `${role.name}: ${p.label}`}
        label={label ? `${numbers.get(p.key)}. ${p.label}` : undefined}
        description={label ? p.description : undefined}
      />
    )
    return can(p.key) ? box : <Tooltip label="You can only change permissions you hold yourself">{<span>{box}</span>}</Tooltip>
  }
  /** Tick or clear a whole group for one role. */
  const groupCell = (role: StaffRole, g: Group) => {
    const keys = g.permissions.filter((p) => can(p.key)).map((p) => p.key)
    const on = keys.filter((k) => held(role).includes(k)).length
    return (
      <Checkbox
        checked={keys.length > 0 && on === keys.length}
        indeterminate={on > 0 && on < keys.length}
        disabled={keys.length === 0}
        onChange={() => setHeld(role, keys, on !== keys.length)}
        aria-label={`${role.name}: all of ${g.name}`}
      />
    )
  }

  const phoneRole = roles.find((r) => r.id === phoneRoleId) ?? roles[0]

  return (
    <>
      <PageHeader
        title="Roles & permissions"
        description="Choose what each staff role can see and do. Hover a permission to see what it covers. Company admins can always do everything."
        actions={
          <>
            {changes > 0 && (
              <Button variant="default" onClick={() => setDraft({})} disabled={save.isPending}>
                Discard
              </Button>
            )}
            <Button variant="default" leftSection={<IconPlus size={16} stroke={2} />} onClick={() => setModal({ mode: 'create', role: null })}>
              New role
            </Button>
            <Button onClick={() => confirmAction({ title: 'Save the permission changes?', confirm: 'Save changes', onConfirm: () => save.mutate() })} disabled={changes === 0} loading={save.isPending}>
              {changes > 0 ? `Save ${plural(changes, 'change')}` : 'Save changes'}
            </Button>
          </>
        }
      />
      <Stack gap="lg">
        {isError && (
          <Alert color="red" variant="light">
            Could not load the roles. Refresh the page to try again.
          </Alert>
        )}
        {isLoading && (
          <SectionCard flush>
            <TableSkeleton cols={4} rows={8} />
          </SectionCard>
        )}
        {data && phone && phoneRole && (
          <SectionCard>
            <Stack gap="lg">
              <Box>
                <Group gap="xs" wrap="nowrap" align="flex-end">
                  <Select
                    label="Role"
                    data={roles.map((r) => ({ value: String(r.id), label: r.name }))}
                    value={String(phoneRole.id)}
                    onChange={(v) => v && setPhoneRoleId(Number(v))}
                    allowDeselect={false}
                    style={{ flex: 1 }}
                  />
                  <Box pb={6}>{menu(phoneRole)}</Box>
                </Group>
                <Text size="xs" c="dimmed" mt={4}>
                  {membersText(phoneRole)}
                  {phoneRole.is_default ? ' · default role' : ''}
                </Text>
              </Box>
              {groups.map((g) => (
                <Box key={g.name} component="fieldset" className="tenms-perm-group">
                  <Text component="legend" fw={600} size="sm" mb="xs">
                    {g.name}
                  </Text>
                  <Stack gap="sm">
                    {g.permissions.map((p) => (
                      <Fragment key={p.key}>{cell(phoneRole, p, true)}</Fragment>
                    ))}
                  </Stack>
                </Box>
              ))}
            </Stack>
          </SectionCard>
        )}
        {data && !phone && (
          <Box className="tenms-matrix-card">
          <SectionCard flush>
            <Box className="tenms-matrix-wrap" tabIndex={0} role="region" aria-label="Permissions by role">
              <Table className="tenms-table tenms-matrix" highlightOnHover>
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th scope="col">
                      <span className="tenms-matrix-no">#</span>Permission
                    </Table.Th>
                    <Table.Th scope="col" className="tenms-matrix-role">
                      <Group gap={6} wrap="nowrap" justify="center">
                        <IconLock size={13} stroke={2} aria-hidden />
                        <Text span inherit className="tenms-matrix-role-name">
                          Admin
                        </Text>
                      </Group>
                    </Table.Th>
                    {roles.map((r) => (
                      <Table.Th key={r.id} scope="col" className="tenms-matrix-role">
                        <Group gap={2} wrap="nowrap" justify="center">
                          <Text span inherit className="tenms-matrix-role-name" title={`${r.name}: ${membersText(r)}${r.is_default ? ', default role' : ''}`}>
                            {r.name}
                          </Text>
                          {menu(r)}
                        </Group>
                      </Table.Th>
                    ))}
                  </Table.Tr>
                </Table.Thead>
                {groups.map((g) => (
                  <Table.Tbody key={g.name}>
                    <Table.Tr className="tenms-matrix-group">
                      <Table.Th scope="rowgroup">{g.name}</Table.Th>
                      <Table.Td />
                      {roles.map((r) => (
                        <Table.Td key={r.id}>{groupCell(r, g)}</Table.Td>
                      ))}
                    </Table.Tr>
                    {g.permissions.map((p) => (
                      <Table.Tr key={p.key}>
                        <Table.Th scope="row">
                          <span className="tenms-matrix-no">{numbers.get(p.key)}</span>
                          <Tooltip label={p.description} position="top-start" multiline maw={320} openDelay={250}>
                            <Text span inherit className="tenms-matrix-label">
                              {p.label}
                            </Text>
                          </Tooltip>
                          <VisuallyHidden>. {p.description}</VisuallyHidden>
                        </Table.Th>
                        <Table.Td>
                          <Checkbox checked disabled readOnly aria-label={`Company admin: ${p.label}`} />
                        </Table.Td>
                        {roles.map((r) => (
                          <Table.Td key={r.id} data-changed={held(r).includes(p.key) !== r.permissions.includes(p.key) || undefined}>
                            {cell(r, p)}
                          </Table.Td>
                        ))}
                      </Table.Tr>
                    ))}
                  </Table.Tbody>
                ))}
              </Table>
            </Box>
          </SectionCard>
          </Box>
        )}
      </Stack>
      {modal && <RoleFormModal mode={modal.mode} role={modal.role} roles={roles} onClose={() => setModal(null)} onSaved={store} />}
    </>
  )
}
