import { confirmAction } from '../../ui/confirm'
import { Accordion, Alert, Anchor, Button, Group, SimpleGrid, Skeleton, Stack, Text } from '@mantine/core'
import { modals } from '@mantine/modals'
import { IconCalendarDollar, IconCalendarEvent, IconFileInvoice, IconRefresh, IconSend } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { BillingRunDetail, BillingRunInvoice, BillingRunSummary } from '../../api/types'
import { formatDate, formatMonth } from '../../dates'
import { formatKsh, fromCents, toCents } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { InvoiceLines, InvoiceSummary } from '../invoices/InvoiceLines'
import { usePermissions } from '../../auth/permissions'

type PropertyTotal = BillingRunDetail['properties'][number]

const propertyColumns: DataColumn<PropertyTotal>[] = [
  { key: 'property', label: 'Property', render: (p) => <RowKey>{p.property_name}</RowKey> },
  { key: 'invoices', label: 'Invoices', numeric: true, render: (p) => p.invoice_count },
  { key: 'charges', label: 'Charges', numeric: true, render: (p) => <Money value={p.charges} /> },
]

const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

function InvoiceItem({ inv, editable }: { inv: BillingRunInvoice; editable: boolean }) {
  return (
    <Accordion.Item value={String(inv.id)}>
      <Accordion.Control>
        <Group justify="space-between" gap="sm" wrap="wrap">
          <Group gap="sm" wrap="wrap" miw={0}>
            <Text span className="tenms-rowkey">
              {inv.unit_label}
            </Text>
            <Text span size="sm">
              {inv.tenant_name}
            </Text>
            {inv.number && (
              <Text span size="sm" c="dimmed">
                {inv.number}
              </Text>
            )}
            {inv.status !== 'draft' && <StatusBadge status={inv.status} />}
            {inv.flags.map((f) => (
              <StatusBadge key={f} status={f} />
            ))}
          </Group>
          <Money value={inv.charges} size="sm" fw={600} />
        </Group>
      </Accordion.Control>
      <Accordion.Panel>
        <InvoiceLines invoiceId={inv.id} lines={inv.lines} editable={editable && inv.status === 'draft'} caption={`Lines for ${inv.unit_label}`} />
        <Group justify="space-between" align="flex-end" wrap="wrap" gap={0}>
          <Anchor component={Link} to={`/invoices/${inv.id}`} className="tenms-anchor" size="sm" px="md" py="sm">
            Open invoice
          </Anchor>
          <InvoiceSummary charges={inv.charges} balance_bf={inv.balance_bf} bf_provisional={inv.bf_provisional} total={inv.total} />
        </Group>
      </Accordion.Panel>
    </Accordion.Item>
  )
}

export function BillingRunPage() {
  const { can } = usePermissions()
  const id = Number(useParams().id)
  const qc = useQueryClient()
  const { data: run, isLoading, isError } = useQuery({ queryKey: ['billing-run', id], queryFn: () => api<BillingRunDetail>(`/billing-runs/${id}`) })

  const onRun = (msg: string) => (next: BillingRunDetail) => {
    qc.setQueryData(['billing-run', id], next)
    void qc.invalidateQueries({ queryKey: ['billing-runs'] })
    void qc.invalidateQueries({ queryKey: ['invoices'] })
    void qc.invalidateQueries({ queryKey: ['invoice'] })
    void qc.invalidateQueries({ queryKey: ['tenancy'] })
    void qc.invalidateQueries({ queryKey: ['tenants'] })
    void qc.invalidateQueries({ queryKey: ['tenant'] })
    // Issuing voids drafts of ended tenancies; refreshing adds drafts for new ones.
    void qc.invalidateQueries({ queryKey: ['units'] })
    notifyOk(msg)
  }
  const refresh = useMutation({
    mutationFn: () => api<BillingRunDetail>(`/billing-runs/${id}/refresh`, { method: 'POST' }),
    onSuccess: onRun('Run refreshed. Tenancies missing an invoice for this month now have drafts.'),
    onError: notifyError,
  })
  const issue = useMutation({
    mutationFn: () => api<BillingRunDetail>(`/billing-runs/${id}/issue`, { method: 'POST' }),
    onSuccess: onRun('Invoices issued. Tenants with an email address have been sent theirs.'),
    onError: notifyError,
  })

  if (isError)
    return (
      <>
        <PageHeader title="Billing run" back={{ to: '/billing', label: 'Billing' }} />
        <Alert color="red" variant="light">
          Billing run not found.
        </Alert>
      </>
    )

  // The runs list is only known when the billing page was visited first; otherwise link to /billing.
  const latestRun = qc
    .getQueryData<BillingRunSummary[]>(['billing-runs'])
    ?.reduce<BillingRunSummary | undefined>((a, r) => (!a || r.period > a.period || (r.period === a.period && r.id > a.id) ? r : a), undefined)
  const latestLink = latestRun && latestRun.id !== id ? `/billing/${latestRun.id}` : '/billing'
  const blockedIssue = !!run && !run.is_latest && run.missing_count > 0
  const drafts = run?.invoices.filter((i) => i.status === 'draft') ?? []
  const draftCharges = fromCents(drafts.reduce((s, i) => s + toCents(i.charges), 0))
  const flagged = drafts.filter((i) => i.flags.length > 0).length
  const editable = run?.status === 'draft'

  const confirmIssue = () =>
    modals.openConfirmModal({
      title: `Issue ${plural(drafts.length, 'invoice')}?`,
      children: (
        <Stack gap="xs">
          <Text size="sm">
            {plural(drafts.length, 'draft invoice')} totalling {formatKsh(draftCharges)} in new charges will be numbered, posted to tenant statements and
            emailed. Issued invoices can only be voided, not edited.
          </Text>
          {flagged > 0 && (
            <Text size="sm" fw={600}>
              {plural(flagged, 'invoice')} still {flagged === 1 ? 'has' : 'have'} flags to check.
            </Text>
          )}
          <Text size="sm" c="dimmed">
            Drafts for tenancies that have ended since the run was generated are voided instead.
          </Text>
        </Stack>
      ),
      labels: { confirm: `Issue ${plural(drafts.length, 'invoice')}`, cancel: 'Cancel' },
      onConfirm: () => issue.mutate(),
    })

  return (
    <div className="tenms-dense">
      <PageHeader
        back={{ to: '/billing', label: 'Billing' }}
        title={run ? `${formatMonth(run.period)} billing run` : <Skeleton height={28} width={280} radius="sm" />}
        lead={
          <span className="tenms-avatar tenms-avatar-lg" aria-hidden>
            <IconCalendarDollar size={22} stroke={1.6} />
          </span>
        }
        description={
          run && (
            <span className="tenms-meta">
            <span>
                <IconCalendarEvent size={14} stroke={1.75} aria-hidden />
                Generated {formatDate(run.created_at)}
              </span>
            <span>
                <IconFileInvoice size={14} stroke={1.75} aria-hidden />
                {plural(run.invoice_count, 'invoice')}
              </span>
          </span>
          )
        }
        actions={
          run && (
            <>
              {run.is_latest && can('billing.manage') && (
                <Button variant="default" leftSection={<IconRefresh size={16} stroke={2} />} loading={refresh.isPending} onClick={() => confirmAction({ title: 'Refresh the draft invoices in this run?', confirm: 'Refresh', onConfirm: () => refresh.mutate() })}>
                  Refresh
                </Button>
              )}
              {run.status === 'draft' && drafts.length > 0 && can('billing.manage') && (
                <Button leftSection={<IconSend size={16} stroke={2} />} loading={issue.isPending} disabled={blockedIssue} onClick={confirmIssue}>
                  Issue invoices
                </Button>
              )}
            </>
          )
        }
      />
      {isLoading && <Skeleton height={88} mb="md" />}
      {run && (
        <Stack gap="md">
          {run.missing_count > 0 && (
            <Alert
              color="orange"
              variant="light"
              title={run.missing_count === 1 ? '1 tenancy is not in this run yet' : `${run.missing_count} tenancies are not in this run yet`}
            >
              <Stack gap="xs" align="flex-start">
                {run.is_latest ? (
                <Text size="sm">
                  {run.missing_count === 1 ? 'A tenancy was' : 'Tenancies were'} added after this run was generated (a move-in or an import). Refresh the run to
                  add {run.missing_count === 1 ? 'its draft' : 'their drafts'} before issuing, so nobody goes unbilled for {formatMonth(run.period)}.
                </Text>
                ) : (
                  <>
                    <Text size="sm">Newer runs exist, so this run can't be refreshed. Refresh the latest run, then this run can be issued.</Text>
                    <Anchor component={Link} to={latestLink} className="tenms-anchor" size="sm">
                      Go to the latest run
                    </Anchor>
                  </>
                )}
                {run.is_latest && can('billing.manage') && (
                  <Button size="xs" leftSection={<IconRefresh size={14} stroke={2} />} loading={refresh.isPending} onClick={() => confirmAction({ title: 'Refresh the draft invoices in this run?', confirm: 'Refresh', onConfirm: () => refresh.mutate() })}>
                    Refresh run
                  </Button>
                )}
              </Stack>
            </Alert>
          )}
          <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
            <StatCard label="Status" value={<StatusBadge status={run.status} />} hint={`Generated ${formatDate(run.created_at)}`} />
            <StatCard label="Invoices" value={run.invoice_count} hint={run.status === 'draft' ? `${drafts.length} draft` : 'Void invoices excluded'} />
            <StatCard label="New charges" value={<Money value={run.charges} />} hint="Excludes balances brought forward" />
            <StatCard label="Flagged" value={run.flag_count} hint={run.flag_count ? 'Invoices with a line to check' : 'Nothing to check'} />
          </SimpleGrid>
          <SectionCard flush title="By property">
            {run.properties.length ? (
              <DataTable pageSize={0} caption="Totals by property" minWidth={420} rows={run.properties} rowKey={(p) => p.property_id} columns={propertyColumns} />
            ) : (
              <EmptyState title="No invoices in this run" description="No active tenancy needed billing for this month." />
            )}
          </SectionCard>
          {run.invoices.length > 0 && (
            <SectionCard flush title="Invoices" description={editable ? 'Open an invoice to check its lines. Draft lines can be added, edited or removed.' : undefined}>
              <Accordion multiple className="tenms-run-invoices" chevronPosition="left">
                {run.invoices.map((inv) => (
                  <InvoiceItem key={inv.id} inv={inv} editable={editable ?? false} />
                ))}
              </Accordion>
            </SectionCard>
          )}
        </Stack>
      )}
    </div>
  )
}
