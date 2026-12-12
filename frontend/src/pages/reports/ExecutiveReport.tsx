import { Alert, Anchor, Badge, Group, Progress, SimpleGrid, Skeleton, Stack, Text } from '@mantine/core'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { ExecutiveProperty, ExecutiveReport as Executive } from '../../api/types'
import { formatDate } from '../../dates'
import { formatKsh, fromCents, toCents } from '../../format'
import { DataTable, Money, PdfPreviewButton, RowKey, SectionCard, StatCard, type DataColumn } from '../../ui'
import { CollectionsChart } from '../dashboard/CollectionsChart'
import { plural } from '../payments/payments'
import { reportPath, sumCents } from './paths'

/** Collected as a whole percent of billed, from integer cents; null when nothing was billed. */
const ratio = (collected: string, billed: string) => {
  const b = toCents(billed)
  return b > 0 ? Math.round((toCents(collected) * 100) / b) : null
}

const propertyColumns: DataColumn<ExecutiveProperty>[] = [
  { key: 'property', label: 'Property', render: (r) => <RowKey to={`/properties/${r.property_id}`}>{r.property_name}</RowKey> },
  { key: 'units', label: 'Let', numeric: true, render: (r) => `${r.occupied} / ${r.units}` },
  {
    key: 'rate',
    label: 'Occupancy',
    width: 150,
    render: (r) => (
      <Group gap={8} wrap="nowrap">
        <Progress value={Number(r.occupancy_rate)} size="sm" radius="xl" color="slate" style={{ flex: 1, minWidth: 48 }} aria-hidden />
        <Text size="sm" inherit style={{ fontVariantNumeric: 'tabular-nums' }}>
          {Math.round(Number(r.occupancy_rate))}%
        </Text>
      </Group>
    ),
  },
  { key: 'expected', label: 'Expected / month', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.expected_monthly} bare /> },
  { key: 'billed', label: 'Billed', numeric: true, render: (r) => <Money value={r.billed_this_month} bare /> },
  { key: 'collected', label: 'Collected', numeric: true, render: (r) => <Money value={r.collected_this_month} bare /> },
  {
    key: 'ratio',
    label: 'Collected %',
    numeric: true,
    hideOnMobile: true,
    render: (r) => {
      const pct = ratio(r.collected_this_month, r.billed_this_month)
      return pct === null ? '–' : `${pct}%`
    },
  },
  { key: 'arrears', label: 'Arrears', numeric: true, render: (r) => <Money value={r.arrears} kind="arrears" bare /> },
]

function Fact({ label, children, to, linkLabel }: { label: string; children: ReactNode; to?: string; linkLabel?: string }) {
  return (
    <div className="tenms-fact">
      <Text size="sm" c="dimmed">
        {label}
      </Text>
      <Group gap="sm" wrap="nowrap">
        <Text size="sm" fw={650} style={{ fontVariantNumeric: 'tabular-nums' }}>
          {children}
        </Text>
        {to && (
          <Anchor component={Link} to={to} size="xs">
            {linkLabel}
          </Anchor>
        )}
      </Group>
    </div>
  )
}

export function ExecutiveReport({ propertyId, propertyName }: { propertyId: string | null; propertyName?: string }) {
  const path = reportPath('/reports/executive', { property_id: propertyId })
  const query = useQuery({ queryKey: ['reports', 'executive', { propertyId }], queryFn: () => api<Executive>(path), placeholderData: keepPreviousData })
  if (query.isError)
    return (
      <Alert color="red" variant="light">
        Could not load the executive summary.
      </Alert>
    )
  if (!query.data)
    return (
      <Stack gap="md">
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
          {Array.from({ length: 4 }, (_, i) => (
            <Skeleton key={i} height={132} radius="lg" />
          ))}
        </SimpleGrid>
        <Skeleton height={300} radius="lg" />
      </Stack>
    )
  const { portfolio: p, properties, collections_by_month: months, as_at } = query.data
  const occupancy = Math.round(Number(p.occupancy_rate))
  const collection = p.collection_rate === null ? null : Number(p.collection_rate)
  const arrears = toCents(p.arrears_total)
  const old = toCents(p.arrears_90_plus)
  const windowBilled = sumCents(months, (m) => m.billed)
  const windowCollected = sumCents(months, (m) => m.collected)
  const windowRatio = ratio(windowCollected, windowBilled)
  // What this month's collections leave uncollected, never below zero (earlier balances can push collected past billed).
  const gap = Math.max(0, toCents(p.billed_this_month) - toCents(p.collected_this_month))
  return (
    <Stack gap="md">
      <Group justify="space-between" gap="sm" wrap="wrap">
        <Text size="sm" c="dimmed">
          {propertyName ?? `${plural(p.properties, 'property', 'properties')}, ${plural(p.units, 'unit')}`} · as at {formatDate(as_at)}
        </Text>
        <PdfPreviewButton path={path} title="Executive summary" />
      </Group>
      <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
        <StatCard
          label="Collected this month"
          value={<Money value={p.collected_this_month} />}
          tone="credit"
          badge={
            collection !== null && (
              <Badge variant="light" color={collection >= 90 ? 'green' : collection >= 60 ? 'yellow' : 'red'}>
                {Math.round(collection)}% of billed
              </Badge>
            )
          }
          progress={collection !== null ? { value: Math.min(100, collection), color: 'brand', label: `${Math.round(collection)}% of this month's billing collected` } : undefined}
          hint={`Of ${formatKsh(p.billed_this_month)} billed${p.collection_rate !== null ? ` (${p.collection_rate}%)` : ''}`}
        />
        <StatCard
          label="Still to collect"
          value={<Money value={fromCents(gap)} />}
          hint={gap > 0 ? "This month's billing not yet paid" : "This month's billing is covered"}
        />
        <StatCard
          label="Arrears"
          value={<Money value={p.arrears_total} />}
          tone={arrears > 0 ? 'debit' : 'default'}
          badge={
            old > 0 && (
              <Badge variant="light" color="red">
                {Math.round((old * 100) / arrears)}% over 90 days
              </Badge>
            )
          }
          hint={`${formatKsh(p.arrears_90_plus)} over 90 days`}
        />
        <StatCard
          label="Occupancy"
          value={`${p.occupancy_rate}%`}
          progress={{ value: occupancy, label: `${occupancy}% of units let` }}
          hint={`${p.occupied} of ${p.units} units let${p.vacant ? `, ${p.vacant} vacant` : ''}`}
        />
      </SimpleGrid>
      <SimpleGrid cols={{ base: 1, md: 3 }} spacing="md">
        <div className="tenms-span-2">
          <SectionCard
            title="Billed against collected"
            description={`Last 6 months: billed ${formatKsh(windowBilled)}, collected ${formatKsh(windowCollected)}${windowRatio !== null ? ` (${windowRatio}%)` : ''}.`}
          >
            <CollectionsChart months={months} />
          </SectionCard>
        </div>
        <SectionCard title="Portfolio" description="Where things stand today.">
          <div className="tenms-facts">
            <Fact label="Expected a month">{formatKsh(p.expected_monthly)}</Fact>
            <Fact label="Deposits held">{formatKsh(p.deposits_held)}</Fact>
            <Fact label="Vacant units" to="/reports?tab=rent-roll" linkLabel="Rent roll">
              {p.vacant}
            </Fact>
            <Fact label="Open requests" to="/maintenance" linkLabel="View">
              {p.open_maintenance}
            </Fact>
            <Fact label="Urgent requests">
              <Text span inherit c={p.urgent_maintenance > 0 ? 'var(--tenms-debit)' : undefined}>
                {p.urgent_maintenance}
              </Text>
            </Fact>
          </div>
        </SectionCard>
      </SimpleGrid>
      <SectionCard
        flush
        title="By property"
        description={`Billed ${formatKsh(sumCents(properties, (r) => r.billed_this_month))}, collected ${formatKsh(sumCents(properties, (r) => r.collected_this_month))}, arrears ${formatKsh(sumCents(properties, (r) => r.arrears))} this month.`}
      >
        <DataTable caption="Executive summary by property" minWidth={900} nowrap rows={properties} rowKey={(r) => r.property_id} columns={propertyColumns} />
      </SectionCard>
    </Stack>
  )
}
