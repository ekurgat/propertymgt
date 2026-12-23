import { ActionIcon, Alert, Button, Group, Select, Stack, Tooltip } from '@mantine/core'
import { IconDownload, IconFileTypePdf, IconMail, IconReceiptTax } from '@tabler/icons-react'
import { useMutation, useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { api } from '../../api/client'
import type { P9EmailOut } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, Money, SectionCard, TableSkeleton, type DataColumn } from '../../ui'
import { confirmAction } from '../../ui/confirm'
import { friendlyError } from '../auth/errors'
import { runsQuery } from './payrollQueries'
import { defaultP9Year, downloadP9, p9Query, p9Years, type P9Row } from './returns'

export function P9Tab() {
  const runs = useQuery(runsQuery())
  const { can } = usePermissions()
  const years = useMemo(() => p9Years(runs.data ?? []), [runs.data])
  const [picked, setPicked] = useState<string | null>(null)
  const fallback = defaultP9Year(runs.data ?? [], new Date().getFullYear())
  const year = picked ? Number(picked) : fallback
  const list = useQuery({ ...p9Query(year ?? 0), enabled: year !== null })
  const [error, setError] = useState<string | null>(null)

  const email = useMutation({
    mutationFn: () => api<P9EmailOut>(`/payroll/p9/email?year=${year}&resend=false`, { method: 'POST' }),
    onSuccess: (r) => {
      const names = r.no_email.slice(0, 10).map((e) => e.name).join(', ')
      const more = r.no_email.length > 10 ? ` and ${r.no_email.length - 10} more` : ''
      const who = r.no_email.length > 0 ? `: ${names}${more}` : ''
      notifyOk(`Queued ${r.queued}, skipped ${r.skipped} already sent, ${r.skipped_no_email} without an email address${who}`)
    },
    onError: (e) => setError(friendlyError(e)),
  })

  const download = async (what: P9Row | 'all') => {
    try {
      setError(null)
      await downloadP9(year as number, what)
    } catch (e) {
      setError(friendlyError(e))
    }
  }

  if (runs.isLoading) return <TableSkeleton cols={6} />
  if (runs.isError)
    return (
      <Alert color="red" variant="light">
        Could not load payroll runs.
      </Alert>
    )
  if (year === null)
    return (
      <SectionCard flush>
        <EmptyState icon={<IconReceiptTax size={20} stroke={1.75} />} title="Approve a payroll to see P9 cards" description="P9 cards are prepared from approved payroll runs." />
      </SectionCard>
    )

  const rows = list.data ?? []
  const columns: DataColumn<P9Row>[] = [
    { key: 'number', label: 'Employee no.', render: (r) => r.number ?? <Dash /> },
    { key: 'name', label: 'Name', render: (r) => r.name },
    { key: 'gross', label: 'Gross', numeric: true, render: (r) => <Money value={r.gross} /> },
    { key: 'chargeable', label: 'Chargeable pay', numeric: true, render: (r) => <Money value={r.chargeable} /> },
    { key: 'paye', label: 'PAYE', numeric: true, render: (r) => <Money value={r.paye} /> },
    {
      key: 'download',
      label: '',
      render: (r) => (
        <Tooltip label="Download P9">
          <ActionIcon variant="default" aria-label={`Download P9 for ${r.name}`} onClick={() => void download(r)}>
            <IconDownload size={16} stroke={1.75} />
          </ActionIcon>
        </Tooltip>
      ),
    },
  ]

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-end">
        <Select
          label="Year"
          allowDeselect={false}
          data={years.map(String)}
          value={String(year)}
          onChange={(v) => {
            setError(null)
            setPicked(v)
          }}
          w={140}
        />
        {rows.length > 0 && (
          <Group gap="xs">
            <Button variant="default" leftSection={<IconFileTypePdf size={16} stroke={1.75} />} onClick={() => void download('all')}>
              Download all
            </Button>
            {can('payroll.approve') && (
              <Button
                variant="default"
                leftSection={<IconMail size={16} stroke={1.75} />}
                loading={email.isPending}
                onClick={() =>
                  confirmAction({
                    title: 'Email P9s?',
                    message: `Each employee with an email address receives their ${year} P9 as a PDF. Employees already emailed for ${year} are skipped.`,
                    confirm: 'Send P9s',
                    onConfirm: () => {
                      setError(null)
                      email.mutate()
                    },
                  })
                }
              >
                Email P9s
              </Button>
            )}
          </Group>
        )}
      </Group>
      {error && (
        <Alert color="red" variant="light">
          {error}
        </Alert>
      )}
      {list.isError && (
        <Alert color="red" variant="light">
          {friendlyError(list.error)}
        </Alert>
      )}
      {list.isLoading && <TableSkeleton cols={6} />}
      {list.data &&
        (rows.length === 0 ? (
          <SectionCard flush>
            <EmptyState icon={<IconReceiptTax size={20} stroke={1.75} />} title="No P9 cards for this year" description="No one was paid in an approved payroll in this year." />
          </SectionCard>
        ) : (
          <SectionCard flush>
            <DataTable caption="P9 tax deduction cards" minWidth={640} rows={rows} rowKey={(r) => r.employee_id} columns={columns} />
          </SectionCard>
        ))}
    </Stack>
  )
}
