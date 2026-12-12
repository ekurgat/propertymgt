import { Alert, Anchor, Button, SimpleGrid, Skeleton, Stack, Text } from '@mantine/core'
import { modals } from '@mantine/modals'
import { IconCalendarEvent, IconCircleCheck, IconFile, IconFileImport, IconFileSpreadsheet } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link, useParams } from 'react-router-dom'
import { ApiError, api } from '../../api/client'
import type { StatementImport, StatementRow } from '../../api/types'
import { formatDate } from '../../dates'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, Money, PageHeader, EmptyState, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { REASON_LABELS, invalidatePaymentData, plural } from './payments'

const columns: DataColumn<StatementRow>[] = [
  { key: 'reference', label: 'Receipt', render: (r) => <RowKey>{r.reference ?? `Row ${r.line}`}</RowKey> },
  {
    key: 'status',
    label: 'Status',
    render: (r) => (
      <Stack gap={2} align="flex-start">
        <StatusBadge status={r.status} />
        {r.reason && (
          <Text size="xs" c="dimmed">
            {REASON_LABELS[r.reason] ?? r.reason}
          </Text>
        )}
      </Stack>
    ),
  },
  { key: 'date', label: 'Paid', render: (r) => (r.paid_at ? formatDate(r.paid_at) : <Dash />) },
  { key: 'account', label: 'Account', render: (r) => r.account_ref ?? <Dash /> },
  { key: 'tenant', label: 'Tenant', render: (r) => r.tenant_name ?? <Dash /> },
  { key: 'unit', label: 'Unit', render: (r) => r.unit_label ?? <Dash /> },
  { key: 'payer', label: 'Payer', hideOnMobile: true, render: (r) => r.payer_name ?? r.payer_phone ?? <Dash /> },
  { key: 'line', label: 'Row', numeric: true, hideOnMobile: true, render: (r) => r.line },
  { key: 'amount', label: 'Amount', numeric: true, render: (r) => (r.amount ? <Money value={r.amount} /> : <Dash />) },
]

export function StatementPage() {
  const id = Number(useParams().id)
  const qc = useQueryClient()
  const { data: imp, isLoading, isError } = useQuery({ queryKey: ['statement', id], queryFn: () => api<StatementImport>(`/statements/${id}`) })
  const commit = useMutation({
    mutationFn: () => api<StatementImport>(`/statements/${id}/commit`, { method: 'POST' }),
    onSuccess: (next) => {
      qc.setQueryData(['statement', id], next)
      invalidatePaymentData(qc)
      notifyOk(`Imported ${plural(next.counts.matched + next.counts.unmatched, 'payment')}`)
    },
    onError: (err) => {
      // Someone else committed it meanwhile: show the committed result.
      if (err instanceof ApiError && err.code === 'statement_committed') void qc.invalidateQueries({ queryKey: ['statement', id] })
      notifyError(err)
    },
  })

  const back = { to: '/payments', label: 'Payments' }
  if (isError)
    return (
      <>
        <PageHeader title="Statement import" back={back} />
        <Alert color="red" variant="light">
          Statement import not found.
        </Alert>
      </>
    )

  const c = imp?.counts
  const importable = c ? c.matched + c.unmatched : 0
  const preview = imp?.status === 'preview'
  const confirmCommit = () =>
    modals.openConfirmModal({
      title: `Import ${plural(importable, 'payment')}?`,
      children: (
        <Text size="sm">
          {plural(c!.matched, 'payment')} will be posted to tenant statements (tenants with an email address are receipted by email);{' '}
          {plural(c!.unmatched, 'payment')} will go to Suspense for you to assign. {c!.duplicate + c!.invalid > 0 && `${plural(c!.duplicate + c!.invalid, 'row')} (duplicate or invalid) will be skipped.`}
        </Text>
      ),
      labels: { confirm: `Import ${plural(importable, 'payment')}`, cancel: 'Cancel' },
      onConfirm: () => commit.mutate(),
    })

  return (
    <div className="tenms-dense">
      <PageHeader
        back={back}
        title={imp ? (preview ? 'Check statement' : 'Statement imported') : <Skeleton height={28} width={240} radius="sm" />}
        lead={
          <span className="tenms-avatar tenms-avatar-lg" aria-hidden>
            <IconFileSpreadsheet size={22} stroke={1.6} />
          </span>
        }
        description={
          imp && (
            <span className="tenms-meta">
            <span>
                <IconFile size={14} stroke={1.75} aria-hidden />
                {imp.filename}
              </span>
            <span>
                <IconCalendarEvent size={14} stroke={1.75} aria-hidden />
                Uploaded {formatDate(imp.created_at)}
              </span>
            {imp.committed_at && (
              <span>
                <IconCircleCheck size={14} stroke={1.75} aria-hidden />
                Imported {formatDate(imp.committed_at)}
              </span>
            )}
          </span>
          )
        }
        actions={
          preview && (
            <Button leftSection={<IconFileImport size={16} stroke={2} />} onClick={confirmCommit} disabled={importable === 0} loading={commit.isPending}>
              Import payments
            </Button>
          )
        }
      />
      {isLoading && <Skeleton height={88} mb="md" />}
      {imp && c && (
        <Stack gap="md">
          <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
            <StatCard label="Matched" value={c.matched} hint="Account number found: posted to the tenant" />
            <StatCard label="Unmatched" value={c.unmatched} hint="No tenant with that account: goes to Suspense" />
            <StatCard label="Duplicates" value={c.duplicate} hint="Receipt already recorded: skipped" />
            <StatCard label="Invalid" value={c.invalid} hint="Missing or unreadable fields: skipped" />
          </SimpleGrid>
          {!preview && (
            <Alert color="green" variant="light" title="Import complete">
              {plural(c.matched, 'payment')} posted to tenant statements and {plural(c.unmatched, 'payment')} sent to Suspense.{' '}
              {c.unmatched > 0 && (
                <Anchor component={Link} to="/payments?tab=suspense" inherit>
                  Assign suspense payments
                </Anchor>
              )}
            </Alert>
          )}
          {preview && importable === 0 && (
            <Alert color="gray" variant="light">
              Nothing to import: every row is a duplicate or invalid.
            </Alert>
          )}
          <SectionCard flush title="Rows" description={`${plural(c.total, 'payment row')} read from the file, in file order.`}>
            {imp.rows.length ? (
              <DataTable caption="Statement rows" minWidth={860} rows={imp.rows} rowKey={(r) => r.line} columns={columns} />
            ) : (
              <EmptyState title="No payment rows" description="The file has no completed payments received. Check it is the PayBill statement, not a withdrawal report." />
            )}
          </SectionCard>
        </Stack>
      )}
    </div>
  )
}
