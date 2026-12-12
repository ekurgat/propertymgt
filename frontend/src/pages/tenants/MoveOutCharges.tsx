import { confirmAction } from '../../ui/confirm'
import { ActionIcon, Box, Button, Group, Modal, Select, Stack, Text, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { MoveOutCategory, MoveOutCharge, MoveOutChargeIn, TenancyOut } from '../../api/types'
import { toCents, toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { DataTable, Money, SectionCard, type DataColumn } from '../../ui'
import { moveOutChargesKey, pendingCharges, useMoveOutCharges } from './moveOutQueries'
import { usePermissions } from '../../auth/permissions'

const KSH = (
  <Text size="xs" c="dimmed">
    KSh
  </Text>
)

const CATEGORIES: { value: MoveOutCategory; label: string }[] = [
  { value: 'damages', label: 'Damages' },
  { value: 'other', label: 'Other' },
]
const categoryLabel = (c: string) => CATEGORIES.find((x) => x.value === c)?.label ?? c
const MAX_CENTS = 10_000_000 * 100

type Editing = { mode: 'add' } | { mode: 'edit'; charge: MoveOutCharge } | null
type Draft = { category: MoveOutCategory; description: string; amount: string }

function ChargeModal({ tenancyId, editing, onClose }: { tenancyId: number; editing: Exclude<Editing, null>; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm<Draft>({
    initialValues:
      editing.mode === 'edit'
        ? { category: editing.charge.category, description: editing.charge.description, amount: editing.charge.amount }
        : { category: 'damages', description: '', amount: '' },
    validate: {
      description: (v) => (!v.trim() ? 'Describe the charge' : v.trim().length > 200 ? 'Keep it under 200 characters' : null),
      amount: (v) => {
        const m = toMoneyString(v)
        if (!m || toCents(m) <= 0) return 'Enter an amount greater than zero'
        return toCents(m) > MAX_CENTS ? 'At most KSh 10,000,000.00' : null
      },
    },
  })
  const save = useMutation({
    mutationFn: (v: Draft) => {
      const json: MoveOutChargeIn = { category: v.category, description: v.description.trim(), amount: toMoneyString(v.amount) ?? v.amount }
      return editing.mode === 'edit'
        ? api<MoveOutCharge>(`/move-out-charges/${editing.charge.id}`, { method: 'PATCH', json })
        : api<MoveOutCharge>(`/tenancies/${tenancyId}/move-out-charges`, { method: 'POST', json })
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: moveOutChargesKey(tenancyId) })
      notifyOk(editing.mode === 'edit' ? 'Charge updated' : 'Charge added')
      onClose()
    },
    onError: notifyError,
  })
  const label = editing.mode === 'edit' ? 'Save charge' : 'Add charge'
  return (
    <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Save this move-out charge?', confirm: 'Save charge', onConfirm: () => save.mutate(v) }))} noValidate>
      <Stack gap="md">
        <Select label="Category" data={CATEGORIES} allowDeselect={false} {...form.getInputProps('category')} onChange={(v) => v && form.setFieldValue('category', v as MoveOutCategory)} />
        <TextInput label="Description" required placeholder="Broken window pane" data-autofocus maxLength={200} {...form.getInputProps('description')} />
        <TextInput label="Amount" required inputMode="decimal" leftSection={KSH} leftSectionWidth={44} {...form.getInputProps('amount')} />
        <Group justify="flex-end" gap="sm" mt="xs">
          <Button variant="default" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={save.isPending}>
            {label}
          </Button>
        </Group>
      </Stack>
    </form>
  )
}

/** Charges recorded before move-out; End tenancy bills them on the final invoice. */
export function MoveOutChargesSection({ tenancy }: { tenancy: TenancyOut }) {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const [editing, setEditing] = useState<Editing>(null)
  const { data, isLoading, isError } = useMoveOutCharges(tenancy.id)
  const { pending, total } = pendingCharges(data)
  const remove = useMutation({
    mutationFn: (c: MoveOutCharge) => api(`/move-out-charges/${c.id}`, { method: 'DELETE' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: moveOutChargesKey(tenancy.id) })
      notifyOk('Charge removed')
    },
    onError: notifyError,
  })
  const confirmRemove = (c: MoveOutCharge) =>
    modals.openConfirmModal({
      title: 'Remove this charge?',
      children: (
        <Text size="sm">
          {c.description} (<Money value={c.amount} />) will not be billed at move-out.
        </Text>
      ),
      labels: { confirm: 'Remove charge', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => remove.mutate(c),
    })

  const columns: DataColumn<MoveOutCharge>[] = [
    {
      key: 'description',
      label: 'Charge',
      render: (c) => c.description,
    },
    { key: 'category', label: 'Category', render: (c) => categoryLabel(c.category) },
    { key: 'amount', label: 'Amount', numeric: true, render: (c) => <Money value={c.amount} /> },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      width: 88,
      render: (c) =>
        can('tenancies.end') && (
        <Group gap={4} justify="flex-end" wrap="nowrap">
          <ActionIcon aria-label={`Edit ${c.description}`} onClick={() => setEditing({ mode: 'edit', charge: c })}>
            <IconPencil size={16} stroke={1.75} />
          </ActionIcon>
          <ActionIcon aria-label={`Remove ${c.description}`} onClick={() => confirmRemove(c)}>
            <IconTrash size={16} stroke={1.75} />
          </ActionIcon>
        </Group>
      ),
    },
  ]

  return (
    <SectionCard
      title="Move-out charges"
      description="Damages and other charges to bill when the tenant moves out. Nothing is billed until you end the tenancy; they then go on the final invoice."
      flush
    >
      {isLoading ? (
        <Text size="sm" c="dimmed" px="md" py="sm">
          Loading charges…
        </Text>
      ) : isError ? (
        <Text size="sm" c="red" px="md" py="sm">
          Could not load the move-out charges.
        </Text>
      ) : pending.length > 0 ? (
        <DataTable pageSize={0} caption="Move-out charges" minWidth={420} rows={pending} rowKey={(c) => c.id} columns={columns} />
      ) : (
        <Text size="sm" c="dimmed" px="md" py="sm">
          No move-out charges.
        </Text>
      )}
      <Group justify="space-between" px="md" py="sm">
        {can('tenancies.end') ? (
          <Button variant="default" size="xs" leftSection={<IconPlus size={14} stroke={2} />} onClick={() => setEditing({ mode: 'add' })}>
            Add move-out charge
          </Button>
        ) : (
          <span />
        )}
        {pending.length > 0 && (
          <Box>
            <Text size="sm" span c="dimmed">
              Total{' '}
            </Text>
            <Money value={total} fw={600} />
          </Box>
        )}
      </Group>
      <Modal opened={editing !== null} onClose={() => setEditing(null)} title={editing?.mode === 'edit' ? 'Edit move-out charge' : 'Add move-out charge'}>
        {editing && <ChargeModal tenancyId={tenancy.id} editing={editing} onClose={() => setEditing(null)} />}
      </Modal>
    </SectionCard>
  )
}
