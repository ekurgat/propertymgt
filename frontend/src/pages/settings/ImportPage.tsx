import { Alert, Anchor, Button, FileInput, Group, SimpleGrid, Stack, Text } from '@mantine/core'
import { modals } from '@mantine/modals'
import { IconDownload, IconFileImport, IconFileSpreadsheet } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { ApiError, api } from '../../api/client'
import type { ImportRow, PortfolioImport, PortfolioImportItem } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { formatDate } from '../../dates'
import { toSignedMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { friendlyError } from '../auth/errors'
import { plural } from '../payments/payments'
import { COLUMN_LABELS, IMPORT_AFFECTED_KEYS, TEMPLATE_URL, rowErrorText } from './imports'

function invalidateImportData(qc: QueryClient) {
  for (const key of IMPORT_AFFECTED_KEYS) void qc.invalidateQueries({ queryKey: [key] })
}

/** A money cell as typed in the file: formatted when it parses, else the raw text. */
function CellMoney({ value, kind = 'amount' }: { value: string | null | undefined; kind?: 'amount' | 'balance' }) {
  if (!value) return <Dash />
  const m = toSignedMoneyString(value)
  return m ? <Money value={m} kind={kind} /> : <>{value}</>
}

function Hint({ children }: { children: string }) {
  return (
    <Text size="xs" c="dimmed">
      {children}
    </Text>
  )
}

const rowColumns: DataColumn<ImportRow>[] = [
  { key: 'line', label: 'Row', render: (r) => <RowKey>Row {r.line}</RowKey> },
  {
    key: 'check',
    label: 'Check',
    render: (r) =>
      r.errors.length ? (
        <Stack gap={2} align="flex-start">
          <StatusBadge status="invalid" />
          {r.errors.map((e) => (
            <Text key={e.field} size="xs" c="red">
              {rowErrorText(e)}
            </Text>
          ))}
        </Stack>
      ) : (
        <StatusBadge status="ready" />
      ),
  },
  {
    key: 'tenant',
    label: 'Tenant',
    render: (r) => (
      <Stack gap={0}>
        <span>{r.data.tenant_name ?? <Dash />}</span>
        <Hint>{[r.data.email, r.new_tenant ? null : 'existing tenant'].filter(Boolean).join(' · ')}</Hint>
      </Stack>
    ),
  },
  {
    key: 'unit',
    label: 'Unit',
    render: (r) => (
      <Stack gap={0}>
        <span>{[r.data.property, r.data.unit].filter(Boolean).join(' · ') || <Dash />}</span>
        <Hint>{r.new_property ? 'new property, new unit' : r.new_unit ? 'new unit' : 'existing unit'}</Hint>
      </Stack>
    ),
  },
  { key: 'start', label: 'Start', render: (r) => r.data.start_date ?? <Dash /> },
  {
    key: 'account',
    label: 'Account',
    render: (r) => r.account_number ?? r.data.account_number ?? <Hint>allocated on import</Hint>,
  },
  { key: 'rent', label: 'Rent', numeric: true, hideOnMobile: true, render: (r) => <CellMoney value={r.data.monthly_rent} /> },
  { key: 'deposit', label: 'Deposit held', numeric: true, hideOnMobile: true, render: (r) => <CellMoney value={r.data.deposit_held} /> },
  { key: 'opening', label: 'Opening balance', numeric: true, render: (r) => <CellMoney value={r.data.opening_balance} kind="balance" /> },
]

function UploadCard({ primary, onUploaded }: { primary: boolean; onUploaded: (imp: PortfolioImport) => void }) {
  const [file, setFile] = useState<File | null>(null)
  const [error, setError] = useState<string | null>(null)
  const upload = useMutation({
    mutationFn: (f: File) => {
      const fd = new FormData()
      fd.append('file', f)
      return api<PortfolioImport>('/imports', { method: 'POST', body: fd })
    },
    onSuccess: (imp) => {
      setFile(null)
      onUploaded(imp)
    },
    onError: (err) => {
      const missing = err instanceof ApiError && Array.isArray(err.extra.columns) ? (err.extra.columns as string[]) : []
      setError(missing.length ? `Missing columns: ${missing.map((c) => COLUMN_LABELS[c] ?? c).join(', ')}.` : friendlyError(err))
    },
  })
  return (
    <SectionCard title="Upload a spreadsheet" description="One row per tenancy. You will check every row before anything is imported.">
      <form
        onSubmit={(e) => {
          e.preventDefault()
          if (!file) setError('Choose the spreadsheet file')
          else upload.mutate(file)
        }}
        noValidate
      >
        <Stack gap="md">
          <Text size="sm" maw="70ch">
            Fill in the template: property, unit and unit type; the tenant; the start date and monthly rent; the deposit you already hold and the opening balance
            (arrears positive, credit negative); the last meter reading with its date; and the tenant's existing account number (left blank, TenMS allocates one).
            Rows with the same property or email share the property or tenant, and existing properties and vacant units are matched by name.
          </Text>
          <Anchor href={TEMPLATE_URL} download size="sm" w="fit-content">
            <Group gap={6} wrap="nowrap">
              <IconDownload size={16} stroke={1.75} aria-hidden />
              Download the template (CSV)
            </Group>
          </Anchor>
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <FileInput
              label="Spreadsheet"
              required
              placeholder="Choose a .csv or .xlsx file"
              accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
              leftSection={<IconFileSpreadsheet size={16} stroke={1.75} />}
              description="Up to 5 MB"
              value={file}
              onChange={(f) => {
                setFile(f)
                setError(null)
              }}
              error={error}
              clearable
            />
          </SimpleGrid>
          <Group>
            <Button type="submit" variant={primary ? 'filled' : 'default'} loading={upload.isPending}>
              Preview
            </Button>
          </Group>
        </Stack>
      </form>
    </SectionCard>
  )
}

function ImportPreview({ imp }: { imp: PortfolioImport }) {
  const s = imp.summary
  const preview = imp.status === 'preview'
  return (
    <>
      <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing={{ base: 'md', sm: 'lg' }}>
        <StatCard
          label="Ready"
          value={s.valid}
          hint={`${plural(s.new_properties, 'new property', 'new properties')}, ${plural(s.new_units, 'new unit')}, ${plural(s.new_tenants, 'new tenant')}`}
        />
        <StatCard label="With errors" value={s.invalid} tone={s.invalid > 0 ? 'debit' : 'default'} hint="Fix these in the spreadsheet" />
        <StatCard label="Opening balances" value={<Money value={s.opening_balance} kind="balance" />} hint="Brought forward on the first invoice" />
        <StatCard label="Deposits held" value={<Money value={s.deposit_held} />} hint="Already paid: not billed again" />
      </SimpleGrid>
      {preview && s.invalid > 0 && (
        <Alert color="red" variant="light" title={`${plural(s.invalid, 'row')} with errors`}>
          Fix them in your spreadsheet and upload it again. Nothing is imported until every row is valid.
        </Alert>
      )}
      {imp.status === 'committed' && (
        <Alert color="green" variant="light" title="Import complete">
          {plural(s.valid, 'tenancy', 'tenancies')} imported. They are billed from the next billing run, with the opening balance brought forward.
        </Alert>
      )}
      {imp.status === 'rolled_back' && (
        <Alert color="gray" variant="light" title="Rolled back">
          Everything this import created was removed{imp.rolled_back_at ? ` on ${formatDate(imp.rolled_back_at)}` : ''}.
        </Alert>
      )}
      <SectionCard flush title="Rows" description={`${plural(s.rows, 'row')} read from ${imp.filename}, in file order.`}>
        <DataTable caption="Import rows" minWidth={980} rows={imp.rows} rowKey={(r) => r.line} columns={rowColumns} />
      </SectionCard>
    </>
  )
}

function PastImports({ onOpen }: { onOpen: (id: number) => void }) {
  const qc = useQueryClient()
  const { data, isLoading } = useQuery({ queryKey: ['imports'], queryFn: () => api<PortfolioImportItem[]>('/imports') })
  const rollback = useMutation({
    mutationFn: (id: number) => api<PortfolioImport>(`/imports/${id}/rollback`, { method: 'POST' }),
    onSuccess: (imp) => {
      qc.setQueryData(['import', imp.id], imp)
      invalidateImportData(qc)
      notifyOk(`Import of ${imp.filename} rolled back`)
    },
    onError: (err) => {
      void qc.invalidateQueries({ queryKey: ['imports'] })
      notifyError(err)
    },
  })
  const confirmRollback = (i: PortfolioImportItem) =>
    modals.openConfirmModal({
      title: 'Roll back this import?',
      children: (
        <Text size="sm">
          This deletes the {plural(i.summary.valid, 'tenancy', 'tenancies')} imported from {i.filename}, with the tenants, units, properties, meter readings,
          opening balances and deposits held that the import created. Records that existed before the import stay.
        </Text>
      ),
      labels: { confirm: 'Roll back', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => rollback.mutate(i.id),
    })

  const columns: DataColumn<PortfolioImportItem>[] = [
    { key: 'file', label: 'File', render: (i) => <RowKey>{i.filename}</RowKey> },
    { key: 'status', label: 'Status', render: (i) => <StatusBadge status={i.status} /> },
    {
      key: 'uploaded',
      label: 'Uploaded',
      render: (i) => (
        <Stack gap={0}>
          <span>{formatDate(i.created_at)}</span>
          {i.uploaded_by_name && <Hint>{i.uploaded_by_name}</Hint>}
        </Stack>
      ),
    },
    { key: 'rows', label: 'Tenancies', numeric: true, render: (i) => i.summary.valid },
    { key: 'opening', label: 'Opening balances', numeric: true, hideOnMobile: true, render: (i) => <Money value={i.summary.opening_balance} kind="balance" /> },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      render: (i) => (
        <Group gap="xs" justify="flex-end" wrap="nowrap">
          <Button variant="default" size="xs" onClick={() => onOpen(i.id)}>
            {i.status === 'preview' ? 'Review' : 'View'}
          </Button>
          {i.status === 'committed' && (
            <Stack gap={2} align="flex-end">
              <Button
                variant="default"
                size="xs"
                disabled={i.rollback_blocked !== null}
                loading={rollback.isPending && rollback.variables === i.id}
                onClick={() => confirmRollback(i)}
              >
                Roll back
              </Button>
              {i.rollback_blocked && <Hint>Billing or tenancy records exist</Hint>}
            </Stack>
          )}
        </Group>
      ),
    },
  ]
  return (
    <SectionCard flush title="Past imports" description="A committed import can be rolled back until its tenancies have invoices, payments, move-out charges or an agreement.">
      {isLoading ? (
        <TableSkeleton cols={5} />
      ) : !data?.length ? (
        <EmptyState title="No imports yet" description="Upload your spreadsheet above to bring in your current tenants." />
      ) : (
        <DataTable caption="Past imports" minWidth={760} rows={data} rowKey={(i) => i.id} columns={columns} />
      )}
    </SectionCard>
  )
}

export function ImportPage() {
  const { me } = useAuth()
  const qc = useQueryClient()
  const isAdmin = me?.companies.find((c) => c.id === me.active_company_id)?.role === 'company_admin'
  const [currentId, setCurrentId] = useState<number | null>(null)
  const { data: imp } = useQuery({
    queryKey: ['import', currentId],
    queryFn: () => api<PortfolioImport>(`/imports/${currentId}`),
    enabled: isAdmin && currentId !== null,
  })
  const commit = useMutation({
    mutationFn: (id: number) => api<PortfolioImport>(`/imports/${id}/commit`, { method: 'POST' }),
    onSuccess: (next) => {
      qc.setQueryData(['import', next.id], next)
      invalidateImportData(qc)
      notifyOk(`Imported ${plural(next.summary.valid, 'tenancy', 'tenancies')}`)
    },
    onError: (err) => {
      // The data changed since the preview (or someone committed it): show the rows as they are now.
      if (err instanceof ApiError && ['import_invalid', 'import_not_preview'].includes(err.code)) {
        void qc.invalidateQueries({ queryKey: ['import', currentId] })
        void qc.invalidateQueries({ queryKey: ['imports'] })
      }
      notifyError(err)
    },
  })

  const title = 'Import portfolio'
  const description = 'Bring your current properties, units and tenants into TenMS from a spreadsheet.'
  if (!isAdmin)
    return (
      <>
        <PageHeader title={title} description={description} />
        <Alert color="gray" variant="light">
          Only company admins can import a portfolio.
        </Alert>
      </>
    )

  const preview = imp?.status === 'preview' ? imp : null
  const canCommit = !!preview && preview.summary.invalid === 0 && preview.summary.valid > 0
  const confirmCommit = (p: PortfolioImport) => {
    const s = p.summary
    modals.openConfirmModal({
      title: `Import ${plural(s.valid, 'tenancy', 'tenancies')}?`,
      children: (
        <Stack gap="xs">
          <Text size="sm">
            Creates {plural(s.new_properties, 'property', 'properties')}, {plural(s.new_units, 'unit')} and {plural(s.new_tenants, 'tenant')}, and posts opening
            balances of <Money value={s.opening_balance} kind="balance" /> and deposits held of <Money value={s.deposit_held} />.
          </Text>
          <Text size="sm">
            No invoices are created: these tenancies are billed from the next billing run. You can roll the import back until they have invoices, payments, move-out charges or an agreement.
          </Text>
        </Stack>
      ),
      labels: { confirm: 'Import', cancel: 'Cancel' },
      onConfirm: () => commit.mutate(p.id),
    })
  }

  return (
    <>
      <PageHeader
        title={title}
        description={description}
        actions={
          preview && (
            <Button leftSection={<IconFileImport size={16} stroke={2} />} disabled={!canCommit} loading={commit.isPending} onClick={() => confirmCommit(preview)}>
              Commit import
            </Button>
          )
        }
      />
      <Stack gap="lg">
        <UploadCard
          primary={!preview}
          onUploaded={(next) => {
            qc.setQueryData(['import', next.id], next)
            void qc.invalidateQueries({ queryKey: ['imports'] })
            setCurrentId(next.id)
          }}
        />
        {imp && <ImportPreview imp={imp} />}
        <PastImports onOpen={setCurrentId} />
      </Stack>
    </>
  )
}
