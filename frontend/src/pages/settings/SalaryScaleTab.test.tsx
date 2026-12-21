import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api, ApiError } from '../../api/client'
import type { MeOut, PayGrade } from '../../api/types'
import { makeMe, renderPage } from '../../test/render'
import { SalaryScaleTab } from './SalaryScaleTab'

let current: MeOut
let permissions: string[] = []
vi.unmock('../../ui/confirm')
vi.mock('../../api/client', async (orig) => ({ ...(await orig<typeof import('../../api/client')>()), api: vi.fn() }))
vi.mock('../../auth/AuthProvider', () => ({ useAuth: () => ({ me: current }) }))

const mocked = vi.mocked(api)
let grades: PayGrade[]

beforeEach(() => {
  current = makeMe('company_admin', false, true)
  permissions = []
  grades = [
    { id: 1, name: 'Caretaker', code: 'C1', min_basic: '20000.00', max_basic: '30000.00', steps: ['20000.00', '25000.00'], sort_order: 0 },
    { id: 2, name: 'Supervisor', code: 'S1', min_basic: '40000.00', max_basic: '60000.00', steps: null, sort_order: 1 },
  ]
  mocked.mockReset()
  mocked.mockImplementation(async (path: string) => {
    if (path === '/roles/mine') return { permissions }
    if (path === '/hr/grades') return grades
    return undefined
  })
})

describe('SalaryScaleTab', () => {
  it('lists numbered grades with code, name, range and steps', async () => {
    renderPage(<SalaryScaleTab />)
    const row = (await screen.findByText('Caretaker')).closest('tr')!
    for (const h of ['#', 'Code', 'Name', 'Min basic', 'Max basic', 'Steps'])
      expect(screen.getByRole('columnheader', { name: h })).toBeInTheDocument()
    expect(within(row).getByText('C1')).toBeInTheDocument()
    expect(within(row).getByText('20,000.00')).toBeInTheDocument()
    expect(within(row).getByText('30,000.00')).toBeInTheDocument()
    expect(within(row).getByText('2')).toBeInTheDocument()
  })

  it('shows a dash, not 0, when figures are hidden (no payroll.view)', async () => {
    current = makeMe('company_staff', false, true)
    permissions = ['hr.view', 'hr.manage']
    grades = [{ id: 1, name: 'Caretaker', code: 'C1', min_basic: null, max_basic: null, steps: null, sort_order: 0 }]
    renderPage(<SalaryScaleTab />)
    const row = (await screen.findByText('Caretaker')).closest('tr')!
    expect(within(row).queryByText(/0\.00/)).not.toBeInTheDocument()
    expect(within(row).getAllByText('—').length).toBeGreaterThanOrEqual(2)
  })

  it('hides add, edit and delete without hr.manage', async () => {
    current = makeMe('company_staff', false, true)
    permissions = ['hr.view', 'payroll.view']
    renderPage(<SalaryScaleTab />)
    await screen.findByText('Caretaker')
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/roles/mine'))
    expect(screen.queryByRole('button', { name: 'Add grade' })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Edit/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /^Delete/ })).not.toBeInTheDocument()
  })

  it('adds a grade only after confirming', async () => {
    const user = userEvent.setup()
    renderPage(<SalaryScaleTab />)
    await screen.findByText('Caretaker')
    await user.click(screen.getByRole('button', { name: 'Add grade' }))
    await user.type(await screen.findByLabelText(/^name/i), 'Driver')
    await user.type(screen.getByLabelText(/^code/i), 'D1')
    await user.type(screen.getByLabelText(/min basic/i), '35000')
    await user.type(screen.getByLabelText(/max basic/i), '45000')
    await user.type(screen.getByLabelText(/^steps/i), '35000, 40000')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(mocked).not.toHaveBeenCalledWith('/hr/grades', expect.objectContaining({ method: 'POST' }))
    await user.click(await screen.findByRole('button', { name: 'Create grade' }))
    await waitFor(() =>
      expect(mocked).toHaveBeenCalledWith('/hr/grades', {
        method: 'POST',
        json: { name: 'Driver', code: 'D1', min_basic: '35000.00', max_basic: '45000.00', steps: ['35000.00', '40000.00'], sort_order: 2 },
      }),
    )
  })

  it('rejects a minimum above the maximum', async () => {
    const user = userEvent.setup()
    renderPage(<SalaryScaleTab />)
    await screen.findByText('Caretaker')
    await user.click(screen.getByRole('button', { name: 'Add grade' }))
    await user.type(await screen.findByLabelText(/^name/i), 'Driver')
    await user.type(screen.getByLabelText(/^code/i), 'D1')
    await user.type(screen.getByLabelText(/min basic/i), '50000')
    await user.type(screen.getByLabelText(/max basic/i), '45000')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByText(/cannot be more than the maximum/i)).toBeInTheDocument()
    expect(mocked).not.toHaveBeenCalledWith('/hr/grades', expect.objectContaining({ method: 'POST' }))
  })

  it('edits a grade, sending only the changed fields, after confirming', async () => {
    const user = userEvent.setup()
    renderPage(<SalaryScaleTab />)
    await screen.findByText('Caretaker')
    await user.click(screen.getByRole('button', { name: 'Edit Caretaker' }))
    const name = await screen.findByLabelText(/^name/i)
    await user.clear(name)
    await user.type(name, 'Senior caretaker')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await user.click(await screen.findByRole('button', { name: 'Save grade' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/hr/grades/1', { method: 'PATCH', json: { name: 'Senior caretaker' } }))
  })

  it('deletes a grade after confirming, and names the reason when it is in use', async () => {
    const user = userEvent.setup()
    mocked.mockImplementation(async (path: string, opts?: { method?: string }) => {
      if (path === '/roles/mine') return { permissions }
      if (path === '/hr/grades' && !opts) return grades
      if (path === '/hr/grades/2' && opts?.method === 'DELETE') throw new ApiError(409, 'grade_in_use')
      return undefined
    })
    renderPage(<SalaryScaleTab />)
    await screen.findByText('Supervisor')
    await user.click(screen.getByRole('button', { name: 'Delete Supervisor' }))
    expect(mocked).not.toHaveBeenCalledWith('/hr/grades/2', expect.anything())
    await user.click(await screen.findByRole('button', { name: 'Delete grade' }))
    await waitFor(() => expect(mocked).toHaveBeenCalledWith('/hr/grades/2', { method: 'DELETE' }))
    expect(await screen.findByText(/used in pay history/i)).toBeInTheDocument()
  })
})
