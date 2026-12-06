import { todayISO } from '../dates'

/** `path` with `format=pdf` added to its query string. */
export function pdfPath(path: string): string {
  return `${path}${path.includes('?') ? '&' : '?'}format=pdf`
}

/** "Rent roll" -> "rent-roll-2026-12-06.pdf": used when the server sends no filename. */
export function fallbackPdfName(title: string): string {
  const slug = title
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-|-$/g, '')
  return `${slug || 'report'}-${todayISO()}.pdf`
}
