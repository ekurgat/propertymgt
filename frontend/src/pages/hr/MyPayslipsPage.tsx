import { Alert, Button } from '@mantine/core'
import { IconFileText } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import type { MyPayslip } from '../../api/types'
import { DataTable, EmptyState, Money, PageHeader, SectionCard, TableSkeleton, type DataColumn } from '../../ui'
import { PdfPreviewModal } from '../../ui/PdfPreviewModal'
import { kindLabel, monthLabel } from '../payroll/payrollQueries'
import { myPayslipsQuery } from './hrQueries'

const periodOf = (p: MyPayslip) => monthLabel(p.year, p.month)

/** The signed-in user's own payslips, when HR has linked their login to an employee. */
export function MyPayslipsPage() {
  const { data, isLoading, isError } = useQuery(myPayslipsQuery())
  const [open, setOpen] = useState<MyPayslip | null>(null)
  const columns: DataColumn<MyPayslip>[] = [
    { key: 'period', label: 'Month', render: (p) => periodOf(p) },
    { key: 'kind', label: 'Payroll', render: (p) => (p.kind === 'supplementary' ? `${kindLabel(p.kind)} ${p.sequence}` : kindLabel(p.kind)) },
    { key: 'gross', label: 'Gross', numeric: true, render: (p) => <Money value={p.gross} /> },
    { key: 'net', label: 'Net pay', numeric: true, render: (p) => <Money value={p.net} /> },
    {
      key: 'view',
      label: 'Payslip',
      render: (p) => (
        <Button size="compact-xs" variant="subtle" leftSection={<IconFileText size={14} stroke={2} />} onClick={() => setOpen(p)} aria-label={`View payslip for ${periodOf(p)}`}>
          View
        </Button>
      ),
    },
  ]
  return (
    <div className="tenms-dense">
      <PageHeader title="My payslips" description="Your payslips from approved payrolls." />
      {isError ? (
        <Alert color="red" variant="light">
          Could not load your payslips.
        </Alert>
      ) : (
        <SectionCard flush title="Payslips">
          {isLoading ? (
            <TableSkeleton cols={5} />
          ) : !data || data.length === 0 ? (
            <EmptyState title="No payslips yet" description="They appear here once a payroll that includes you is approved. If you expected some, ask HR to link your login to your employee record." />
          ) : (
            <DataTable caption="My payslips" minWidth={520} rows={data} rowKey={(p) => p.line_id} columns={columns} />
          )}
        </SectionCard>
      )}
      {open && (
        <PdfPreviewModal opened onClose={() => setOpen(null)} title={`Payslip: ${periodOf(open)}`} path={`/my/payslips/${open.line_id}`} filename={`Payslip-${open.year}-${String(open.month).padStart(2, '0')}.pdf`} />
      )}
    </div>
  )
}
