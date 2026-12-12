import { todayISO } from '../dates'

/** A table as plain text: what the Download menu sends to a file. */
export interface TableData {
  columns: { label: string; numeric: boolean }[]
  rows: string[][]
}

export type ExportFormat = 'csv' | 'xlsx' | 'pdf'

/** Text of a node, with a space wherever a stacked (non-inline) element starts or ends, so a name and the phone number under it stay apart. */
function visibleText(node: Node): string {
  if (node.nodeType === Node.TEXT_NODE) return node.textContent ?? ''
  if (!(node instanceof Element) || node.classList.contains('mantine-VisuallyHidden-root')) return ''
  const inner = [...node.childNodes].map(visibleText).join('')
  if (node.tagName === 'BR') return ' '
  return getComputedStyle(node).display.startsWith('inline') ? inner : ` ${inner} `
}

/** The text a person reads in a cell: no screen-reader-only text, a form control's value when it has no text, '' for a dash. */
export function cellText(cell: Element): string {
  let text = [...cell.childNodes].map(visibleText).join('').replace(/\s+/g, ' ').trim()
  if (!text) {
    const input = cell.querySelector<HTMLInputElement>('input:not([type="hidden"])')
    text = input?.value.trim() ?? ''
  }
  return text === '—' ? '' : text
}

/** Reads a rendered <table>: header labels (data-numeric marks figure columns) and every body row. */
export function readTable(table: HTMLTableElement): TableData {
  const columns = [...table.querySelectorAll('thead th')].map((th) => ({ label: cellText(th), numeric: th.hasAttribute('data-numeric') }))
  const rows = [...table.querySelectorAll('tbody tr')].map((tr) => [...tr.querySelectorAll('td')].map(cellText))
  return { columns, rows }
}

/** One CSV field. Text that a spreadsheet would run as a formula (=, +, @, or - before a non-digit) is prefixed with an apostrophe. */
function csvField(value: string): string {
  const safe = /^[=+@]|^-(?![\d.,])/.test(value) ? `'${value}` : value
  return /[",\r\n]/.test(safe) ? `"${safe.replace(/"/g, '""')}"` : safe
}

/** RFC 4180 CSV with a UTF-8 byte-order mark, so Excel reads names and the dash correctly. */
export function toCsv(data: TableData): string {
  const lines = [data.columns.map((c) => c.label), ...data.rows].map((row) => row.map(csvField).join(','))
  return `﻿${lines.join('\r\n')}\r\n`
}

/** "Tenants" -> "tenants-2026-12-12.csv". */
export function exportFileName(title: string, ext: string): string {
  const slug = title
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
  return `${slug || 'table'}-${todayISO()}.${ext}`
}

/** Hands a file to the browser's download. */
export function downloadBlob(blob: Blob, name: string): void {
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = name
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}
