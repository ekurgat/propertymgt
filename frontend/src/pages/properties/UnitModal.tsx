import { confirmAction } from '../../ui/confirm'
import { Button, Group, Modal, NumberInput, SegmentedControl, Select, SimpleGrid, Stack, Text, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { api } from '../../api/client'
import type { Unit } from '../../api/types'
import { toMoneyString } from '../../format'
import { notifyError, notifyOk, UNIT_TYPES } from '../../lib'
import type { LabelPosition } from './BulkUnitsModal'

/** A new unit's label from its parts: text as a prefix (A1) or suffix (1A) on an optional number. */
export function composeLabel(text: string, num: number | string, position: LabelPosition): string {
  const t = text.trim()
  const n = typeof num === 'number' ? String(num) : ''
  return position === 'after' ? `${n}${t}` : `${t}${n}`
}

interface Props {
  propertyId: number
  unit: Unit | null // null = create
  opened: boolean
  onClose: () => void
}

export function UnitModal({ propertyId, unit, opened, onClose }: Props) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: {
      label: '',
      text: '',
      num: '' as number | string,
      position: 'before' as LabelPosition,
      unit_type: 'one_bedroom',
      default_rent: '',
      water_meter_number: '',
    },
    validate: {
      // Editing keeps one label field; adding builds the label from text, number and position.
      label: (v) => (!unit || v.trim() ? null : 'Label is required'),
      text: (v, all) => (unit || composeLabel(v, all.num, all.position) ? null : 'Enter label text, a number, or both'),
      unit_type: (v) => (v ? null : 'Type is required'),
      default_rent: (v) => (toMoneyString(v) ? null : 'Enter an amount like 19000 or 19000.50'),
    },
  })
  const { setValues, reset } = form
  useEffect(() => {
    if (!opened) return
    if (unit) {
      setValues({
        label: unit.label,
        text: '',
        num: '',
        position: 'before',
        unit_type: unit.unit_type,
        default_rent: unit.default_rent,
        water_meter_number: unit.water_meter_number ?? '',
      })
    } else reset()
  }, [opened, unit, setValues, reset])

  const save = useMutation({
    mutationFn: (v: typeof form.values) => {
      const json = {
        label: unit ? v.label.trim() : composeLabel(v.text, v.num, v.position),
        unit_type: v.unit_type,
        default_rent: toMoneyString(v.default_rent),
        water_meter_number: v.water_meter_number.trim() || null,
      }
      return unit
        ? api(`/units/${unit.id}`, { method: 'PATCH', json })
        : api(`/properties/${propertyId}/units`, { method: 'POST', json })
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['units', propertyId] })
      void qc.invalidateQueries({ queryKey: ['properties'] })
      void qc.invalidateQueries({ queryKey: ['property', propertyId] })
      notifyOk(unit ? 'Unit updated' : 'Unit added')
      onClose()
    },
    onError: notifyError,
  })

  return (
    <Modal opened={opened} onClose={onClose} title={unit ? 'Edit unit' : 'Add unit'}>
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: unit ? 'Save changes to this unit?' : 'Add this unit?', confirm: unit ? 'Save changes' : 'Add unit', onConfirm: () => save.mutate(v) }))}>
        <Stack gap="md">
          {unit ? (
            <Group grow align="flex-start">
              <TextInput label="Label" required data-autofocus {...form.getInputProps('label')} />
              <Select label="Type" required allowDeselect={false} data={UNIT_TYPES} {...form.getInputProps('unit_type')} />
            </Group>
          ) : (
            <>
              <SimpleGrid cols={2} spacing="sm">
                <TextInput label="Label text" placeholder="e.g. A" data-autofocus {...form.getInputProps('text')} />
                <NumberInput label="Number" placeholder="e.g. 1" min={0} allowDecimal={false} allowNegative={false} {...form.getInputProps('num')} />
              </SimpleGrid>
              <div>
                <Text size="sm" fw={500} mb={4} id="unit-position-label">
                  Use the text as
                </Text>
                <SegmentedControl
                  aria-labelledby="unit-position-label"
                  data={[
                    { value: 'before', label: `As a prefix (${form.values.text.trim() || 'A'}1)` },
                    { value: 'after', label: `As a suffix (1${form.values.text.trim() || 'A'})` },
                  ]}
                  {...form.getInputProps('position')}
                />
              </div>
              <Text size="sm" c="dimmed" aria-live="polite">
                {composeLabel(form.values.text, form.values.num, form.values.position)
                  ? `Label: ${composeLabel(form.values.text, form.values.num, form.values.position)}`
                  : 'Enter label text, a number, or both.'}
              </Text>
              <Select label="Type" required allowDeselect={false} data={UNIT_TYPES} {...form.getInputProps('unit_type')} />
            </>
          )}
          <TextInput
            label="Default rent (KSh)"
            required
            inputMode="decimal"
            styles={{ input: { fontVariantNumeric: 'tabular-nums' } }}
            {...form.getInputProps('default_rent')}
          />
          <TextInput label="Water meter number" {...form.getInputProps('water_meter_number')} />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Save
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
