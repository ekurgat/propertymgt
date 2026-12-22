import { Alert, Button, Group, Modal, Select, SimpleGrid, Skeleton, Stack, Tabs, Text, TextInput } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { IconBriefcase, IconBuildingCommunity, IconCash, IconCoins, IconHash, IconId, IconListDetails, IconLink, IconPhone, IconPencil, IconUserOff } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { useParams } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import type { Employee, EmployeeExitIn } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { formatDate, todayISO } from '../../dates'
import { initials } from '../../layout/text'
import { notifyError, notifyOk } from '../../lib'
import { Dash, Money, PageHeader, SectionCard, StatusBadge } from '../../ui'
import { confirmAction } from '../../ui/confirm'
import { EmployeeFormModal } from './EmployeeFormModal'
import { ItemsTab, LoansTab, PayTab } from './EmployeePayTabs'
import { employeeQuery, employmentTypeLabel, invalidateEmployees, linkableUsersQuery, orNull, payBasisLabel, payMethodLabel, propertiesQuery } from './hrQueries'

function Fact({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <Text size="xs" c="dimmed">
        {label}
      </Text>
      <Text size="sm">{children || <Dash />}</Text>
    </div>
  )
}

function ExitModal({ employee, onClose }: { employee: Employee; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm({
    initialValues: { end_date: todayISO() as string | null, reason: '' },
    validate: { end_date: (v) => (v ? null : 'Choose the last day of employment') },
  })
  const save = useMutation({
    mutationFn: (body: EmployeeExitIn) => api<Employee>(`/hr/employees/${employee.id}/exit`, { method: 'POST', json: body }),
    onSuccess: () => {
      invalidateEmployees(qc, employee.id)
      notifyOk(`${employee.full_name} marked as exited`)
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened onClose={onClose} title={`Record exit: ${employee.full_name}`}>
      <form
        noValidate
        onSubmit={form.onSubmit((v) =>
          confirmAction({
            title: 'Record this exit?',
            message: 'The employee is left out of payroll runs after their last day.',
            confirm: 'Record exit',
            danger: true,
            onConfirm: () => save.mutate({ end_date: v.end_date!, reason: orNull(v.reason) }),
          }),
        )}
      >
        <Stack gap="sm">
          <DateInput label="Last day" required valueFormat="D MMM YYYY" minDate={employee.start_date} {...form.getInputProps('end_date')} />
          <TextInput label="Reason" {...form.getInputProps('reason')} />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" color="red" loading={save.isPending}>
              Record exit
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

const LINK_ERRORS: Record<string, string> = {
  user_already_linked: 'That user is already linked to another employee.',
  user_not_member: 'That user is no longer an admin or staff member of this company.',
}

/** Link the employee to a company login so they can see their own payslips, or unlink. */
function LinkUserModal({ employee, onClose }: { employee: Employee; onClose: () => void }) {
  const qc = useQueryClient()
  const users = useQuery(linkableUsersQuery())
  const [userId, setUserId] = useState<string | null>(employee.user_id ? String(employee.user_id) : null)
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: (user_id: number | null) => api<Employee>(`/hr/employees/${employee.id}/user`, { method: 'PUT', json: { user_id } }),
    onSuccess: (_e, user_id) => {
      invalidateEmployees(qc, employee.id)
      void qc.invalidateQueries({ queryKey: ['hr', 'users'] })
      void qc.invalidateQueries({ queryKey: ['my'] })
      notifyOk(user_id ? 'Login linked' : 'Login unlinked')
      onClose()
    },
    onError: (err) => {
      if (err instanceof ApiError && LINK_ERRORS[err.code]) setError(LINK_ERRORS[err.code])
      else notifyError(err)
    },
  })
  const options = (users.data ?? []).map((u) => ({
    value: String(u.id),
    label: `${u.full_name} (${u.email})`,
    disabled: u.employee_id !== null && u.employee_id !== employee.id,
  }))
  const submit = (id: number | null) =>
    confirmAction({
      title: id ? 'Link this login?' : 'Unlink this login?',
      confirm: id ? 'Link login' : 'Unlink',
      onConfirm: () => save.mutate(id),
    })
  return (
    <Modal opened onClose={onClose} title={`Login for ${employee.full_name}`}>
      <Stack gap="sm">
        <Text size="sm" c="dimmed">
          A linked user sees their own payslips under My payslips. Only company admins and staff can be linked; add a user first in Settings &gt; Users.
        </Text>
        <Select
          label="User"
          placeholder={users.isLoading ? 'Loading…' : 'Choose a user'}
          searchable
          data={options}
          value={userId}
          onChange={(v) => {
            setUserId(v)
            setError(null)
          }}
          error={error}
          nothingFoundMessage="No matching user"
        />
        <Group justify="space-between">
          {employee.user_id ? (
            <Button variant="subtle" color="red" onClick={() => submit(null)} loading={save.isPending && save.variables === null}>
              Unlink
            </Button>
          ) : (
            <span />
          )}
          <Group gap="sm">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button disabled={!userId || userId === String(employee.user_id)} onClick={() => submit(Number(userId))} loading={save.isPending && save.variables !== null}>
              Link login
            </Button>
          </Group>
        </Group>
      </Stack>
    </Modal>
  )
}

function DetailsTab({ employee }: { employee: Employee }) {
  const { can } = usePermissions()
  const [editing, setEditing] = useState(false)
  const [exiting, setExiting] = useState(false)
  const [linking, setLinking] = useState(false)
  const properties = useQuery(propertiesQuery())
  const users = useQuery({ ...linkableUsersQuery(), enabled: employee.user_id !== null })
  const login = users.data?.find((u) => u.id === employee.user_id)
  const property = properties.data?.find((p) => p.id === employee.property_id)?.name
  const destination =
    employee.pay_method === 'mpesa'
      ? employee.mpesa_destination
      : employee.pay_method === 'bank'
        ? [employee.bank_name, employee.bank_account_number].filter(Boolean).join(' · ')
        : null
  return (
    <SectionCard
      title="Employee details"
      description="Identity, statutory numbers and where the pay goes."
      actions={
        can('hr.manage') && (
          <>
            <Button size="xs" variant="default" leftSection={<IconPencil size={14} stroke={2} />} onClick={() => setEditing(true)}>
              Edit details
            </Button>
            <Button size="xs" variant="default" leftSection={<IconLink size={14} stroke={2} />} onClick={() => setLinking(true)}>
              {employee.user_id ? 'Change login' : 'Link login'}
            </Button>
            {employee.status === 'active' && (
              <Button size="xs" variant="default" color="red" leftSection={<IconUserOff size={14} stroke={2} />} onClick={() => setExiting(true)}>
                Record exit
              </Button>
            )}
          </>
        )
      }
    >
      <SimpleGrid cols={{ base: 2, sm: 3, md: 4 }} spacing="md" verticalSpacing="sm">
        <Fact label="Number">{employee.number}</Fact>
        <Fact label="Job title">{employee.job_title}</Fact>
        <Fact label="Department">{employee.department}</Fact>
        <Fact label="Property">{property ?? (employee.property_id ? '' : 'Head office')}</Fact>
        <Fact label="Employment type">{employmentTypeLabel(employee.employment_type)}</Fact>
        <Fact label="Started">{formatDate(employee.start_date)}</Fact>
        {employee.end_date && <Fact label="Left">{formatDate(employee.end_date)}</Fact>}
        {employee.exit_reason && <Fact label="Exit reason">{employee.exit_reason}</Fact>}
        <Fact label="ID number">{employee.id_number}</Fact>
        <Fact label="KRA PIN">{employee.kra_pin}</Fact>
        <Fact label="NSSF number">{employee.nssf_number}</Fact>
        <Fact label="SHA number">{employee.sha_number}</Fact>
        <Fact label="Phone">{employee.phone}</Fact>
        <Fact label="Email">{employee.email}</Fact>
        <Fact label="Pay method">{payMethodLabel(employee.pay_method)}</Fact>
        <Fact label={employee.pay_method === 'bank' ? 'Bank account' : 'Pay to'}>{destination}</Fact>
        <Fact label="Disability exemption">{employee.disability_exempt ? 'Yes' : 'No'}</Fact>
        <Fact label="Another employer">{employee.secondary_employment ? 'Yes' : 'No'}</Fact>
        <Fact label="Login">{employee.user_id === null ? 'Not linked' : login ? `${login.full_name} (${login.email})` : 'Linked'}</Fact>
      </SimpleGrid>
      {editing && <EmployeeFormModal employee={employee} onClose={() => setEditing(false)} />}
      {exiting && <ExitModal employee={employee} onClose={() => setExiting(false)} />}
      {linking && <LinkUserModal employee={employee} onClose={() => setLinking(false)} />}
    </SectionCard>
  )
}

export function EmployeeDetailPage() {
  const { can } = usePermissions()
  const id = Number(useParams().id)
  const [tab, setTab] = useState<string | null>('details')
  const { data: employee, isError, isLoading } = useQuery(employeeQuery(id))
  const payroll = can('payroll.view')

  if (isError)
    return (
      <>
        <PageHeader title="Employee" back={{ to: '/hr/employees', label: 'Employees' }} />
        <Alert color="red" variant="light">
          Employee not found.
        </Alert>
      </>
    )

  return (
    <div className="tenms-dense">
      <PageHeader
        back={{ to: '/hr/employees', label: 'Employees' }}
        title={employee?.full_name ?? <Skeleton height={28} width={240} radius="sm" />}
        lead={
          employee && (
            <span className="tenms-avatar tenms-avatar-lg" aria-hidden>
              {initials(employee.full_name)}
            </span>
          )
        }
        description={
          employee && (
            <span className="tenms-meta">
              <span>
                <IconHash size={14} stroke={1.75} aria-hidden />
                {employee.number}
              </span>
              {employee.job_title && (
                <span>
                  <IconBriefcase size={14} stroke={1.75} aria-hidden />
                  {employee.job_title}
                </span>
              )}
              {employee.phone && (
                <span>
                  <IconPhone size={14} stroke={1.75} aria-hidden />
                  {employee.phone}
                </span>
              )}
              <span>
                <IconBuildingCommunity size={14} stroke={1.75} aria-hidden />
                <StatusBadge status={employee.status} />
              </span>
              {payroll && employee.basic !== null && (
                <span>
                  <IconCash size={14} stroke={1.75} aria-hidden />
                  Basic <Money value={employee.basic} /> {employee.pay_basis ? payBasisLabel(employee.pay_basis).toLowerCase() : ''}
                </span>
              )}
            </span>
          )
        }
      />
      {isLoading && <Skeleton height={120} />}
      {employee && (
        <Tabs value={tab} onChange={setTab} keepMounted={false}>
          <Tabs.List mb="sm" style={{ flexWrap: 'wrap' }}>
            <Tabs.Tab value="details" leftSection={<IconId size={16} stroke={1.75} aria-hidden />}>
              Details
            </Tabs.Tab>
            {payroll && (
              <>
                <Tabs.Tab value="pay" leftSection={<IconCash size={16} stroke={1.75} aria-hidden />}>
                  Pay
                </Tabs.Tab>
                <Tabs.Tab value="items" leftSection={<IconListDetails size={16} stroke={1.75} aria-hidden />}>
                  Items
                </Tabs.Tab>
                <Tabs.Tab value="loans" leftSection={<IconCoins size={16} stroke={1.75} aria-hidden />}>
                  Loans
                </Tabs.Tab>
              </>
            )}
          </Tabs.List>
          <Tabs.Panel value="details">
            <DetailsTab employee={employee} />
          </Tabs.Panel>
          {payroll && (
            <>
              <Tabs.Panel value="pay">
                <PayTab employee={employee} />
              </Tabs.Panel>
              <Tabs.Panel value="items">
                <ItemsTab employee={employee} />
              </Tabs.Panel>
              <Tabs.Panel value="loans">
                <LoansTab employee={employee} />
              </Tabs.Panel>
            </>
          )}
        </Tabs>
      )}
    </div>
  )
}
