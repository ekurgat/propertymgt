import { Group, SegmentedControl, SimpleGrid, Stack, Text, TextInput } from '@mantine/core'
import { IconChartBar, IconSearch } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { ArrearsRow } from '../../api/types'
import { formatKsh, fromCents, toCents } from '../../format'
import { DataTable, EmptyState, Money, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { plural } from '../payments/payments'
import { ageing, arrearsTotals } from './arrears'
import { reportPath } from './paths'
import { ReportActions, ReportBody } from './shared'

type Who = 'all' | 'active' | 'ended'

/** A thin stacked bar of the four age bands. Decorative: the figures sit beside it. */
function AgeBar({ rows, height = 8 }: { rows: ArrearsRow[]; height?: number }) {
  const { total, bands } = ageing(rows)
  return (
    <div className="tenms-agebar" style={{ height }} aria-hidden>
      {total > 0 && bands.filter((b) => b.cents > 0).map((b) => <span key={b.key} style={{ flexGrow: b.cents, background: b.color }} />)}
    </div>
  )
}

const columns: DataColumn<ArrearsRow>[] = [
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) => (
      <Group gap={6} wrap="nowrap">
        <RowKey to={`/tenants/${r.tenant_id}`}>{r.tenant_name}</RowKey>
        {r.tenancy_status === 'ended' && <StatusBadge status="ended" label="Moved out" />}
      </Group>
    ),
  },
  { key: 'account', label: 'Account', render: (r) => r.account_number },
  { key: 'unit', label: 'Unit', render: (r) => r.unit_label },
  { key: 'property', label: 'Property', hideOnMobile: true, render: (r) => r.property_name },
  { key: 'balance', label: 'Balance', numeric: true, render: (r) => <Money value={r.balance} kind="arrears" bare /> },
  { key: 'age', label: 'Age', hideLabel: true, hideOnMobile: true, width: 110, render: (r) => <AgeBar rows={[r]} height={6} /> },
  { key: 'd0', label: '0–30 days', numeric: true, render: (r) => <Money value={r.days_0_30} bare /> },
  { key: 'd31', label: '31–60 days', numeric: true, render: (r) => <Money value={r.days_31_60} bare /> },
  { key: 'd61', label: '61–90 days', numeric: true, render: (r) => <Money value={r.days_61_90} bare /> },
  { key: 'd90', label: 'Over 90 days', numeric: true, render: (r) => <Money value={r.days_90_plus} kind="arrears" bare /> },
  { key: 'deposit', label: 'Deposit unpaid', numeric: true, hideOnMobile: true, render: (r) => <Money value={r.deposit_outstanding} bare /> },
]

export function ArrearsReport({ propertyId }: { propertyId: string | null }) {
  const path = reportPath('/reports/arrears', { property_id: propertyId })
  const query = useQuery({ queryKey: ['reports', 'arrears', { propertyId }], queryFn: () => api<ArrearsRow[]>(path), placeholderData: keepPreviousData })
  const [who, setWho] = useState<Who>('all')
  const [q, setQ] = useState('')
  const all = query.data ?? []
  const t = query.data && arrearsTotals(query.data)
  const aged = ageing(all)
  const old = aged.bands[3]
  const needle = q.trim().toLowerCase()
  const shown = all.filter(
    (r) => (who === 'all' || r.tenancy_status === who) && (!needle || [r.tenant_name, r.account_number, r.unit_label, r.property_name].some((v) => v.toLowerCase().includes(needle))),
  )
  const filtered = who !== 'all' || needle !== ''
  return (
    <Stack gap="md">
      {t && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
          <StatCard
            label="Active tenancies"
            value={<Money value={t.active} />}
            tone={toCents(t.active) > 0 ? 'debit' : 'default'}
            hint={`Unpaid charges of ${plural(t.activeCount, 'current tenant')}, deposits excluded`}
          />
          <StatCard
            label="Over 90 days old"
            value={<Money value={fromCents(old.cents)} />}
            tone={old.cents > 0 ? 'debit' : 'default'}
            hint={old.cents > 0 ? `${old.share}% of all arrears: the hardest to recover` : 'Nothing has been owed that long'}
          />
          <StatCard label="Moved out" value={<Money value={t.movedOut} />} hint={`Left owed by ${plural(t.movedOutCount, 'former tenant')}, deposits excluded`} />
          <StatCard label="Deposits unpaid" value={<Money value={t.deposits} />} hint="Deposits billed but not yet covered by payments" />
        </SimpleGrid>
      )}
      {aged.total > 0 && (
        <SectionCard title="Ageing" description={`${formatKsh(fromCents(aged.total))} owed by ${plural(all.length, 'tenancy', 'tenancies')}, by how long each charge has gone unpaid. Deposits excluded.`}>
          <AgeBar rows={all} height={12} />
          <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="md" mt="md">
            {aged.bands.map((b) => (
              <div key={b.key}>
                <Group gap={8} wrap="nowrap">
                  <span className="tenms-swatch" style={{ background: b.color }} aria-hidden />
                  <Text size="xs" c="dimmed" fw={550}>
                    {b.label}
                  </Text>
                </Group>
                <Text fw={650} mt={2} style={{ fontVariantNumeric: 'tabular-nums' }}>
                  {formatKsh(fromCents(b.cents))}
                </Text>
                <Text size="xs" c="dimmed">
                  {b.share}% of arrears
                </Text>
              </div>
            ))}
          </SimpleGrid>
        </SectionCard>
      )}
      <SectionCard
        flush
        title="Arrears"
        description="Tenancies that owe money, aged by the date of the unpaid charge. Payments clear the oldest charges first; unpaid deposits are shown apart."
        actions={<ReportActions path={path} title="Arrears and ageing" />}
      >
        {all.length > 0 && (
          <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="xs">
            <TextInput
              size="xs"
              aria-label="Filter arrears"
              placeholder="Tenant, account or unit"
              leftSection={<IconSearch size={14} stroke={1.75} />}
              value={q}
              onChange={(e) => setQ(e.currentTarget.value)}
              w={{ base: '100%', xs: 240 }}
            />
            <SegmentedControl
              size="xs"
              aria-label="Tenancies"
              value={who}
              onChange={(v) => setWho(v as Who)}
              data={[
                { value: 'all', label: 'All' },
                { value: 'active', label: 'Current' },
                { value: 'ended', label: 'Moved out' },
              ]}
            />
            {filtered && (
              <Text size="xs" c="dimmed">
                Showing {shown.length} of {all.length}. The CSV and PDF include every row.
              </Text>
            )}
          </Group>
        )}
        <ReportBody query={query} cols={6} empty={<EmptyState icon={<IconChartBar size={20} stroke={1.75} />} title="No arrears" description="Every tenancy is paid up." />}>
          {() =>
            shown.length ? (
              <DataTable caption="Arrears" minWidth={1020} nowrap rows={shown} rowKey={(x) => x.tenancy_id} columns={columns} />
            ) : (
              <EmptyState title="No matching tenancies" description="Clear the filter to see everyone who owes." />
            )
          }
        </ReportBody>
      </SectionCard>
    </Stack>
  )
}
