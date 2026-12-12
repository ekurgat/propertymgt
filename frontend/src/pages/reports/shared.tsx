import { Alert, Button, TextInput } from '@mantine/core'
import { IconDownload, IconSearch } from '@tabler/icons-react'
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

/** The small search box in a report's filter bar. It narrows the table on screen only. */
export function TableSearch({ value, onChange, label, placeholder }: { value: string; onChange: (v: string) => void; label: string; placeholder: string }) {
  return (
    <TextInput
      size="xs"
      aria-label={label}
      placeholder={placeholder}
      leftSection={<IconSearch size={14} stroke={1.75} />}
      value={value}
      onChange={(e) => onChange(e.currentTarget.value)}
      w={{ base: '100%', xs: 240 }}
    />
  )
}
