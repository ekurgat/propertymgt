import { confirmAction } from '../../ui/confirm'
import { Alert, Button, Group, Modal, SegmentedControl, Select, Stack, Text, Textarea, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { IconPlus, IconTool } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { MaintenanceCategory, MaintenanceKind, PortalMaintenanceIn, PortalMaintenanceRequest } from '../../api/types'
import { formatDate } from '../../dates'
import { notifyError, notifyOk } from '../../lib'
import { DataTable, EmptyState, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, useIsPhone, type DataColumn } from '../../ui'
import { CATEGORY_OPTIONS, categoryLabel, KIND_OPTIONS, kindLabel, maintenanceKeys } from '../maintenance/maintenance'

const columns: DataColumn<PortalMaintenanceRequest>[] = [
  {
    key: 'title',
    label: 'Issue',
    render: (r) => <RowKey>{r.title}</RowKey>,
  },
  {
    key: 'description',
    label: 'Details',
    render: (r) => (
      <Text inherit lineClamp={2}>
        {r.description}
      </Text>
    ),
  },
  { key: 'kind', label: 'Kind', render: (r) => `${kindLabel(r.kind)} · ${categoryLabel(r.category)}` },
  { key: 'reported', label: 'Reported', render: (r) => formatDate(r.created_at) },
  { key: 'status', label: 'Status', render: (r) => <StatusBadge status={r.status} /> },
  { key: 'note', label: 'Update', hideOnMobile: true, render: (r) => r.resolution_note ?? <Text span c="dimmed" inherit>No update yet</Text> },
]

function ReportIssueModal({ opened, onClose }: { opened: boolean; onClose: () => void }) {
  const phone = useIsPhone()
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { kind: 'maintenance' as MaintenanceKind, category: 'plumbing' as MaintenanceCategory, title: '', description: '' },
    validate: {
      title: (v) => (!v.trim() ? 'Give the issue a short title' : v.trim().length > 120 ? 'Keep the title to 120 characters' : null),
      description: (v) => (!v.trim() ? 'Describe the issue' : v.length > 4000 ? 'Keep the description to 4000 characters' : null),
    },
  })
  const { reset } = form
  useEffect(() => {
    if (opened) reset()
  }, [opened, reset])
  const submit = useMutation({
    mutationFn: (v: typeof form.values) => {
      const json: PortalMaintenanceIn = { kind: v.kind, category: v.category, title: v.title.trim(), description: v.description.trim() }
      return api<PortalMaintenanceRequest>('/portal/maintenance', { method: 'POST', json })
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: maintenanceKeys.portal })
      notifyOk('Issue reported. Your property manager has been told.')
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened={opened} onClose={onClose} title="Report an issue" fullScreen={phone} closeButtonProps={{ className: 'tenms-tap', 'aria-label': 'Close' }}>
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Send this report to your property manager?', confirm: 'Send report', onConfirm: () => submit.mutate(v) }))}>
        <Stack gap="sm">
          <SegmentedControl aria-label="Kind" data={KIND_OPTIONS} {...form.getInputProps('kind')} />
          <Select label="Category" required allowDeselect={false} data={CATEGORY_OPTIONS} {...form.getInputProps('category')} />
          <TextInput label="Title" required maxLength={120} placeholder="Bathroom tap leaking" {...form.getInputProps('title')} />
          <Textarea label="What is wrong?" required rows={4} maxLength={4000} placeholder="Where it is, since when, anything that helps" {...form.getInputProps('description')} />
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={submit.isPending}>
              Send
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function PortalRequestsPage() {
  const [reporting, setReporting] = useState(false)
  const { data, isLoading, isError } = useQuery({ queryKey: maintenanceKeys.portal, queryFn: () => api<PortalMaintenanceRequest[]>('/portal/maintenance') })
  return (
    <>
      <PageHeader
        title="Requests"
        actions={
          <Button leftSection={<IconPlus size={16} stroke={2} aria-hidden />} onClick={() => setReporting(true)}>
            Report an issue
          </Button>
        }
      />
      <SectionCard flush title="Your requests">
        {isError ? (
          <Alert color="red" variant="light" m="md">
            Could not load your requests.
          </Alert>
        ) : isLoading ? (
          <TableSkeleton cols={4} />
        ) : !data?.length ? (
          <EmptyState icon={<IconTool size={20} stroke={1.75} />} title="No requests yet" description="Something broken or a complaint? Report an issue and your property manager will follow it up." />
        ) : (
          <DataTable nowrap={false} caption="Your requests" minWidth={720} rows={data} rowKey={(r) => r.id} columns={columns} />
        )}
      </SectionCard>
      <ReportIssueModal opened={reporting} onClose={() => setReporting(false)} />
    </>
  )
}
