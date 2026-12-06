import { NumberInput, SimpleGrid, Stack, Text, TextInput } from '@mantine/core'
import { MAX_VEHICLES, resizeVehicles, type VehicleDraft } from './vehicles'

interface Props {
  value: VehicleDraft[]
  onChange: (next: VehicleDraft[]) => void
  /** Form errors keyed by path, e.g. form.errors. */
  errors: Record<string, unknown>
}

/** "Number of vehicles", then one registration number + colour row per vehicle. */
export function VehiclesEditor({ value, onChange, errors }: Props) {
  const set = (i: number, field: keyof VehicleDraft, text: string) =>
    onChange(value.map((v, j) => (j === i ? { ...v, [field]: text } : v)))
  const err = (path: string) => (errors[path] as string | undefined) ?? undefined
  return (
    <Stack gap="xs">
      <NumberInput
        label="Number of vehicles"
        description={`Cars, motorbikes or other vehicles parked on the property (up to ${MAX_VEHICLES})`}
        min={0}
        max={MAX_VEHICLES}
        allowDecimal={false}
        allowNegative={false}
        clampBehavior="strict"
        w={260}
        value={value.length}
        onChange={(n) => onChange(resizeVehicles(value, typeof n === 'number' ? n : 0))}
      />
      {value.map((v, i) => (
        <SimpleGrid key={i} cols={{ base: 1, sm: 3 }} spacing="sm" verticalSpacing={4}>
          <TextInput
            label={`Vehicle ${i + 1}: registration number`}
            placeholder="e.g. KDA 123A"
            required
            value={v.reg_number}
            onChange={(e) => set(i, 'reg_number', e.currentTarget.value)}
            onBlur={(e) => set(i, 'reg_number', e.currentTarget.value.toUpperCase())}
            error={err(`vehicles.${i}.reg_number`)}
            styles={{ input: { textTransform: 'uppercase' } }}
          />
          <TextInput
            label={`Vehicle ${i + 1}: colour`}
            placeholder="e.g. White"
            required
            value={v.color}
            onChange={(e) => set(i, 'color', e.currentTarget.value)}
            error={err(`vehicles.${i}.color`)}
          />
        </SimpleGrid>
      ))}
      {value.length === 0 && (
        <Text size="xs" c="dimmed">
          No vehicles.
        </Text>
      )}
    </Stack>
  )
}
