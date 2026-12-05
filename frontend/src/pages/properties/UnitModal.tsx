import { Button, Group, Modal, Select, Stack, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { api } from '../../api/client'
import type { Unit } from '../../api/types'
import { toMoneyString } from '../../format'
import { notifyError, notifyOk, UNIT_TYPES } from '../../lib'

interface Props {
  propertyId: number
  unit: Unit | null // null = create
  opened: boolean
  onClose: () => void
}

export function UnitModal({ propertyId, unit, opened, onClose }: Props) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { label: '', unit_type: 'one_bedroom', default_rent: '', water_meter_number: '' },
    validate: {
      label: (v) => (v.trim() ? null : 'Label is required'),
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
        unit_type: unit.unit_type,
        default_rent: unit.default_rent,
        water_meter_number: unit.water_meter_number ?? '',
      })
    } else reset()
  }, [opened, unit, setValues, reset])

  const save = useMutation({
    mutationFn: (v: typeof form.values) => {
      const json = {
        label: v.label.trim(),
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
      <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
        <Stack gap="md">
          <Group grow align="flex-start">
            <TextInput label="Label" required data-autofocus {...form.getInputProps('label')} />
            <Select label="Type" required allowDeselect={false} data={UNIT_TYPES} {...form.getInputProps('unit_type')} />
          </Group>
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
