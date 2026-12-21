import { Alert, Button, Group, SegmentedControl, Tabs } from '@mantine/core'
import { EmployeeImportPage } from './EmployeeImportPage'
import { IconUserPlus, IconUsersGroup } from '@tabler/icons-react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { usePermissions } from '../../auth/permissions'
import type { Employee } from '../../api/types'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { EmployeeFormModal } from './EmployeeFormModal'
import { employeesQuery, payMethodLabel, propertiesQuery, type EmployeeStatusFilter } from './hrQueries'

export function EmployeesPage() {
  const { can } = usePermissions()
  const [status, setStatus] = useState<EmployeeStatusFilter>('active')
  const [adding, setAdding] = useState(false)
  const { data, isLoading, isError, isPlaceholderData } = useQuery({ ...employeesQuery({ status }), placeholderData: keepPreviousData })
  const properties = useQuery(propertiesQuery())
  const propertyName = useMemo(() => new Map((properties.data ?? []).map((p) => [p.id, p.name])), [properties.data])
  const showBasic = can('payroll.view')
  const canImport = can('hr.manage') && can('payroll.run')
  const [tab, setTab] = useState('register')

  const columns: DataColumn<Employee>[] = [
    { key: 'number', label: 'Number', render: (e) => e.number },
    { key: 'name', label: 'Name', render: (e) => <RowKey to={`/hr/employees/${e.id}`}>{e.full_name}</RowKey> },
    { key: 'job', label: 'Job title', render: (e) => e.job_title ?? <Dash /> },
    { key: 'property', label: 'Property', render: (e) => (e.property_id ? (propertyName.get(e.property_id) ?? <Dash />) : <Dash />) },
    { key: 'pay', label: 'Pay method', render: (e) => payMethodLabel(e.pay_method) },
    { key: 'status', label: 'Status', render: (e) => <StatusBadge status={e.status} /> },
    ...(showBasic
      ? [{ key: 'basic', label: 'Basic', numeric: true, render: (e: Employee) => (e.basic === null ? <Dash /> : <Money value={e.basic} />) }]
      : []),
  ]

  return (
    <>
      <PageHeader
        title="Employees"
        description="Staff on the payroll register. Open an employee for pay history, recurring items and loans."
        actions={
          can('hr.manage') && (
            <Button leftSection={<IconUserPlus size={16} stroke={2} />} onClick={() => setAdding(true)}>
              Add employee
            </Button>
          )
        }
      />
      <Tabs value={canImport ? tab : 'register'} onChange={(v) => v && setTab(v)} keepMounted={false}>
        {canImport && (
          <Tabs.List mb="md">
            <Tabs.Tab value="register">Register</Tabs.Tab>
            <Tabs.Tab value="import">Import</Tabs.Tab>
          </Tabs.List>
        )}
        <Tabs.Panel value="import">
          <EmployeeImportPage />
        </Tabs.Panel>
        <Tabs.Panel value="register">
      <SectionCard flush>
        <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="sm">
          <SegmentedControl
            aria-label="Employment status"
            value={status}
            onChange={(v) => setStatus(v as EmployeeStatusFilter)}
            data={[
              { value: 'active', label: 'Active' },
              { value: 'exited', label: 'Exited' },
              { value: 'all', label: 'All' },
            ]}
          />
        </Group>
        {isLoading && <TableSkeleton cols={6} />}
        {isError && (
          <Alert color="red" variant="light" m="md">
            Could not load employees.
          </Alert>
        )}
        {data && data.length === 0 && (
          <EmptyState
            icon={<IconUsersGroup size={20} stroke={1.75} />}
            title={status === 'active' ? 'No employees yet' : 'No employees match'}
            description={status === 'active' ? 'Add your staff here, or import them from a spreadsheet, before running payroll.' : 'Try another status.'}
          />
        )}
        {data && data.length > 0 && (
          <div style={{ opacity: isPlaceholderData ? 0.6 : 1, transition: 'opacity 150ms ease-out' }}>
            <DataTable caption="Employees" minWidth={880} rows={data} rowKey={(e) => e.id} columns={columns} />
          </div>
        )}
      </SectionCard>
        </Tabs.Panel>
      </Tabs>
      {adding && <EmployeeFormModal onClose={() => setAdding(false)} />}
    </>
  )
}
