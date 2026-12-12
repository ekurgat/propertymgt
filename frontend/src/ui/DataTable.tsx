import { Box, Button, Group, Menu, Pagination, Skeleton, Table, Text, VisuallyHidden, type TableTdProps, type TableThProps } from '@mantine/core'
import { IconChevronDown, IconDownload, IconFileSpreadsheet, IconFileTypeCsv, IconFileTypePdf } from '@tabler/icons-react'
import { useCallback, useRef, useState, type Key, type ReactNode } from 'react'
import { flushSync } from 'react-dom'
import { Link } from 'react-router-dom'
import { apiBlobPost } from '../api/client'
import { notifyError } from '../lib'
import { BareMoneyContext } from './bareMoney'
import { PdfPreviewModal } from './PdfPreviewModal'
import { downloadBlob, exportFileName, readTable, toCsv, type ExportFormat, type TableData } from './tableExport'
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
  /** Keep every cell on one line; a table wider than its card then scrolls sideways instead of wrapping. Default true; turn off for tables of long free text. */
  nowrap?: boolean
  /** Number the rows 1, 2, 3… in a leading "#" column, counting on across pages. Default true. */
  numbered?: boolean
  /** Offer Download (CSV, Excel, PDF) of every row, not only the page shown. Default: paged lists that have a caption. */
  exportable?: boolean
  /** Title of a download and the start of its file name. Default: the caption. */
  exportTitle?: string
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
  const count = `Showing ${first}–${last} of ${rows.length}`
  const pagination =
    pages > 1 ? (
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
    ) : null
  return { visible, pagination, count, offset: pageSize > 0 ? (current - 1) * pageSize : 0 }
}

const FORMATS: { format: ExportFormat; label: string; icon: typeof IconDownload }[] = [
  { format: 'csv', label: 'CSV', icon: IconFileTypeCsv },
  { format: 'xlsx', label: 'Excel', icon: IconFileSpreadsheet },
  { format: 'pdf', label: 'PDF', icon: IconFileTypePdf },
]

/** The Download control at the top right of a list: CSV, Excel or PDF of every row. */
function DownloadMenu({ caption, total, busy, onPick }: { caption: string; total: number; busy: boolean; onPick: (format: ExportFormat) => void }) {
  return (
    <Menu position="bottom-end" width={180} offset={6}>
      <Menu.Target>
        <Button
          className="tenms-download"
          variant="default"
          size="xs"
          loading={busy}
          leftSection={<IconDownload size={14} stroke={2} aria-hidden />}
          rightSection={<IconChevronDown className="tenms-download-chevron" size={13} stroke={2} aria-hidden />}
          aria-label={`Download ${caption}`}
        >
          Download
        </Button>
      </Menu.Target>
      <Menu.Dropdown>
        <Menu.Label>
          All {total} {total === 1 ? 'record' : 'records'}
        </Menu.Label>
        {FORMATS.map(({ format, label, icon: Icon }) => (
          <Menu.Item key={format} className="tenms-download-item" leftSection={<Icon size={17} stroke={1.6} aria-hidden />} onClick={() => onPick(format)}>
            {label}
          </Menu.Item>
        ))}
      </Menu.Dropdown>
    </Menu>
  )
}

/**
 * Standard list: a table from `sm` up (sticky header, hairline rows, tabular figures; it scrolls
 * sideways below minWidth), and below `sm` a stack of row blocks: the first column as the
 * row's run-in key, then label: value pairs, then the unlabelled action cells.
 * Put it in <SectionCard flush>. The first column should hold the row's identity (RowKey).
 */
export function DataTable<T>({
  columns,
  rows: allRows,
  rowKey,
  caption,
  minWidth = 640,
  maxHeight,
  layout = 'auto',
  rowTint,
  pageSize = PAGE_SIZE,
  numbered = true,
  nowrap = true,
  exportable,
  exportTitle,
}: DataTableProps<T>) {
  const phone = useIsPhone()
  const { visible: rows, pagination, count, offset } = usePaged(allRows, pageSize, caption)
  const stacked = layout === 'stacked' || (layout === 'auto' && phone)

  // Downloads: every row is rendered once into a hidden table and read back as text, so a
  // file shows exactly what the cells show (formatted money, names, statuses), minus actions.
  const title = exportTitle ?? caption ?? 'Table'
  const canExport = (exportable ?? (pageSize > 0 && Boolean(caption))) && allRows.length > 0
  const exportColumns = columns.filter((c) => !c.mobileOnly && !c.hideLabel)
  const hidden = useRef<HTMLTableElement>(null)
  const [reading, setReading] = useState(false)
  const [busy, setBusy] = useState(false)
  const [pdf, setPdf] = useState<{ data: TableData; n: number } | null>(null)
  const pdfData = pdf?.data
  const loadPdf = useCallback(() => apiBlobPost('/exports/table', { format: 'pdf', title, ...pdfData }), [title, pdfData])
  const download = (format: ExportFormat) => {
    flushSync(() => setReading(true))
    const data = hidden.current ? readTable(hidden.current) : null
    setReading(false)
    if (!data) return
    if (format === 'csv') return downloadBlob(new Blob([toCsv(data)], { type: 'text/csv;charset=utf-8' }), exportFileName(title, 'csv'))
    if (format === 'pdf') return setPdf((p) => ({ data, n: (p?.n ?? 0) + 1 }))
    setBusy(true)
    apiBlobPost('/exports/table', { format, title, ...data })
      .then(({ blob, filename }) => downloadBlob(blob, filename ?? exportFileName(title, 'xlsx')))
      .catch(notifyError)
      .finally(() => setBusy(false))
  }
  // Download sits at the top right of the table; the count and pager stay underneath.
  const tools = canExport ? (
    <Group className="tenms-table-tools" justify="space-between" gap="xs" wrap="nowrap">
      <Text size="xs" c="dimmed" className="tenms-num">
        {allRows.length} {allRows.length === 1 ? 'record' : 'records'}
      </Text>
      <DownloadMenu caption={title} total={allRows.length} busy={busy} onPick={download} />
    </Group>
  ) : null
  const pager = pagination ? (
    <Group className="tenms-pager" justify="space-between" gap="xs" wrap="wrap">
      <Text size="xs" c="dimmed">
        {count}
      </Text>
      {pagination}
    </Group>
  ) : null
  const extras = (
    <>
      {reading && (
        <BareMoneyContext.Provider value>
        <table ref={hidden} hidden>
          <thead>
            <tr>
              {numbered && <th data-numeric>#</th>}
              {exportColumns.map((c) => (
                <th key={c.key} data-numeric={c.numeric || undefined}>
                  {c.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {allRows.map((row, i) => (
              <tr key={rowKey(row)}>
                {numbered && <td>{i + 1}</td>}
                {exportColumns.map((c) => (
                  <td key={c.key}>{c.render(row)}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
        </BareMoneyContext.Provider>
      )}
      {pdf && <PdfPreviewModal opened onClose={() => setPdf(null)} title={title} path={`table-export:${title}:${pdf.n}`} load={loadPdf} />}
    </>
  )

  if (stacked) {
    const [lead, ...rest] = columns.filter((c) => !c.hideOnMobile)
    const pairs = rest.filter((c) => !c.hideLabel)
    const tail = rest.filter((c) => c.hideLabel)
    return (
      <>
      {tools}
      <Box component="ul" className="tenms-stack" aria-label={caption}>
        {rows.map((row, i) => (
          <li key={rowKey(row)} className="tenms-stack-row" data-tint={rowTint?.(row)}>
            {lead && (
              <div className="tenms-stack-lead">
                {numbered && <span className="tenms-rownum">{offset + i + 1}.</span>}
                {lead.render(row)}
              </div>
            )}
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
      {extras}
      </>
    )
  }

  const tableColumns = columns.filter((c) => !c.mobileOnly)
  return (
    <BareMoneyContext.Provider value>
    {tools}
    <Table.ScrollContainer minWidth={minWidth} maxHeight={maxHeight} type="native" className="tenms-scroll">
      <Table stickyHeader data-nowrap={nowrap || undefined}>
        {caption && (
          <caption>
            <VisuallyHidden>{caption}</VisuallyHidden>
          </caption>
        )}
        <Table.Thead>
          <Table.Tr>
            {numbered && (
              <Table.Th w={44} className="tenms-rownum">
                #
              </Table.Th>
            )}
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
          {rows.map((row, i) => (
            <Table.Tr key={rowKey(row)} data-tint={rowTint?.(row)}>
              {numbered && <Table.Td className="tenms-rownum">{offset + i + 1}</Table.Td>}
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
    {extras}
    </BareMoneyContext.Provider>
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
