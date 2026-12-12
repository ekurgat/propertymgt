import { confirmAction } from '../../ui/confirm'
import { Alert, Badge, Button, Group, Select, Text, TextInput, VisuallyHidden } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { modals } from '@mantine/modals'
import { IconBuildingCommunity, IconGauge } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { api, ApiError } from '../../api/client'
import type { BulkReadingsIn, Property, ReadingsGridRow, SavedReading } from '../../api/types'
import { formatDate, todayISO } from '../../dates'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { friendlyError } from '../auth/errors'
import { changedReadings, liveRow } from './readings'
import { usePermissions } from '../../auth/permissions'

const FORM_ID = 'readings-form'

interface GridState {
  /** property|date the values belong to. */
  key: string
  /** `dataUpdatedAt` of the rows the values were seeded from. */
  seededAt: number
  /** The values as seeded (or last saved): anything different is unsaved. */
  seed: Record<number, string>
  values: Record<number, string>
  errors: Record<number, string>
}

const initialValues = (rows: ReadingsGridRow[]) => Object.fromEntries(rows.map((r) => [r.unit_id, r.current?.value ?? '']))

export function ReadingsPage() {
  const { can } = usePermissions()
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

  const gridKey = `${propertyId}|${date}`
  const [state, setState] = useState<GridState>({ key: '', seededAt: 0, seed: {}, values: {}, errors: {} })
  const [announcement, setAnnouncement] = useState('')
  const sameKey = state.key === gridKey
  const dirty = sameKey && Object.keys(state.values).some((k) => state.values[Number(k)] !== state.seed[Number(k)])
  // Seed only from fresh rows (never from a stale cache entry), and re-seed when fresh rows
  // arrive later (after a save, or another user's change) as long as nothing is unsaved.
  if (grid.data && !grid.isFetching && (!sameKey || (!dirty && state.seededAt !== grid.dataUpdatedAt))) {
    const seed = initialValues(grid.data)
    setState({ key: gridKey, seededAt: grid.dataUpdatedAt, seed, values: seed, errors: sameKey ? state.errors : {} })
  }
  // Closing or reloading the tab with typed values would lose them. In-app navigation cannot be
  // blocked (BrowserRouter has no useBlocker); the "Unsaved readings" badge covers that case.
  useEffect(() => {
    if (!dirty) return
    const warn = (e: BeforeUnloadEvent) => {
      e.preventDefault()
      e.returnValue = '' // legacy browsers only show the prompt when this is set
    }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  const rows = sameKey ? grid.data : undefined
  const values = sameKey ? state.values : {}
  const errors = sameKey ? state.errors : {}
  const changed = rows ? changedReadings(rows, values) : []
  const invalid = rows?.some((r) => liveRow(r, values[r.unit_id] ?? '').value === 'invalid') ?? false

  const setValue = (row: ReadingsGridRow, v: string) => {
    setState((s) => ({ ...s, values: { ...s.values, [row.unit_id]: v }, errors: { ...s.errors, [row.unit_id]: '' } }))
    const used = liveRow(row, v).consumption
    setAnnouncement(used === null ? '' : `${row.unit_label}: ${used} m³ used`)
  }

  /** Switching property or date drops typed values: ask first when some are unsaved. */
  const switchGrid = (apply: () => void) => {
    if (!dirty) return apply()
    modals.openConfirmModal({
      title: 'Discard unsaved readings?',
      children: <Text size="sm">The readings you typed for this property and date have not been saved.</Text>,
      labels: { confirm: 'Discard readings', cancel: 'Keep editing' },
      confirmProps: { color: 'red' },
      onConfirm: apply,
    })
  }

  const save = useMutation({
    mutationFn: (body: BulkReadingsIn) => api<SavedReading[]>('/readings/bulk', { method: 'POST', json: body }),
    onMutate: () => setState((s) => ({ ...s, errors: {} })),
    onSuccess: (saved) => {
      // What was typed is now saved: not dirty, so the refetched rows re-seed the grid.
      setState((s) => ({ ...s, seed: s.values, errors: {} }))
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
    if (lower.length === 0) return confirmAction({ title: `Save ${changed.length} reading${changed.length === 1 ? '' : 's'}?`, confirm: 'Save readings', onConfirm: () => save.mutate(body) })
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
      render: (r) => <RowKey>{r.unit_label}</RowKey>,
    },
    {
      key: 'tenant',
      label: 'Tenant',
      render: (r) =>
        r.tenant_name ?? (
          <Text span c="dimmed" inherit>
            Vacant
          </Text>
        ),
    },
    { key: 'meter', label: 'Meter', hideOnMobile: true, render: (r) => r.meter_number ?? <Dash /> },
    {
      key: 'previous',
      label: 'Previous',
      numeric: true,
      render: (r) => (r.previous ? `${r.previous.value} m³` : <Dash />),
    },
    { key: 'previous_date', label: 'Read on', hideOnMobile: true, render: (r) => (r.previous ? formatDate(r.previous.reading_date) : <Dash />) },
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
            onChange={(e) => setValue(r, e.currentTarget.value)}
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
        return used === null ? <Dash /> : `${used} m³`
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
        actions={
          <>
            {dirty && (
              <Badge color="orange" variant="light" role="status">
                Unsaved readings
              </Badge>
            )}
            {can('readings.manage') && (
              <Button type="submit" form={FORM_ID} loading={save.isPending} disabled={changed.length === 0 || invalid}>
                {changed.length > 1 ? `Save ${changed.length} readings` : 'Save readings'}
              </Button>
            )}
          </>
        }
      />
      <SectionCard flush>
        <Group className="tenms-section-head" gap="sm" wrap="wrap" px="md" py="sm" align="flex-end">
          <Select
            label="Property"
            data={(properties.data ?? []).map((p) => ({ value: String(p.id), label: p.name }))}
            value={propertyId}
            onChange={(v) => v && v !== propertyId && switchGrid(() => setPicked(v))}
            allowDeselect={false}
            searchable
            w={260}
            maw="100%"
          />
          <DateInput label="Reading date" valueFormat="D MMM YYYY" maxDate={todayISO()} value={date} onChange={(v) => v && v !== date && switchGrid(() => setDate(v))} w={180} />
        </Group>
        <VisuallyHidden aria-live="polite">{announcement}</VisuallyHidden>
        {(properties.isLoading || (propertyId !== null && !rows && !grid.isError)) && <TableSkeleton cols={5} rows={6} />}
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
