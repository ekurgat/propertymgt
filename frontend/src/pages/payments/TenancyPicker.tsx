import { Group, Select, Stack, Text } from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { IconSearch } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { api } from '../../api/client'
import type { TenantListItem } from '../../api/types'
import { StatusBadge } from '../../ui'

const MIN_SEARCH = 2

const optionLabel = (t: TenantListItem) => `${t.full_name} · ${t.account_number}`

export interface TenancyPickerProps {
  label?: string
  /** The selected tenancy id as a string, or null. */
  value?: string | null
  onChange?: (tenancyId: string | null) => void
  error?: ReactNode
  onFocus?: () => void
  onBlur?: () => void
  'data-autofocus'?: boolean
}

/**
 * Pick a tenancy by searching tenant name, account number, phone or unit on the server
 * (GET /tenants?q=&status=all). Each tenant is offered with their current or latest tenancy.
 */
export function TenancyPicker({ label = 'Tenant', value, onChange, error, ...rest }: TenancyPickerProps) {
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState<TenantListItem | null>(null)
  // Once a tenant is picked the box shows its label: don't search for that text.
  const term = selected && search === optionLabel(selected) ? '' : search.trim()
  const [debounced] = useDebouncedValue(term, 250)
  // GET /tenants is not paginated: search only once the user has typed enough to narrow it.
  const searching = debounced.length >= MIN_SEARCH
  const { data, isFetching } = useQuery({
    enabled: searching,
    queryKey: ['tenants', { q: debounced, status: 'all' }],
    queryFn: () => {
      const params = new URLSearchParams({ status: 'all', q: debounced })
      return api<TenantListItem[]>(`/tenants?${params}`)
    },
    placeholderData: keepPreviousData,
  })
  const rows = (searching ? (data ?? []) : []).filter((t) => t.tenancy_id !== null)
  if (selected && !rows.some((t) => t.tenancy_id === selected.tenancy_id)) rows.unshift(selected)
  const byId = new Map(rows.map((t) => [String(t.tenancy_id), t]))

  return (
    <Select
      label={label}
      required
      searchable
      placeholder="Search name, account no. or unit"
      leftSection={<IconSearch size={16} stroke={1.75} />}
      data={rows.map((t) => ({ value: String(t.tenancy_id), label: optionLabel(t) }))}
      filter={({ options }) => options}
      limit={30}
      value={value}
      searchValue={search}
      onSearchChange={setSearch}
      onChange={(v) => {
        setSelected(v ? (byId.get(v) ?? null) : null)
        onChange?.(v)
      }}
      nothingFoundMessage={!searching ? `Type at least ${MIN_SEARCH} letters of a name, account no. or unit` : isFetching ? 'Searching…' : 'No tenant matches'}
      error={error}
      renderOption={({ option }) => {
        const t = byId.get(option.value)
        if (!t) return option.label
        return (
          <Stack gap={0}>
            <Group gap={6} wrap="nowrap">
              <Text size="sm" fw={600}>
                {t.full_name}
              </Text>
              {t.tenancy_status === 'ended' && <StatusBadge status="ended" />}
            </Group>
            <Text size="xs" c="dimmed">
              {t.account_number} · {t.unit_label}, {t.property_name}
            </Text>
          </Stack>
        )
      }}
      {...rest}
    />
  )
}
