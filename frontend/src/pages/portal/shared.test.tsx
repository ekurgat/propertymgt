import { fireEvent, screen } from '@testing-library/react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { renderPage } from '../../test/render'
import { CopyValue } from './shared'

const original = Object.getOwnPropertyDescriptor(window.navigator, 'clipboard')
const setClipboard = (value: unknown) => Object.defineProperty(window.navigator, 'clipboard', { value, configurable: true })

afterEach(() => {
  if (original) Object.defineProperty(window.navigator, 'clipboard', original)
  else Reflect.deleteProperty(window.navigator, 'clipboard')
  Reflect.deleteProperty(document, 'execCommand')
})

describe('CopyValue', () => {
  it('copies through the Clipboard API', async () => {
    const writeText = vi.fn().mockResolvedValue(undefined)
    setClipboard({ writeText })
    renderPage(<CopyValue value="A1001" label="account number" />)
    fireEvent.click(screen.getByRole('button', { name: 'Copy account number' }))
    expect(await screen.findByRole('button', { name: 'account number copied' })).toBeInTheDocument()
    expect(writeText).toHaveBeenCalledWith('A1001')
  })

  it('without navigator.clipboard, falls back to a hidden textarea and execCommand', async () => {
    setClipboard(undefined)
    let selected = ''
    const exec = vi.fn(() => {
      selected = (document.activeElement as HTMLTextAreaElement | null)?.value ?? (document.querySelector('textarea')?.value ?? '')
      return true
    })
    Object.defineProperty(document, 'execCommand', { value: exec, configurable: true })
    renderPage(<CopyValue value="A1001" label="account number" />)
    fireEvent.click(screen.getByRole('button', { name: 'Copy account number' }))
    expect(await screen.findByRole('button', { name: 'account number copied' })).toBeInTheDocument()
    expect(exec).toHaveBeenCalledWith('copy')
    expect(selected).toBe('A1001')
    expect(document.querySelector('textarea')).toBeNull()
  })

  it('when the API rejects and execCommand fails, asks to press and hold and makes the value select-all', async () => {
    setClipboard({ writeText: vi.fn().mockRejectedValue(new Error('denied')) })
    Object.defineProperty(document, 'execCommand', { value: vi.fn(() => false), configurable: true })
    renderPage(<CopyValue value="247247" label="PayBill number" />)
    fireEvent.click(screen.getByRole('button', { name: 'Copy PayBill number' }))
    expect(await screen.findByText('Press and hold to copy')).toBeInTheDocument()
    expect(screen.getByText('247247')).toHaveStyle({ userSelect: 'all' })
  })

  it('with no clipboard and no execCommand at all, also falls back to the hint', async () => {
    setClipboard(undefined)
    renderPage(<CopyValue value="A1001" label="account number" />)
    fireEvent.click(screen.getByRole('button', { name: 'Copy account number' }))
    expect(await screen.findByText('Press and hold to copy')).toBeInTheDocument()
  })
})
