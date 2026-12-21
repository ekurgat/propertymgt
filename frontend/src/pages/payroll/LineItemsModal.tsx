import { ActionIcon, Alert, Button, Group, Modal, Select, Stack, Switch, Text, TextInput, Tooltip } from '@mantine/core'
import { IconDeviceFloppy, IconPlus, IconTrash } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { PayItemKind, PayrollLine, PayrollLineItem, PayrollManualItemIn } from '../../api/types'
import { toMoneyString } from '../../format'
import { notifyOk } from '../../lib'
import { Money, StatusBadge } from '../../ui'
import { confirmAction } from '../../ui/confirm'
import { invalidateRuns, lineName, payrollError, runQuery } from './payrollQueries'

const KIND_LABEL: Record<string, string> = { earning: 'Earning', deduction: 'Deduction', relief: 'Relief', statutory: 'Statutory' }
const SOURCE_LABEL: Record<string, string> = { basic: 'Basic pay', recurring: 'Recurring', manual: 'This run', loan: 'Loan', advance: 'Advance', statutory: 'Calculated', rounding: 'Net pay to whole shillings' }

function ItemRow({ item, onWrite }: { item: PayrollLineItem; onWrite: (fn: () => Promise<unknown>, done: string, onOk?: () => void) => void }) {
  const editable = ['manual', 'loan', 'advance'].includes(item.source)
  const [amount, setAmount] = useState(item.amount)
  const parsed = toMoneyString(amount)
  const changed = parsed !== null && parsed !== item.amount
  return (
    <Group gap="xs" wrap="nowrap" align="center" justify="space-between" py={4} style={{ borderBottom: '1px solid var(--mantine-color-default-border)' }}>
      <div style={{ minWidth: 0, flex: 1 }}>
        <Text size="sm" truncate>
          {item.name}
        </Text>
        <Text size="xs" c="dimmed">
          {KIND_LABEL[item.kind] ?? item.kind} · {SOURCE_LABEL[item.source] ?? item.source}
        </Text>
      </div>
      {editable ? (
        <Group gap={4} wrap="nowrap">
          <TextInput aria-label={`Amount of ${item.name}`} size="xs" w={110} inputMode="decimal" ta="right" value={amount} onChange={(e) => setAmount(e.currentTarget.value)} />
          <Tooltip label="Save amount">
            <ActionIcon
              aria-label={`Save ${item.name}`}
              variant="light"
              disabled={!changed}
              onClick={() =>
                confirmAction({
                  title: 'Save this amount?',
                  message: `${item.name} becomes ${parsed} for this run. The payslip figures are recalculated.`,
                  confirm: 'Save amount',
                  onConfirm: () => onWrite(() => api(`/payroll/line-items/${item.id}`, { method: 'PATCH', json: { amount: parsed } }), 'Amount saved'),
                })
              }
            >
              <IconDeviceFloppy size={16} stroke={1.75} />
            </ActionIcon>
          </Tooltip>
          {item.source === 'manual' && (
            <Tooltip label="Remove item">
              <ActionIcon
                aria-label={`Remove ${item.name}`}
                variant="light"
                color="red"
                onClick={() =>
                  confirmAction({
                    title: 'Remove this item?',
                    message: `${item.name} is taken off this run.`,
                    confirm: 'Remove item',
                    danger: true,
                    onConfirm: () => onWrite(() => api(`/payroll/line-items/${item.id}`, { method: 'DELETE' }), 'Item removed'),
                  })
                }
              >
                <IconTrash size={16} stroke={1.75} />
              </ActionIcon>
            </Tooltip>
          )}
        </Group>
      ) : (
        <Text size="sm" className="tenms-num">
          <Money value={item.amount} />
        </Text>
      )}
    </Group>
  )
}

function AddItem({ onWrite, lineId }: { onWrite: (fn: () => Promise<unknown>, done: string, onOk?: () => void) => void; lineId: number }) {
  const [kind, setKind] = useState<string | null>('earning')
  const [name, setName] = useState('')
  const [amount, setAmount] = useState('')
  const [taxable, setTaxable] = useState(true)
  const parsed = toMoneyString(amount)
  const valid = name.trim() !== '' && parsed !== null && Number(parsed) > 0
  const add = () => {
    const body: PayrollManualItemIn = {
      kind: kind as PayItemKind,
      name: name.trim(),
      amount: parsed!,
      taxable: kind === 'earning' ? taxable : false,
      relief_type: kind === 'relief' ? 'insurance' : null,
    }
    confirmAction({
      title: 'Add this item?',
      message: `${body.name} is added to this employee for this run only.`,
      confirm: 'Add item',
      onConfirm: () => {
        onWrite(() => api(`/payroll/lines/${lineId}/items`, { method: 'POST', json: body }), 'Item added', () => {
          setName('')
          setAmount('')
        })
      },
    })
  }
  return (
    <Stack gap="xs" mt="sm">
      <Text size="xs" c="dimmed" fw={600}>
        Add an item for this run only
      </Text>
      <Group gap="xs" align="flex-end" wrap="wrap">
        <Select
          label="Kind"
          size="xs"
          w={130}
          allowDeselect={false}
          data={[
            { value: 'earning', label: 'Earning' },
            { value: 'deduction', label: 'Deduction' },
            { value: 'relief', label: 'Insurance relief' },
          ]}
          value={kind}
          onChange={setKind}
        />
        <TextInput label="Name" size="xs" style={{ flex: 1, minWidth: 120 }} value={name} onChange={(e) => setName(e.currentTarget.value)} />
        <TextInput label="Amount" size="xs" w={100} inputMode="decimal" value={amount} onChange={(e) => setAmount(e.currentTarget.value)} />
        <Button size="xs" variant="default" leftSection={<IconPlus size={14} stroke={2} />} disabled={!valid} onClick={add}>
          Add item
        </Button>
      </Group>
      {kind === 'earning' && <Switch size="xs" label="Taxable" checked={taxable} onChange={(e) => setTaxable(e.currentTarget.checked)} />}
    </Stack>
  )
}

/** One employee's earnings and deductions for a draft run: change loan, advance and one-off amounts, add or remove one-off items. */
export function LineItemsModal({ runId, line, onClose }: { runId: number; line: PayrollLine; onClose: () => void }) {
  const qc = useQueryClient()
  // read the line from the cache so the figures follow each refetch
  const { data: run } = useQuery(runQuery(runId))
  const current = run?.lines.find((l) => l.id === line.id) ?? line
  const [error, setError] = useState<string | null>(null)
  const write = useMutation({
    mutationFn: ({ fn }: { fn: () => Promise<unknown>; done: string; onOk?: () => void }) => fn(),
    onSuccess: (_, v) => {
      setError(null)
      invalidateRuns(qc, runId)
      notifyOk(v.done)
      v.onOk?.()
    },
    onError: (e) => setError(payrollError(e, run?.lines)),
  })
  const onWrite = (fn: () => Promise<unknown>, done: string, onOk?: () => void) => write.mutate({ fn, done, onOk })
  return (
    <Modal opened onClose={onClose} title={`Items: ${lineName(current)}`} size="lg">
      <Group gap="md" mb="xs">
        <Text size="sm">
          Gross <Money value={current.gross} />
        </Text>
        <Text size="sm">
          Deductions <Money value={current.total_deductions} />
        </Text>
        <Text size="sm" fw={600}>
          Net <Money value={current.net} />
        </Text>
        {current.low_net_warning && <StatusBadge status="no_reading" label="Low net pay" />}
      </Group>
      {error && (
        <Alert color="red" variant="light" mb="xs">
          {error}
        </Alert>
      )}
      <div>
        {current.items.map((i) => (
          <ItemRow key={`${i.id}-${i.amount}`} item={i} onWrite={onWrite} />
        ))}
      </div>
      <AddItem lineId={current.id} onWrite={onWrite} />
      <Group justify="flex-end" mt="md">
        <Button variant="default" onClick={onClose}>
          Done
        </Button>
      </Group>
    </Modal>
  )
}
