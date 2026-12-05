import { ActionIcon, Button, Group, Select, Stack, Text, TextInput, Tooltip } from '@mantine/core'
import { IconPlus, IconTrash } from '@tabler/icons-react'
import type { ChargeCategory } from '../../api/types'
import { CHARGE_CATEGORIES, categoryLabel, newCharge, type ChargeDraft } from './chargeDrafts'

interface ChargesEditorProps {
  value: ChargeDraft[]
  onChange: (next: ChargeDraft[]) => void
  errors?: Record<string, unknown>
  path?: string
}

/** Recurring monthly charges (internet, service charge, ...) billed with the rent. */
export function ChargesEditor({ value, onChange, errors = {}, path = 'charges' }: ChargesEditorProps) {
  const update = (i: number, patch: Partial<ChargeDraft>) => onChange(value.map((c, j) => (j === i ? { ...c, ...patch } : c)))
  const err = (k: string) => errors[k] as string | undefined
  return (
    <Stack gap="xs">
      {value.length === 0 && (
        <Text size="sm" c="dimmed">
          No recurring charges. Rent and water are billed on their own.
        </Text>
      )}
      {value.map((c, i) => (
        <Group key={c.key} gap="xs" align="flex-start" wrap="wrap" className="tenms-charge-row">
          <Select
            label="Category"
            aria-label={`Charge ${i + 1} category`}
            data={CHARGE_CATEGORIES}
            allowDeselect={false}
            value={c.category}
            onChange={(v) => {
              const category = (v ?? 'other') as ChargeCategory
              // keep a typed name; replace one that was only the old category's default
              const name = c.name === categoryLabel(c.category) || !c.name.trim() ? categoryLabel(category) : c.name
              update(i, { category, name })
            }}
            w={150}
          />
          <TextInput
            label="Name"
            aria-label={`Charge ${i + 1} name`}
            value={c.name}
            onChange={(e) => update(i, { name: e.currentTarget.value })}
            error={err(`${path}.${i}.name`)}
            style={{ flex: '1 1 140px' }}
          />
          <TextInput
            label="Monthly amount"
            aria-label={`Charge ${i + 1} monthly amount`}
            inputMode="decimal"
            leftSection={<Text size="xs" c="dimmed">KSh</Text>}
            leftSectionWidth={44}
            value={c.amount}
            onChange={(e) => update(i, { amount: e.currentTarget.value })}
            error={err(`${path}.${i}.amount`)}
            w={150}
          />
          <Tooltip label="Remove charge">
            <ActionIcon mt={26} aria-label={`Remove charge ${i + 1}`} onClick={() => onChange(value.filter((_, j) => j !== i))}>
              <IconTrash size={18} stroke={1.75} />
            </ActionIcon>
          </Tooltip>
        </Group>
      ))}
      <div>
        <Button variant="default" size="xs" leftSection={<IconPlus size={14} stroke={2} />} onClick={() => onChange([...value, newCharge()])}>
          Add charge
        </Button>
      </div>
    </Stack>
  )
}
