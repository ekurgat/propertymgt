import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ApiError, apiBlob } from '../api/client'
import { renderPage } from '../test/render'
import { fallbackPdfName, pdfPath } from './pdf'
import { PdfPreviewButton, PdfPreviewModal } from './PdfPreviewModal'

vi.mock('../api/client', async (orig) => ({ ...(await orig<typeof import('../api/client')>()), apiBlob: vi.fn() }))

const mockedBlob = vi.mocked(apiBlob)
const createObjectURL = vi.fn(() => 'blob:http://localhost/pdf-1')
const revokeObjectURL = vi.fn()

beforeEach(() => {
  mockedBlob.mockReset()
  createObjectURL.mockClear()
  revokeObjectURL.mockClear()
  vi.stubGlobal('URL', Object.assign(URL, { createObjectURL, revokeObjectURL }))
})
afterEach(() => vi.unstubAllGlobals())

const pdf = () => new Blob(['%PDF-1.4'], { type: 'application/pdf' })

describe('pdf helpers', () => {
  it('adds format=pdf to a path with or without a query', () => {
    expect(pdfPath('/reports/arrears')).toBe('/reports/arrears?format=pdf')
    expect(pdfPath('/reports/rent-roll?property_id=2')).toBe('/reports/rent-roll?property_id=2&format=pdf')
  })
  it('builds a dated fallback filename from the title', () => {
    expect(fallbackPdfName('Rent roll')).toMatch(/^rent-roll-\d{4}-\d\d-\d\d\.pdf$/)
  })
})

describe('PdfPreviewModal', () => {
  it('shows the PDF in an iframe from a blob URL, with download and new-tab links', async () => {
    mockedBlob.mockResolvedValue({ blob: pdf(), filename: 'arrears-2026-12-06.pdf' })
    renderPage(<PdfPreviewModal opened onClose={() => {}} title="Arrears" path="/reports/arrears?format=pdf" />)
    expect(screen.getByRole('status', { name: 'Loading preview' })).toBeInTheDocument()
    const frame = await screen.findByTitle('Arrears PDF')
    expect(frame).toHaveAttribute('src', 'blob:http://localhost/pdf-1')
    expect(mockedBlob).toHaveBeenCalledWith('/reports/arrears?format=pdf')
    const download = screen.getByRole('link', { name: 'Download PDF' })
    expect(download).toHaveAttribute('href', 'blob:http://localhost/pdf-1')
    expect(download).toHaveAttribute('download', 'arrears-2026-12-06.pdf')
    const open = screen.getByRole('link', { name: 'Open in new tab' })
    expect(open).toHaveAttribute('href', 'blob:http://localhost/pdf-1')
    expect(open).toHaveAttribute('target', '_blank')
  })

  it('shows an image response as an image, with a plain Download link', async () => {
    mockedBlob.mockResolvedValue({ blob: new Blob(['\x89PNG'], { type: 'image/png' }), filename: 'scan.png' })
    renderPage(<PdfPreviewModal opened onClose={() => {}} title="Tenancy agreement" path="/tenancies/7/agreement" />)
    const img = await screen.findByRole('img', { name: 'Tenancy agreement' })
    expect(img).toHaveAttribute('src', 'blob:http://localhost/pdf-1')
    expect(screen.queryByTitle('Tenancy agreement PDF')).not.toBeInTheDocument()
    expect(createObjectURL).toHaveBeenCalledWith(expect.objectContaining({ type: 'image/png' }))
    expect(screen.getByRole('link', { name: 'Download' })).toHaveAttribute('download', 'scan.png')
  })

  it('falls back to a filename from the title when the server sends none', async () => {
    mockedBlob.mockResolvedValue({ blob: pdf(), filename: null })
    renderPage(<PdfPreviewModal opened onClose={() => {}} title="Rent roll" path="/reports/rent-roll?format=pdf" />)
    expect(await screen.findByRole('link', { name: 'Download PDF' })).toHaveAttribute('download', expect.stringMatching(/^rent-roll-\d{4}-\d\d-\d\d\.pdf$/))
  })

  it('shows an error with a retry that fetches again', async () => {
    const user = userEvent.setup()
    mockedBlob.mockRejectedValueOnce(new ApiError(403, 'forbidden')).mockResolvedValueOnce({ blob: pdf(), filename: 'x.pdf' })
    renderPage(<PdfPreviewModal opened onClose={() => {}} title="Deposits" path="/reports/deposits?format=pdf" />)
    expect(await screen.findByText('Could not load the file')).toBeInTheDocument()
    expect(screen.getByText('You do not have permission to do that.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByTitle('Deposits PDF')).toBeInTheDocument()
    expect(mockedBlob).toHaveBeenCalledTimes(2)
  })

  it('the button opens it with format=pdf and closing revokes the blob URL', async () => {
    const user = userEvent.setup()
    mockedBlob.mockResolvedValue({ blob: pdf(), filename: 'rent-roll.pdf' })
    renderPage(<PdfPreviewButton path="/reports/rent-roll?property_id=2" title="Rent roll" />)
    await user.click(screen.getByRole('button', { name: 'Preview PDF' }))
    expect(await screen.findByTitle('Rent roll PDF')).toBeInTheDocument()
    expect(mockedBlob).toHaveBeenCalledWith('/reports/rent-roll?property_id=2&format=pdf')
    expect(revokeObjectURL).not.toHaveBeenCalled()
    await user.click(screen.getByRole('button', { name: 'Close preview' }))
    await waitFor(() => expect(revokeObjectURL).toHaveBeenCalledWith('blob:http://localhost/pdf-1'))
  })
})
