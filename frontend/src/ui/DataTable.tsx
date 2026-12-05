import { Skeleton, Table, Text, VisuallyHidden, type TableTdProps, type TableThProps } from '@mantine/core'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

export interface DataTableProps {
  /** Below this width the table scrolls sideways inside its panel instead of squeezing. */
  minWidth?: number
  /** Cap the height and keep the header row stuck while rows scroll. */
  maxHeight?: number
  /** Accessible table name for screen readers (visually hidden). */
  caption?: string
  children: ReactNode
}

/**
 * Standard list table: sticky header, hairline rows, tabular figures.
 * Below minWidth it scrolls sideways with edge shadows and, on phones, a sticky first column.
 * Put it in <SectionCard flush>. Numeric columns use NumTh/NumTd; the row's identity uses RowKey.
 */
export function DataTable({ minWidth = 640, maxHeight, caption, children }: DataTableProps) {
  return (
    <Table.ScrollContainer minWidth={minWidth} maxHeight={maxHeight} type="native" className="tenms-scroll">
      <Table stickyHeader>
        {caption && (
          <caption>
            <VisuallyHidden>{caption}</VisuallyHidden>
          </caption>
        )}
        {children}
      </Table>
    </Table.ScrollContainer>
  )
}

/** Right-aligned header cell for a numeric column. */
export function NumTh(props: TableThProps) {
  return <Table.Th {...props} className="tenms-num" />
}

/** Right-aligned, tabular cell for money, counts and readings. */
export function NumTd(props: TableTdProps) {
  return <Table.Td {...props} className="tenms-num" />
}

/** A row's identity in the condensed run-in voice: unit label, invoice no., account no. Links when `to` is set. */
export function RowKey({ children, to }: { children: ReactNode; to?: string }) {
  if (to) {
    return (
      <Link to={to} className="tenms-rowkey">
        {children}
      </Link>
    )
  }
  return (
    <Text span className="tenms-rowkey">
      {children}
    </Text>
  )
}

/** Loading placeholder rows shaped like the table that will replace them. */
export function TableSkeleton({ rows = 4, cols = 4 }: { rows?: number; cols?: number }) {
  return (
    <Table>
      <Table.Tbody>
        {Array.from({ length: rows }, (_, r) => (
          <Table.Tr key={r}>
            {Array.from({ length: cols }, (_, c) => (
              <Table.Td key={c}>
                <Skeleton height={12} width={c === 0 ? '60%' : '40%'} radius="sm" />
              </Table.Td>
            ))}
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  )
}
