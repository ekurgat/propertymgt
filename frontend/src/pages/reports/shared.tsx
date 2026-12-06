import { Alert, Button } from '@mantine/core'
import { IconDownload } from '@tabler/icons-react'
import type { ReactNode } from 'react'
import { PdfPreviewButton, TableSkeleton } from '../../ui'
import { withFormat } from './paths'

/** A plain link: the session cookie is same-origin, so the browser downloads the CSV itself. */
export function CsvLink({ path }: { path: string }) {
  return (
    <Button component="a" href={`/api${withFormat(path, 'csv')}`} download variant="default" size="xs" leftSection={<IconDownload size={14} stroke={2} />}>
      Download CSV
    </Button>
  )
}

/** Report card actions: Download CSV (when the report offers it) and Preview PDF, both with the current filters. */
export function ReportActions({ path, title, csv = true }: { path: string; title: string; csv?: boolean }) {
  return (
    <>
      {csv && <CsvLink path={path} />}
      <PdfPreviewButton path={path} title={title} />
    </>
  )
}

/** Loading, error and empty handling for a report table. */
export function ReportBody<T>({ query, cols, empty, children }: { query: { data?: T[]; isLoading: boolean; isError: boolean }; cols: number; empty: ReactNode; children: (rows: T[]) => ReactNode }) {
  if (query.isLoading) return <TableSkeleton cols={cols} />
  if (query.isError)
    return (
      <Alert color="red" variant="light" m="md">
        Could not load the report.
      </Alert>
    )
  if (!query.data?.length) return <>{empty}</>
  return <>{children(query.data)}</>
}
