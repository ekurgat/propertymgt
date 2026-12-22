import { confirmAction } from '../../ui/confirm'
import { Alert, Button, Checkbox, Group, Modal, SegmentedControl, Select, SimpleGrid, Stack, Tabs, Text, Textarea, TextInput, UnstyledButton } from '@mantine/core'
import { useForm } from '@mantine/form'
import { IconPlus, IconTool } from '@tabler/icons-react'
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { MaintenanceCategory, MaintenanceIn, MaintenanceKind, MaintenancePatch, MaintenancePriority, MaintenanceRequest, MaintenanceStatus, Property, Unit } from '../../api/types'
import { formatDate, formatDateTime } from '../../dates'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, PageHeader, SectionCard, StatusBadge, TableSkeleton, useIsPhone, type DataColumn } from '../../ui'
import { plural } from '../payments/payments'
import { CATEGORY_OPTIONS, categoryLabel, daysLabel, KIND_OPTIONS, kindLabel, maintenanceKeys, PRIORITY_OPTIONS, STATUS_OPTIONS } from './maintenance'
import { usePermissions } from '../../auth/permissions'
import { ExpenseFormModal } from './ExpenseFormModal'
import { ExpensesTab } from './ExpensesTab'
import { RequestCosts } from './RequestCosts'

/** Invalidate the list and the dashboard (its open_maintenance drives the sidebar badge). */
function useRefreshMaintenance() {
  const qc = useQueryClient()
  return () => {
    void qc.invalidateQueries({ queryKey: maintenanceKeys.all })
    void qc.invalidateQueries({ queryKey: ['dashboard'] })
    void qc.invalidateQueries({ queryKey: ['reports', 'maintenance'] })
  }
}

const where = (r: MaintenanceRequest) => (r.unit_label ? `${r.unit_label}, ${r.property_name}` : `${r.property_name} (common area)`)

export function NewRequestModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const phone = useIsPhone()
  const refresh = useRefreshMaintenance()
  const form = useForm({
    initialValues: {
      property_id: null as string | null,
      unit_id: null as string | null,
      kind: 'maintenance' as MaintenanceKind,
      category: 'plumbing' as MaintenanceCategory,
      priority: 'normal' as MaintenancePriority,
      title: '',
      description: '',
    },
    validate: {
      property_id: (v) => (v ? null : 'Choose a property'),
      title: (v) => (!v.trim() ? 'Give the request a short title' : v.trim().length > 120 ? 'Keep the title to 120 characters' : null),
      description: (v) => (!v.trim() ? 'Describe the problem' : v.length > 4000 ? 'Keep the description to 4000 characters' : null),
    },
  })
  const { reset } = form
  useEffect(() => {
    if (opened) reset()
  }, [opened, reset])
  const properties = useQuery({ queryKey: ['properties', { archived: false }], queryFn: () => api<Property[]>('/properties'), enabled: opened })
  const pid = form.values.property_id
  const units = useQuery({ queryKey: ['units', Number(pid)], queryFn: () => api<Unit[]>(`/properties/${pid}/units`), enabled: opened && Boolean(pid) })

  const create = useMutation({
    mutationFn: (v: typeof form.values) => {
      const json: MaintenanceIn = {
        property_id: Number(v.property_id),
        unit_id: v.unit_id ? Number(v.unit_id) : null,
        kind: v.kind,
        category: v.category,
        priority: v.priority,
        title: v.title.trim(),
        description: v.description.trim(),
      }
      return api<MaintenanceRequest>('/maintenance', { method: 'POST', json })
    },
    onSuccess: () => {
      refresh()
      notifyOk('Request logged')
      onClose()
    },
    onError: notifyError,
  })

  return (
    <Modal opened={opened} onClose={onClose} title="New request" size="lg" fullScreen={phone}>
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Log this request?', confirm: 'Log request', onConfirm: () => create.mutate(v) }))}>
        <Stack gap="sm">
          <SegmentedControl aria-label="Kind" data={KIND_OPTIONS} {...form.getInputProps('kind')} />
          <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm" verticalSpacing="sm">
            <Select
              label="Property"
              required
              searchable
              data={(properties.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
              {...form.getInputProps('property_id')}
              onChange={(v) => {
                form.setFieldValue('property_id', v)
                form.setFieldValue('unit_id', null)
              }}
            />
            <Select
              label="Unit"
              placeholder="Common area"
              clearable
              searchable
              disabled={!pid}
              data={(units.data ?? []).filter((u) => u.is_active).map((u) => ({ value: String(u.id), label: u.tenant_name ? `${u.label} · ${u.tenant_name}` : u.label }))}
              {...form.getInputProps('unit_id')}
            />
            <Select label="Category" required allowDeselect={false} data={CATEGORY_OPTIONS} {...form.getInputProps('category')} />
            <Select label="Priority" required allowDeselect={false} data={PRIORITY_OPTIONS} {...form.getInputProps('priority')} />
          </SimpleGrid>
          <TextInput label="Title" required maxLength={120} placeholder="Kitchen sink leaking" {...form.getInputProps('title')} />
          <Textarea label="Description" required rows={4} maxLength={4000} {...form.getInputProps('description')} />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={create.isPending}>
              Log request
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function UpdateRequestModal({ request, onClose }: { request: MaintenanceRequest | null; onClose: () => void }) {
  const phone = useIsPhone()
  const { can } = usePermissions()
  // The request whose expense form is open: keyed on the id, and cleared on close, so the form
  // never reopens on another request.
  const [addingCostFor, setAddingCostFor] = useState<number | null>(null)
  const close = () => {
    setAddingCostFor(null)
    onClose()
  }
  const refresh = useRefreshMaintenance()
  const form = useForm({
    initialValues: { status: 'open' as MaintenanceStatus, priority: 'normal' as MaintenancePriority, assigned_to: '', assigned_email: '', resolution_note: '', notify: false },
    validate: {
      assigned_email: (v, all) => {
        const email = v.trim()
        if (email && !/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email)) return 'Enter a valid email address'
        return all.notify && !email ? 'Add an email address to send the request to' : null
      },
    },
  })
  const { setValues } = form
  useEffect(() => {
    if (request)
      setValues({ status: request.status, priority: request.priority, assigned_to: request.assigned_to ?? '', assigned_email: request.assigned_email ?? '', resolution_note: request.resolution_note ?? '', notify: false })
  }, [request, setValues])

  const update = useMutation({
    mutationFn: (v: typeof form.values) => {
      const json: MaintenancePatch = {
        status: v.status,
        priority: v.priority,
        assigned_to: v.assigned_to.trim() || null,
        assigned_email: v.assigned_email.trim() || null,
        resolution_note: v.resolution_note.trim() || null,
        ...(v.notify ? { notify_assignee: true } : {}),
      }
      return api<MaintenanceRequest>(`/maintenance/${request!.id}`, { method: 'PATCH', json })
    },
    onSuccess: (r, v) => {
      refresh()
      notifyOk(v.notify ? `Request updated and emailed to ${r.assigned_email}` : 'Request updated')
      close()
    },
    onError: notifyError,
  })

  return (
    <Modal opened={request !== null} onClose={close} title={request ? request.title : 'Request'} size="lg" fullScreen={phone}>
      {request && (
        <form
          noValidate
          onSubmit={form.onSubmit((v) =>
            confirmAction({
              title: v.notify ? 'Save and email the responsible person?' : 'Save changes to this request?',
              message: v.notify ? `The request is emailed to ${v.assigned_email.trim()}.` : undefined,
              confirm: v.notify ? 'Save and send' : 'Save changes',
              onConfirm: () => update.mutate(v),
            }),
          )}
        >
          <Stack gap="sm">
            <Text size="sm" c="dimmed">
              {kindLabel(request.kind)} · {categoryLabel(request.category)} · {where(request)}
              {request.tenant_name ? ` · ${request.tenant_name}` : ''}. Reported {formatDateTime(request.created_at)}
              {request.reported_via === 'portal' ? ' through the tenant portal' : ''}.
            </Text>
            <Text size="sm" style={{ whiteSpace: 'pre-wrap' }}>
              {request.description}
            </Text>
            <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm" verticalSpacing="sm">
              <Select label="Status" allowDeselect={false} data={STATUS_OPTIONS} {...form.getInputProps('status')} />
              <Select label="Priority" allowDeselect={false} data={PRIORITY_OPTIONS} {...form.getInputProps('priority')} />
            </SimpleGrid>
            <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="sm" verticalSpacing="sm">
              <TextInput label="Assigned to" placeholder="A person or contractor" {...form.getInputProps('assigned_to')} />
              <TextInput label="Their email" type="email" placeholder="name@example.com" {...form.getInputProps('assigned_email')} />
            </SimpleGrid>
            <Checkbox
              label="Email this request to the responsible person"
              description={request.assignee_notified_at ? `Last emailed ${formatDateTime(request.assignee_notified_at)}` : 'Sends the request details when you save'}
              {...form.getInputProps('notify', { type: 'checkbox' })}
            />
            <Textarea label="Resolution note" rows={3} placeholder="What was done" {...form.getInputProps('resolution_note')} />
            {can('expenses.view') && <RequestCosts request={request} onAdd={() => setAddingCostFor(request.id)} />}
            <Group justify="flex-end" gap="sm">
              <Button variant="default" onClick={close}>
                Cancel
              </Button>
              <Button type="submit" loading={update.isPending}>
                Save
              </Button>
            </Group>
          </Stack>
        </form>
      )}
      {request && addingCostFor === request.id && (
        <ExpenseFormModal defaults={{ property_id: request.property_id, unit_id: request.unit_id, maintenance_request_id: request.id }} onClose={() => setAddingCostFor(null)} />
      )}
    </Modal>
  )
}

/** Maintenance: the Requests tab, and the Expenses tab for those who may see expenses. */
export function MaintenancePage() {
  const { can, ready } = usePermissions()
  const [params, setParams] = useSearchParams()
  const [creating, setCreating] = useState(false)
  if (!ready) return null
  const showRequests = can('maintenance.view')
  const showExpenses = can('expenses.view')
  const tab = showExpenses && (params.get('tab') === 'expenses' || !showRequests) ? 'expenses' : 'requests'
  return (
    <>
      <PageHeader
        title="Maintenance"
        actions={
          tab === 'requests' &&
          can('maintenance.manage') && (
            <Button leftSection={<IconPlus size={16} stroke={2} aria-hidden />} onClick={() => setCreating(true)}>
              New request
            </Button>
          )
        }
      />
      {showRequests && showExpenses && (
        <Tabs value={tab} onChange={(v) => setParams(v === 'expenses' ? { tab: 'expenses' } : {}, { replace: true })}>
          <Tabs.List mb="md">
            <Tabs.Tab value="requests">Requests</Tabs.Tab>
            <Tabs.Tab value="expenses">Expenses</Tabs.Tab>
          </Tabs.List>
        </Tabs>
      )}
      {tab === 'expenses' ? <ExpensesTab /> : <RequestsTab creating={creating} setCreating={setCreating} />}
    </>
  )
}

function RequestsTab({ creating, setCreating }: { creating: boolean; setCreating: (v: boolean) => void }) {
  const { can } = usePermissions()
  const [status, setStatus] = useState<string | null>(null)
  const [propertyId, setPropertyId] = useState<string | null>(null)
  const [kind, setKind] = useState<string | null>(null)
  const [editing, setEditing] = useState<MaintenanceRequest | null>(null)
  const properties = useQuery({ queryKey: ['properties', { archived: false }], queryFn: () => api<Property[]>('/properties') })
  const q = new URLSearchParams()
  if (status) q.set('status', status)
  if (propertyId) q.set('property_id', propertyId)
  if (kind) q.set('kind', kind)
  const path = `/maintenance${q.toString() ? `?${q}` : ''}`
  const query = useQuery({ queryKey: maintenanceKeys.list({ status, propertyId, kind }), queryFn: () => api<MaintenanceRequest[]>(path), placeholderData: keepPreviousData })
  const rows = query.data ?? []
  const filtered = Boolean(status || propertyId || kind)

  const columns: DataColumn<MaintenanceRequest>[] = [
    {
      key: 'title',
      label: 'Request',
      render: (r) => (
        <UnstyledButton className="tenms-rowkey" onClick={() => setEditing(r)} style={{ textAlign: 'left', textDecoration: 'underline', textUnderlineOffset: 2 }}>
          {r.title}
        </UnstyledButton>
      ),
    },
    { key: 'where', label: 'Location', render: (r) => where(r) },
    { key: 'tenant', label: 'Tenant', render: (r) => r.tenant_name ?? <Dash /> },
    { key: 'kind', label: 'Kind', render: (r) => `${kindLabel(r.kind)} · ${categoryLabel(r.category)}` },
    { key: 'priority', label: 'Priority', render: (r) => <StatusBadge status={r.priority} /> },
    { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
    { key: 'assigned', label: 'Assigned to', hideOnMobile: true, render: (r) => r.assigned_to ?? <Text span c="dimmed" inherit>Unassigned</Text> },
    { key: 'reported', label: 'Reported', hideOnMobile: true, render: (r) => formatDate(r.created_at) },
    { key: 'age', label: 'Age', numeric: true, render: (r) => daysLabel(r.age_days) },
    {
      key: 'action',
      label: 'Actions',
      hideLabel: true,
      width: 90,
      render: (r) =>
        can('maintenance.manage') && (
        <Button size="xs" variant="default" onClick={() => setEditing(r)} aria-label={`Update ${r.title}`}>
          Update
        </Button>
      ),
    },
  ]

  return (
    <>
      <SectionCard flush title="Requests" description={rows.length ? `${plural(rows.length, 'request')}, newest first.` : undefined}>
        <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="xs">
          <Select size="xs" aria-label="Status" placeholder="Any status" clearable value={status} onChange={setStatus} data={STATUS_OPTIONS} w={150} />
          <Select
            size="xs"
            aria-label="Property"
            placeholder="All properties"
            clearable
            value={propertyId}
            onChange={setPropertyId}
            data={(properties.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
            w={200}
          />
          <Select size="xs" aria-label="Kind" placeholder="Any kind" clearable value={kind} onChange={setKind} data={KIND_OPTIONS} w={150} />
        </Group>
        {query.isLoading ? (
          <TableSkeleton cols={7} />
        ) : query.isError ? (
          <Alert color="red" variant="light" m="md">
            Could not load maintenance requests.
          </Alert>
        ) : rows.length === 0 ? (
          <EmptyState
            icon={<IconTool size={20} stroke={1.75} />}
            title={filtered ? 'No requests match' : 'No requests yet'}
            description={filtered ? 'Clear a filter to see more.' : 'Log a repair or complaint, or wait for tenants to report one from their portal.'}
          />
        ) : (
          <DataTable caption="Maintenance requests" minWidth={960} rows={rows} rowKey={(r) => r.id} columns={columns} />
        )}
      </SectionCard>
      <NewRequestModal opened={creating} onClose={() => setCreating(false)} />
      <UpdateRequestModal request={editing} onClose={() => setEditing(null)} />
    </>
  )
}
