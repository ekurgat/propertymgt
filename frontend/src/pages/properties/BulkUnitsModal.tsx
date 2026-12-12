import { confirmAction } from '../../ui/confirm'
import { Button, Group, Modal, NumberInput, SegmentedControl, Select, SimpleGrid, Stack, Text, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { api, ApiError } from '../../api/client'
import type { Unit } from '../../api/types'
import { toMoneyString } from '../../format'
import { notifyError, notifyOk, UNIT_TYPES } from '../../lib'

interface Props {
  propertyId: number
  opened: boolean
  onClose: () => void
}

const MAX = 200

export type LabelPosition = 'before' | 'after'

/** Labels the form will create: text as a prefix (A1) or a suffix (1A) on n, from start, count of them. */
export function bulkLabels(text: string, start: number, count: number, position: LabelPosition = 'before'): string[] {
  const t = text.trim()
  return Array.from({ length: count }, (_, i) => (position === 'after' ? `${start + i}${t}` : `${t}${start + i}`))
}

/** Several numbered units of one type and rent in one step (A1–A10 at KSh 19,000). */
export function BulkUnitsModal({ propertyId, opened, onClose }: Props) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { prefix: '', position: 'before' as LabelPosition, start: 1 as number | string, count: 10 as number | string, unit_type: 'bedsitter', default_rent: '' },
    validate: {
      start: (v) => (typeof v === 'number' && Number.isInteger(v) && v >= 0 ? null : 'Enter a whole number, 0 or more'),
      count: (v) => (typeof v === 'number' && Number.isInteger(v) && v >= 1 && v <= MAX ? null : `Enter 1 to ${MAX}`),
      unit_type: (v) => (v ? null : 'Type is required'),
      default_rent: (v) => (toMoneyString(v) ? null : 'Enter an amount like 19000 or 19000.50'),
    },
  })
  const { reset } = form

  const { prefix, position, start, count } = form.values
  const ok = typeof start === 'number' && typeof count === 'number' && count >= 1 && count <= MAX && start >= 0
  const labels = ok ? bulkLabels(prefix, start, count, position) : []
  const preview = labels.length === 0 ? null : labels.length === 1 ? labels[0] : `${labels[0]}, ${labels[1]}${labels.length > 2 ? ` … ${labels[labels.length - 1]}` : ''}`

  const save = useMutation({
    mutationFn: (v: typeof form.values) =>
      api<Unit[]>(`/properties/${propertyId}/units/bulk`, {
        method: 'POST',
        json: { prefix: v.prefix.trim(), position: v.position, start: v.start, count: v.count, unit_type: v.unit_type, default_rent: toMoneyString(v.default_rent) },
      }),
    onSuccess: (created) => {
      void qc.invalidateQueries({ queryKey: ['units', propertyId] })
      void qc.invalidateQueries({ queryKey: ['properties'] })
      void qc.invalidateQueries({ queryKey: ['property', propertyId] })
      notifyOk(`${created.length} units added`)
      onClose()
    },
    onError: (e) => {
      if (!(e instanceof ApiError && e.code === 'duplicate_label')) notifyError(e)
    },
  })

  const { reset: resetSave } = save
  useEffect(() => {
    if (opened) {
      reset()
      resetSave()
    }
  }, [opened, reset, resetSave])
  const dupe = save.error instanceof ApiError && save.error.code === 'duplicate_label' ? save.error : null
  const taken = dupe && Array.isArray(dupe.extra.labels) ? (dupe.extra.labels as string[]).join(', ') : ''
  const prefixError = dupe ? `Already in this property: ${taken || 'some of these labels'}. Change the label text, prefix/suffix or the starting number.` : undefined

  return (
    <Modal opened={opened} onClose={onClose} title="Add several units">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Add these units?', confirm: 'Add units', onConfirm: () => void save.mutateAsync(v).catch(() => undefined) }))}>
        <Stack gap="md">
          <SimpleGrid cols={3} spacing="sm">
            <TextInput label="Label text" placeholder="e.g. A" data-autofocus {...form.getInputProps('prefix')} error={form.errors.prefix ?? Boolean(prefixError)} aria-describedby={prefixError ? 'bulk-dupe' : undefined} />
            <NumberInput label="Start at" min={0} allowDecimal={false} allowNegative={false} {...form.getInputProps('start')} />
            <NumberInput label="How many" required min={1} max={MAX} allowDecimal={false} allowNegative={false} {...form.getInputProps('count')} />
          </SimpleGrid>
          <div>
            <Text size="sm" fw={500} mb={4} id="bulk-position-label">
              Use the text as
            </Text>
            <SegmentedControl
              aria-labelledby="bulk-position-label"
              data={[
                { value: 'before', label: `As a prefix (${prefix.trim() || 'A'}1)` },
                { value: 'after', label: `As a suffix (1${prefix.trim() || 'A'})` },
              ]}
              {...form.getInputProps('position')}
            />
          </div>
          {prefixError && (
            <Text id="bulk-dupe" size="sm" c="red" role="alert" mt={-8}>
              {prefixError}
            </Text>
          )}
          <Group grow align="flex-start">
            <Select label="Type" required allowDeselect={false} data={UNIT_TYPES} {...form.getInputProps('unit_type')} />
            <TextInput
              label="Default rent (KSh)"
              required
              inputMode="decimal"
              styles={{ input: { fontVariantNumeric: 'tabular-nums' } }}
              {...form.getInputProps('default_rent')}
            />
          </Group>
          <Text size="sm" c="dimmed" aria-live="polite">
            {preview ? `Creates ${labels.length} ${labels.length === 1 ? 'unit' : 'units'}: ${preview}. Add water meter numbers later by editing each unit.` : 'Enter how many units to create.'}
          </Text>
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              {labels.length > 0 ? `Add ${labels.length} units` : 'Add units'}
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
