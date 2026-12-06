import { Text } from '@mantine/core'
import { useDebouncedValue } from '@mantine/hooks'
import { Spotlight } from '@mantine/spotlight'
import { IconBuildingCommunity, IconCash, IconFileInvoice, IconSearch, IconUser, type Icon } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../api/client'
import type { SearchResponse, SearchResult } from '../api/types'

export interface QuickSearchDestination {
  to: string
  label: string
  icon: Icon
}

const KIND_ICONS: Record<SearchResult['kind'], Icon> = {
  tenant: IconUser,
  invoice: IconFileInvoice,
  payment: IconCash,
  property: IconBuildingCommunity,
}
const KIND_LABELS: Record<SearchResult['kind'], string> = {
  tenant: 'Tenant',
  invoice: 'Invoice',
  payment: 'Payment',
  property: 'Property',
}

/**
 * ⌘K / Ctrl+K quick search: jump to any page the user can open, or to a tenant, invoice, payment or
 * property found by GET /api/search (debounced, 2 characters or more).
 */
export function QuickSearch({ destinations }: { destinations: QuickSearchDestination[] }) {
  const navigate = useNavigate()
  const [query, setQuery] = useState('')
  const [debounced] = useDebouncedValue(query.trim(), 200)
  const live = debounced.length >= 2
  const search = useQuery({
    queryKey: ['search', debounced],
    queryFn: () => api<SearchResponse>(`/search?q=${encodeURIComponent(debounced)}`),
    enabled: live,
    placeholderData: keepPreviousData,
    staleTime: 30_000,
  })
  const q = query.trim().toLowerCase()
  const pages = destinations.filter((d) => !q || d.label.toLowerCase().includes(q))
  const results = live ? (search.data?.results ?? []) : []

  return (
    <Spotlight.Root query={query} onQueryChange={setQuery} shortcut={['mod + K']} scrollable maxHeight={440} radius="lg">
      <Spotlight.Search
        placeholder="Search tenants, invoices, payments, properties or pages"
        aria-label="Quick search"
        leftSection={<IconSearch size={18} stroke={1.75} aria-hidden />}
      />
      <Spotlight.ActionsList>
        {results.length > 0 && (
          <Spotlight.ActionsGroup label="Records" className="tenms-spotlight-group">
            {results.map((r) => {
              const I = KIND_ICONS[r.kind] ?? IconSearch
              return (
                <Spotlight.Action
                  key={`${r.kind}-${r.id}`}
                  className="tenms-spotlight-action"
                  label={r.title}
                  description={`${KIND_LABELS[r.kind] ?? r.kind} · ${r.subtitle}`}
                  leftSection={<I size={18} stroke={1.75} aria-hidden />}
                  onClick={() => navigate(r.url)}
                />
              )
            })}
          </Spotlight.ActionsGroup>
        )}
        {pages.length > 0 && (
          <Spotlight.ActionsGroup label="Go to" className="tenms-spotlight-group">
            {pages.map(({ to, label, icon: I }) => (
              <Spotlight.Action
                key={to}
                className="tenms-spotlight-action"
                label={label}
                leftSection={<I size={18} stroke={1.75} aria-hidden />}
                onClick={() => navigate(to)}
              />
            ))}
          </Spotlight.ActionsGroup>
        )}
        {results.length === 0 && pages.length === 0 && (
          <Spotlight.Empty>
            <Text size="sm" c="dimmed">
              {live && search.isFetching ? 'Searching…' : 'Nothing found.'}
            </Text>
          </Spotlight.Empty>
        )}
      </Spotlight.ActionsList>
    </Spotlight.Root>
  )
}
