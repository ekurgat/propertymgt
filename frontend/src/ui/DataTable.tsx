import { Box, Group, Pagination, Skeleton, Table, Text, VisuallyHidden, type TableTdProps, type TableThProps } from '@mantine/core'
import { useState, type Key, type ReactNode } from 'react'
import { Link } from 'react-router-dom'
import { useIsPhone } from './useIsPhone'

export interface DataColumn<T> {
  /** Stable id for React keys. */
  key: string
  /** Header text; on phones it is the label of the label: value pair. */
  label: string
  render: (row: T) => ReactNode
  /** Money, counts, readings: right-aligned, tabular. */
  numeric?: boolean
  /** Leave the column out of the stacked phone layout. */
  hideOnMobile?: boolean
  /** Only in the stacked phone layout (e.g. one signed amount replacing separate debit/credit columns). */
  mobileOnly?: boolean
  /** Visually hide the header (row actions). On phones the cell renders unlabelled at the foot of the row block. */
  hideLabel?: boolean
  /** Column width on the table layout. */
  width?: number | string
}

export interface DataTableProps<T> {
  columns: DataColumn<T>[]
  rows: T[]
  rowKey: (row: T) => Key
  /** Accessible name for the table (visually hidden) and the phone list. */
  caption?: string
  /** Below this width the table scrolls sideways inside its panel instead of squeezing. */
  minWidth?: number
  /** Cap the height and keep the header row stuck while rows scroll. */
  maxHeight?: number
  /** Force a layout. Default: stacked below the `sm` breakpoint, table from `sm` up. */
  layout?: 'auto' | 'table' | 'stacked'
  /** A state tint for a row (e.g. orange for an unmatched payment); undefined leaves it plain. */
  rowTint?: (row: T) => 'orange' | undefined
  /** Rows per page; a pager appears below when there are more. 0 shows every row (invoice lines, previews). */
  pageSize?: number
}

/** Default rows per page for every list. */
export const PAGE_SIZE = 10

/** Page slice plus the pager under a list. Clamps the page when filtering shrinks the rows. */
function usePaged<T>(rows: T[], pageSize: number, caption?: string) {
  const [page, setPage] = useState(1)
  const pages = pageSize > 0 ? Math.max(1, Math.ceil(rows.length / pageSize)) : 1
  const current = Math.min(page, pages)
  const visible = pageSize > 0 ? rows.slice((current - 1) * pageSize, current * pageSize) : rows
  const first = (current - 1) * pageSize + 1
  const last = first + visible.length - 1
  const pager =
    pages > 1 ? (
      <Group className="tenms-pager" justify="space-between" gap="xs" wrap="wrap">
        <Text size="xs" c="dimmed">
          Showing {first}–{last} of {rows.length}
        </Text>
        <Pagination
          size="sm"
          radius="md"
          total={pages}
          value={current}
          onChange={setPage}
          siblings={1}
          boundaries={1}
          getControlProps={(control) => ({ 'aria-label': `${control === 'previous' ? 'Previous' : 'Next'} page${caption ? ` of ${caption}` : ''}` })}
          getItemProps={(n) => ({ 'aria-label': `Page ${n}` })}
        />
      </Group>
    ) : null
  return { visible, pager }
}

/**
 * Standard list: a table from `sm` up (sticky header, hairline rows, tabular figures; it scrolls
 * sideways below minWidth), and below `sm` a stack of row blocks: the first column as the
 * row's run-in key, then label: value pairs, then the unlabelled action cells.
 * Put it in <SectionCard flush>. The first column should hold the row's identity (RowKey).
 */
export function DataTable<T>({ columns, rows: allRows, rowKey, caption, minWidth = 640, maxHeight, layout = 'auto', rowTint, pageSize = PAGE_SIZE }: DataTableProps<T>) {
  const phone = useIsPhone()
  const { visible: rows, pager } = usePaged(allRows, pageSize, caption)
  const stacked = layout === 'stacked' || (layout === 'auto' && phone)

  if (stacked) {
    const [lead, ...rest] = columns.filter((c) => !c.hideOnMobile)
    const pairs = rest.filter((c) => !c.hideLabel)
    const tail = rest.filter((c) => c.hideLabel)
    return (
      <>
      <Box component="ul" className="tenms-stack" aria-label={caption}>
        {rows.map((row) => (
          <li key={rowKey(row)} className="tenms-stack-row" data-tint={rowTint?.(row)}>
            {lead && <div className="tenms-stack-lead">{lead.render(row)}</div>}
            {pairs.length > 0 && (
              <dl className="tenms-stack-pairs">
                {pairs.map((c) => (
                  <div key={c.key} className="tenms-stack-pair">
                    <dt>{c.label}</dt>
                    <dd className={c.numeric ? 'tenms-num' : undefined}>{c.render(row)}</dd>
                  </div>
                ))}
              </dl>
            )}
            {tail.length > 0 && (
              <div className="tenms-stack-actions">
                {tail.map((c) => (
                  <div key={c.key}>{c.render(row)}</div>
                ))}
              </div>
            )}
          </li>
        ))}
      </Box>
      {pager}
      </>
    )
  }

  const tableColumns = columns.filter((c) => !c.mobileOnly)
  return (
    <>
    <Table.ScrollContainer minWidth={minWidth} maxHeight={maxHeight} type="native" className="tenms-scroll">
      <Table stickyHeader>
        {caption && (
          <caption>
            <VisuallyHidden>{caption}</VisuallyHidden>
          </caption>
        )}
        <Table.Thead>
          <Table.Tr>
            {tableColumns.map((c) => {
              const label = c.hideLabel ? <VisuallyHidden>{c.label}</VisuallyHidden> : c.label
              return c.numeric ? (
                <NumTh key={c.key} w={c.width}>
                  {label}
                </NumTh>
              ) : (
                <Table.Th key={c.key} w={c.width}>
                  {label}
                </Table.Th>
              )
            })}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((row) => (
            <Table.Tr key={rowKey(row)} data-tint={rowTint?.(row)}>
              {tableColumns.map((c) =>
                c.numeric ? (
                  <NumTd key={c.key}>{c.render(row)}</NumTd>
                ) : (
                  <Table.Td key={c.key} ta={c.hideLabel ? 'right' : undefined}>
                    {c.render(row)}
                  </Table.Td>
                ),
              )}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Table.ScrollContainer>
    {pager}
    </>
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

/** A dimmed em dash for an empty cell. */
export function Dash() {
  return (
    <Text span c="dimmed" inherit>
      —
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
