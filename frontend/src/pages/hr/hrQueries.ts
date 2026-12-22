import { queryOptions, type QueryClient } from '@tanstack/react-query'
import { api } from '../../api/client'
import type { Employee, EmployeeLoan, EmployeePay, LinkableUser, MyEmployee, MyPayslip, PayGrade, PayMethod, Property, RecurringItem } from '../../api/types'

/** Shared by the HR and payroll screens: query keys, fetchers and labels. */

export type EmployeeStatusFilter = 'active' | 'exited' | 'all'
export interface EmployeeFilters {
  status: EmployeeStatusFilter
  property_id?: number | null
}

export const employeesKey = (filters: EmployeeFilters) => ['hr', 'employees', filters] as const
export const employeeKey = (id: number) => ['hr', 'employee', id] as const
export const employeePayKey = (id: number) => ['hr', 'employee', id, 'pay'] as const
export const employeeItemsKey = (id: number) => ['hr', 'employee', id, 'items'] as const
export const employeeLoansKey = (id: number) => ['hr', 'employee', id, 'loans'] as const
export const gradesKey = ['hr', 'grades'] as const

export const employeesQuery = (filters: EmployeeFilters) =>
  queryOptions({
    queryKey: employeesKey(filters),
    queryFn: () => {
      const params = new URLSearchParams()
      if (filters.status !== 'all') params.set('status', filters.status)
      if (filters.property_id) params.set('property_id', String(filters.property_id))
      const qs = params.toString()
      return api<Employee[]>(`/hr/employees${qs ? `?${qs}` : ''}`)
    },
  })

export const employeeQuery = (id: number) =>
  queryOptions({ queryKey: employeeKey(id), queryFn: () => api<Employee>(`/hr/employees/${id}`) })

export const employeePayQuery = (id: number, enabled = true) =>
  queryOptions({ queryKey: employeePayKey(id), queryFn: () => api<EmployeePay[]>(`/hr/employees/${id}/pay`), enabled })

export const employeeItemsQuery = (id: number, enabled = true) =>
  queryOptions({ queryKey: employeeItemsKey(id), queryFn: () => api<RecurringItem[]>(`/hr/employees/${id}/items`), enabled })

export const employeeLoansQuery = (id: number, enabled = true) =>
  queryOptions({ queryKey: employeeLoansKey(id), queryFn: () => api<EmployeeLoan[]>(`/hr/employees/${id}/loans`), enabled })

export const gradesQuery = (enabled = true) =>
  queryOptions({ queryKey: gradesKey, queryFn: () => api<PayGrade[]>('/hr/grades'), enabled })

/** Company admins and staff that can be linked to an employee. */
export const linkableUsersQuery = () => queryOptions({ queryKey: ['hr', 'users'], queryFn: () => api<LinkableUser[]>('/hr/users') })

/** The employee linked to the signed-in user in the active company (null when none). */
export const myEmployeeQuery = (companyId: number | null, enabled: boolean) =>
  queryOptions({ queryKey: ['my', 'employee', companyId], queryFn: () => api<MyEmployee | null>('/my/employee'), enabled, staleTime: 60_000 })

export const myPayslipsQuery = () => queryOptions({ queryKey: ['my', 'payslips'], queryFn: () => api<MyPayslip[]>('/my/payslips') })

/** The same cache entry the Properties page uses for its active list. */
export const propertiesQuery = () =>
  queryOptions({ queryKey: ['properties', { archived: false }], queryFn: () => api<Property[]>('/properties') })

/** After an employee changes (details, exit, pay, loans): refresh the register and that employee. */
export function invalidateEmployees(qc: QueryClient, id?: number) {
  void qc.invalidateQueries({ queryKey: ['hr', 'employees'] })
  if (id !== undefined) void qc.invalidateQueries({ queryKey: ['hr', 'employee', id] })
}

export const PAY_METHODS: { value: PayMethod; label: string }[] = [
  { value: 'mpesa', label: 'M-Pesa' },
  { value: 'bank', label: 'Bank' },
  { value: 'cash', label: 'Cash' },
]
export const payMethodLabel = (m: string) => PAY_METHODS.find((p) => p.value === m)?.label ?? m

export const EMPLOYMENT_TYPES = [
  { value: 'permanent', label: 'Permanent' },
  { value: 'contract', label: 'Contract' },
  { value: 'casual', label: 'Casual' },
]
export const employmentTypeLabel = (v: string) => EMPLOYMENT_TYPES.find((t) => t.value === v)?.label ?? v

export const PAY_BASES = [
  { value: 'gross', label: 'Gross' },
  { value: 'net', label: 'Net' },
]
export const payBasisLabel = (v: string) => PAY_BASES.find((b) => b.value === v)?.label ?? v

/** Blank text becomes null: the API stores "not given" as null. */
export const orNull = (s: string): string | null => s.trim() || null
