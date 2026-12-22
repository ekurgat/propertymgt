import { Button, Group, Modal, Select, SimpleGrid, Stack, Switch, TextInput } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api, ApiError } from '../../api/client'
import { queryOptions } from '@tanstack/react-query'
import type { Property } from '../../api/types'
import type { Employee, EmployeeIn, EmploymentType, PayBasis, PayMethod } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { todayISO } from '../../dates'
import { toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { friendlyError } from '../auth/errors'
import { confirmAction } from '../../ui/confirm'
import { EMPLOYMENT_TYPES, invalidateEmployees, orNull, PAY_BASES, PAY_METHODS, propertiesQuery } from './hrQueries'

interface Values {
  full_name: string
  id_number: string
  kra_pin: string
  nssf_number: string
  sha_number: string
  phone: string
  email: string
  job_title: string
  department: string
  property_id: string | null
  employment_type: EmploymentType
  start_date: string | null
  disability_exempt: boolean
  disability_cert_number: string
  disability_cert_expiry: string | null
  secondary_employment: boolean
  pay_method: PayMethod
  mpesa_number: string
  bank_name: string
  bank_branch: string
  bank_account_number: string
  bank_account_name: string
  pay_basis: PayBasis
  pay_amount: string
}

const toValues = (e?: Employee): Values => ({
  full_name: e?.full_name ?? '',
  id_number: e?.id_number ?? '',
  kra_pin: e?.kra_pin ?? '',
  nssf_number: e?.nssf_number ?? '',
  sha_number: e?.sha_number ?? '',
  phone: e?.phone ?? '',
  email: e?.email ?? '',
  job_title: e?.job_title ?? '',
  department: e?.department ?? '',
  property_id: e?.property_id ? String(e.property_id) : null,
  employment_type: e?.employment_type ?? 'permanent',
  start_date: e?.start_date ?? todayISO(),
  disability_exempt: e?.disability_exempt ?? false,
  disability_cert_number: e?.disability_cert_number ?? '',
  disability_cert_expiry: e?.disability_cert_expiry ?? null,
  secondary_employment: e?.secondary_employment ?? false,
  pay_method: e?.pay_method ?? 'mpesa',
  mpesa_number: e?.mpesa_number ?? '',
  bank_name: e?.bank_name ?? '',
  bank_branch: e?.bank_branch ?? '',
  bank_account_number: e?.bank_account_number ?? '',
  bank_account_name: e?.bank_account_name ?? '',
  pay_basis: 'gross',
  pay_amount: '',
})

const toBody = (v: Values): EmployeeIn => ({
  full_name: v.full_name.trim(),
  id_number: orNull(v.id_number),
  kra_pin: orNull(v.kra_pin)?.toUpperCase() ?? null,
  nssf_number: orNull(v.nssf_number),
  sha_number: orNull(v.sha_number),
  phone: orNull(v.phone),
  email: orNull(v.email),
  job_title: orNull(v.job_title),
  department: orNull(v.department),
  property_id: v.property_id ? Number(v.property_id) : null,
  employment_type: v.employment_type,
  start_date: v.start_date!,
  disability_exempt: v.disability_exempt,
  disability_cert_number: v.disability_exempt ? orNull(v.disability_cert_number) : null,
  disability_cert_expiry: v.disability_exempt ? v.disability_cert_expiry : null,
  secondary_employment: v.secondary_employment,
  pay_method: v.pay_method,
  mpesa_number: v.pay_method === 'mpesa' ? orNull(v.mpesa_number) : null,
  bank_name: v.pay_method === 'bank' ? orNull(v.bank_name) : null,
  bank_branch: v.pay_method === 'bank' ? orNull(v.bank_branch) : null,
  bank_account_number: v.pay_method === 'bank' ? orNull(v.bank_account_number) : null,
  bank_account_name: v.pay_method === 'bank' ? orNull(v.bank_account_name) : null,
})

/** On edit, send only what the person changed, so untouched stored values are never cleared. */
function changedFields(before: EmployeeIn, after: EmployeeIn): Partial<EmployeeIn> {
  const out: Record<string, unknown> = {}
  for (const k of Object.keys(after) as (keyof EmployeeIn)[]) if (after[k] !== before[k]) out[k] = after[k]
  return out as Partial<EmployeeIn>
}

/** Server error codes that belong to one field of the form. */
const FIELD_ERRORS: Record<string, keyof Values> = {
  invalid_phone: 'phone',
  invalid_kra_pin: 'kra_pin',
  kra_pin_taken: 'kra_pin',
  id_number_taken: 'id_number',
  mpesa_number_required: 'mpesa_number',
  bank_details_required: 'bank_account_number',
  property_not_found: 'property_id',
}

/** Add an employee, or edit one (pass `employee`). */
export function EmployeeFormModal({ employee, onClose, onSaved }: { employee?: Employee; onClose: () => void; onSaved?: (e: Employee) => void }) {
  const qc = useQueryClient()
  const { can } = usePermissions()
  const askPay = !employee && can('payroll.run')
  const properties = useQuery(propertiesQuery())
  // An employee at an archived property: look it up so the select can show (and keep) it.
  const missingProperty = Boolean(employee?.property_id && properties.data && !properties.data.some((p) => p.id === employee.property_id))
  const archived = useQuery({ ...queryOptions({ queryKey: ['properties', { archived: true }], queryFn: () => api<Property[]>('/properties?include_archived=true') }), enabled: missingProperty })
  const propertyOptions = [...(properties.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))]
  if (missingProperty && employee?.property_id) {
    const name = archived.data?.find((p) => p.id === employee.property_id)?.name ?? 'Archived property'
    propertyOptions.push({ value: String(employee.property_id), label: `${name} (archived)` })
  }
  const form = useForm<Values>({
    initialValues: toValues(employee),
    validate: {
      full_name: (v) => (v.trim() ? null : 'Full name is required'),
      email: (v) => (!v.trim() || /^\S+@\S+\.\S+$/.test(v.trim()) ? null : 'Enter a valid email'),
      start_date: (v) => (v ? null : 'Choose the start date'),
      pay_amount: (v) => (!v.trim() || (toMoneyString(v) && Number(toMoneyString(v)) > 0) ? null : 'Enter an amount above zero, or leave it blank'),
    },
  })
  const save = useMutation({
    mutationFn: (body: Partial<EmployeeIn>) =>
      employee
        ? api<Employee>(`/hr/employees/${employee.id}`, { method: 'PATCH', json: body })
        : api<Employee>('/hr/employees', { method: 'POST', json: body }),
    onSuccess: (e) => {
      invalidateEmployees(qc, e.id)
      notifyOk(employee ? 'Employee saved' : `${e.full_name} added as ${e.number}`)
      onSaved?.(e)
      onClose()
    },
    onError: (err) => {
      const field = err instanceof ApiError ? FIELD_ERRORS[err.code] : undefined
      if (field) form.setFieldError(field, friendlyError(err))
      else notifyError(err)
    },
  })
  const v = form.values
  return (
    <Modal opened onClose={onClose} title={employee ? `Edit ${employee.full_name}` : 'Add employee'} size="xl">
      <form
        noValidate
        onSubmit={form.onSubmit((values) =>
          confirmAction({
            title: employee ? 'Save changes to this employee?' : 'Add this employee?',
            confirm: employee ? 'Save changes' : 'Add employee',
            onConfirm: () =>
              save.mutate(
                employee
                  ? changedFields(toBody(toValues(employee)), toBody(values))
                  : { ...toBody(values), ...(askPay && values.pay_amount.trim() ? { starting_pay: { pay_basis: values.pay_basis, amount: toMoneyString(values.pay_amount)! } } : {}) },
              ),
          }),
        )}
      >
        <Stack gap="sm">
          <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="sm">
            <TextInput label="Full name" required data-autofocus {...form.getInputProps('full_name')} />
            <TextInput label="Job title" {...form.getInputProps('job_title')} />
            <TextInput label="Department" {...form.getInputProps('department')} />
            <Select
              label="Property"
              placeholder="Head office"
              clearable
              data={propertyOptions}
              {...form.getInputProps('property_id')}
            />
            <Select label="Employment type" allowDeselect={false} data={EMPLOYMENT_TYPES} {...form.getInputProps('employment_type')} />
            <DateInput label="Start date" required valueFormat="D MMM YYYY" {...form.getInputProps('start_date')} />
            <TextInput label="Phone" inputMode="tel" {...form.getInputProps('phone')} />
            <TextInput label="Email" type="email" {...form.getInputProps('email')} />
            <TextInput label="ID number" {...form.getInputProps('id_number')} />
            <TextInput label="KRA PIN" {...form.getInputProps('kra_pin')} />
            <TextInput label="NSSF number" {...form.getInputProps('nssf_number')} />
            <TextInput label="SHA number" {...form.getInputProps('sha_number')} />
          </SimpleGrid>
          {askPay && (
            <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="sm">
              <TextInput label="Monthly pay" description="Optional. You can also set it later on the Pay tab" inputMode="decimal" {...form.getInputProps('pay_amount')} />
              <Select label="Pay basis" description="Gross, or agreed take-home (net)" allowDeselect={false} data={PAY_BASES} {...form.getInputProps('pay_basis')} />
            </SimpleGrid>
          )}
          <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="sm">
            <Select label="Pay method" allowDeselect={false} data={PAY_METHODS} {...form.getInputProps('pay_method')} />
            {v.pay_method === 'mpesa' && <TextInput label="M-Pesa number" description="Leave blank to use the phone number" inputMode="tel" {...form.getInputProps('mpesa_number')} />}
            {v.pay_method === 'bank' && (
              <>
                <TextInput label="Bank name" {...form.getInputProps('bank_name')} />
                <TextInput label="Branch" {...form.getInputProps('bank_branch')} />
                <TextInput label="Account number" {...form.getInputProps('bank_account_number')} />
                <TextInput label="Account name" {...form.getInputProps('bank_account_name')} />
              </>
            )}
          </SimpleGrid>
          <Group gap="xl">
            <Switch label="Disability exemption" {...form.getInputProps('disability_exempt', { type: 'checkbox' })} />
            <Switch label="Has another employer" {...form.getInputProps('secondary_employment', { type: 'checkbox' })} />
          </Group>
          {v.disability_exempt && (
            <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="sm">
              <TextInput label="Disability certificate number" {...form.getInputProps('disability_cert_number')} />
              <DateInput label="Certificate expiry" valueFormat="D MMM YYYY" clearable {...form.getInputProps('disability_cert_expiry')} />
            </SimpleGrid>
          )}
          <Group justify="flex-end" gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Save employee
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}
