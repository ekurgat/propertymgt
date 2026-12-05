import { Alert, Button, Group, Select, Stack, Text, TextInput } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { modals } from '@mantine/modals'
import { IconBuildingCommunity, IconGauge } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import type { BulkReadingsIn, Property, ReadingsGridRow, SavedReading } from '../../api/types'
import { formatDate, todayISO } from '../../dates'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { friendlyError } from '../auth/errors'
import { changedReadings, liveRow } from './readings'

const FORM_ID = 'readings-form'

interface GridState {
  /** property|date the values belong to. */
  key: string
  values: Record<number, string>
  errors: Record<number, string>
}

const initialValues = (rows: ReadingsGridRow[]) => Object.fromEntries(rows.map((r) => [r.unit_id, r.current?.value ?? '']))

export function ReadingsPage() {
  const qc = useQueryClient()
  const properties = useQuery({ queryKey: ['properties', { archived: false }], queryFn: () => api<Property[]>('/properties') })
  const [picked, setPicked] = useState<string | null>(null)
  const [date, setDate] = useState<string>(todayISO())
  const propertyId = picked ?? (properties.data?.[0] ? String(properties.data[0].id) : null)

  const grid = useQuery({
    queryKey: ['readings-grid', propertyId, date],
    queryFn: () => api<ReadingsGridRow[]>(`/properties/${propertyId}/readings-grid?date=${date}`),
    enabled: propertyId !== null,
    // Typed values live in local state; a background refetch must not race them.
    refetchOnWindowFocus: false,
  })
  const rows = grid.data

  const gridKey = `${propertyId}|${date}`
  const [state, setState] = useState<GridState>({ key: '', values: {}, errors: {} })
  if (rows && state.key !== gridKey) setState({ key: gridKey, values: initialValues(rows), errors: {} })
  const values = state.key === gridKey ? state.values : {}
  const errors = state.key === gridKey ? state.errors : {}
  const changed = rows ? changedReadings(rows, values) : []
  const invalid = rows?.some((r) => liveRow(r, values[r.unit_id] ?? '').value === 'invalid') ?? false

  const setValue = (unitId: number, v: string) =>
    setState((s) => ({ ...s, values: { ...s.values, [unitId]: v }, errors: { ...s.errors, [unitId]: '' } }))

  const save = useMutation({
    mutationFn: (body: BulkReadingsIn) => api<SavedReading[]>('/readings/bulk', { method: 'POST', json: body }),
    onSuccess: (saved) => {
      notifyOk(`${saved.length} reading${saved.length === 1 ? '' : 's'} saved`)
      void qc.invalidateQueries({ queryKey: ['readings-grid'] })
      // Saving a reading recomputes draft water lines and the tenancy's water history.
      void qc.invalidateQueries({ queryKey: ['tenancy'] })
      void qc.invalidateQueries({ queryKey: ['billing-run'] })
      void qc.invalidateQueries({ queryKey: ['invoices'] })
      void qc.invalidateQueries({ queryKey: ['invoice'] })
    },
    onError: (err) => {
      const unitId = err instanceof ApiError ? err.extra.unit_id : undefined
      if (typeof unitId === 'number') {
        setState((s) => ({ ...s, errors: { ...s.errors, [unitId]: friendlyError(err) } }))
        document.getElementById(`reading-${unitId}`)?.focus()
      }
      notifyError(err)
    },
  })

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!rows || changed.length === 0 || invalid) return
    const lower = rows.filter((r) => changed.some((c) => c.unit_id === r.unit_id) && liveRow(r, values[r.unit_id]).flags.includes('lower_than_previous'))
    const body: BulkReadingsIn = { reading_date: date, readings: changed }
    if (lower.length === 0) return save.mutate(body)
    modals.openConfirmModal({
      title: 'Save readings lower than before?',
      children: (
        <Text size="sm">
          {lower.map((r) => r.unit_label).join(', ')} {lower.length === 1 ? 'reads' : 'read'} lower than the previous reading. Save only if the meter was
          replaced or reset; the lower reading becomes the new starting point and that month&apos;s water line is billed at zero for you to adjust.
        </Text>
      ),
      labels: { confirm: 'Save anyway', cancel: 'Go back' },
      onConfirm: () => save.mutate({ ...body, allow_lower: true }),
    })
  }

  const columns: DataColumn<ReadingsGridRow>[] = [
    {
      key: 'unit',
      label: 'Unit',
      render: (r) => (
        <Stack gap={0}>
          <RowKey>{r.unit_label}</RowKey>
          <Text size="xs" c="dimmed">
            {r.tenant_name ?? 'Vacant'}
            {r.meter_number ? ` · Meter ${r.meter_number}` : ''}
          </Text>
        </Stack>
      ),
    },
    {
      key: 'previous',
      label: 'Previous',
      numeric: true,
      render: (r) =>
        r.previous ? (
          <Stack gap={0} align="flex-end">
            <span>{r.previous.value} m³</span>
            <Text size="xs" c="dimmed">
              {formatDate(r.previous.reading_date)}
            </Text>
          </Stack>
        ) : (
          <Dash />
        ),
    },
    {
      key: 'reading',
      label: 'Reading',
      width: 150,
      render: (r) => {
        const live = liveRow(r, values[r.unit_id] ?? '')
        return (
          <TextInput
            id={`reading-${r.unit_id}`}
            aria-label={`Reading for ${r.unit_label}`}
            inputMode="decimal"
            size="sm"
            w={140}
            ml="auto"
            rightSection={
              <Text size="xs" c="dimmed">
                m³
              </Text>
            }
            value={values[r.unit_id] ?? ''}
            onChange={(e) => setValue(r.unit_id, e.currentTarget.value)}
            error={errors[r.unit_id] || (live.value === 'invalid' ? 'Enter a reading like 1250 or 1250.5' : undefined)}
            styles={{ input: { textAlign: 'right', fontVariantNumeric: 'tabular-nums' } }}
          />
        )
      },
    },
    {
      key: 'used',
      label: 'Used',
      numeric: true,
      render: (r) => {
        const used = liveRow(r, values[r.unit_id] ?? '').consumption
        return used === null ? <Dash /> : <span aria-live="polite">{used} m³</span>
      },
    },
    {
      key: 'flags',
      label: 'Check',
      render: (r) => {
        const flags = liveRow(r, values[r.unit_id] ?? '').flags
        return flags.length ? (
          <Group gap={4} wrap="wrap" style={{ display: 'inline-flex' }}>
            {flags.map((f) => (
              <StatusBadge key={f} status={f} />
            ))}
          </Group>
        ) : (
          <Dash />
        )
      },
    },
  ]

  const noProperties = properties.data && properties.data.length === 0
  return (
    <>
      <PageHeader
        title="Meter readings"
        description="Enter this month's water meter readings for a property. Consumption is worked out as you type; saving updates any draft invoices."
        actions={
          <Button type="submit" form={FORM_ID} loading={save.isPending} disabled={changed.length === 0 || invalid}>
            {changed.length > 1 ? `Save ${changed.length} readings` : 'Save readings'}
          </Button>
        }
      />
      <SectionCard flush>
        <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="sm" align="flex-end">
          <Select
            label="Property"
            data={(properties.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
            value={propertyId}
            onChange={(v) => v && setPicked(v)}
            allowDeselect={false}
            searchable
            w={260}
            maw="100%"
          />
          <DateInput label="Reading date" valueFormat="D MMM YYYY" maxDate={todayISO()} value={date} onChange={(v) => v && setDate(v)} w={180} />
        </Group>
        {(properties.isLoading || grid.isLoading) && <TableSkeleton cols={5} rows={6} />}
        {(properties.isError || grid.isError) && (
          <Alert color="red" variant="light" m="md">
            Could not load the readings.
          </Alert>
        )}
        {noProperties && (
          <EmptyState
            icon={<IconBuildingCommunity size={20} stroke={1.75} />}
            title="No properties yet"
            description="Add a property and its units before entering meter readings."
            action={
              <Button component={Link} to="/properties" variant="default">
                Go to properties
              </Button>
            }
          />
        )}
        {rows && rows.length === 0 && (
          <EmptyState icon={<IconGauge size={20} stroke={1.75} />} title="No units in this property" description="Add units to the property to record their water meter readings." />
        )}
        {rows && rows.length > 0 && (
          <form id={FORM_ID} onSubmit={submit} noValidate>
            <DataTable caption="Meter readings" minWidth={720} rows={rows} rowKey={(r) => r.unit_id} columns={columns} />
          </form>
        )}
      </SectionCard>
    </>
  )
}
