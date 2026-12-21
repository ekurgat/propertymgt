import { ActionIcon, Alert, Badge, Button, Group, Modal, SimpleGrid, Stack, Switch, Text, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { IconPlus, IconTrash } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import dayjs from 'dayjs'
import { useState } from 'react'
import { api } from '../../api/client'
import type { StatutoryRate, StatutoryRateIn } from '../../api/types'
import { formatDate, todayISO } from '../../dates'
import { toCents, toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, TableSkeleton, type DataColumn } from '../../ui'
import { confirmAction } from '../../ui/confirm'

const ratesKey = ['platform', 'statutory-rates'] as const

// ---- 0-1 fractions (what the API stores, 5 decimals) <-> percentages (what people type) ----

/** "0.02750" -> "2.75". Pure string arithmetic: no floats. */
export function fractionToPct(fraction: string): string {
  const [i = '0', d = ''] = fraction.split('.')
  const dec = d.padEnd(2, '0')
  const s = `${i}${dec.slice(0, 2)}.${dec.slice(2)}`.replace(/^0+(?=\d)/, '')
  return s.includes('.') ? s.replace(/0+$/, '').replace(/\.$/, '') : s
}

/** "2.75" -> "0.02750"; null when it is not a percentage from 0 to 100 with up to 3 decimals. */
export function pctToFraction(pct: string): string | null {
  const t = pct.trim()
  if (!/^\d{1,3}(\.\d{1,3})?$/.test(t) || Number(t) > 100) return null
  const [i, d = ''] = t.split('.')
  const scale = d.length + 2
  const padded = `${i}${d}`.padStart(scale + 1, '0')
  const int = padded.slice(0, -scale).replace(/^0+(?=\d)/, '')
  return `${int}.${padded.slice(-scale).padEnd(5, '0')}`
}

interface BandValues {
  upto: string
  rate: string
}

interface Values {
  effective_from: string
  bands: BandValues[]
  personal_relief: string
  disability_exemption: string
  nssf_rate: string
  nssf_lel: string
  nssf_uel: string
  shif_rate: string
  shif_min: string
  shif_cap: string
  levy_employee_rate: string
  levy_employer_rate: string
  pension_cap: string
  insurance_relief_rate: string
  insurance_relief_cap: string
  nssf_deductible: boolean
  shif_deductible: boolean
  levy_deductible: boolean
  notes: string
}

const toValues = (r?: StatutoryRate, keepDate = false): Values => ({
  effective_from: keepDate && r ? r.effective_from : '',
  bands: r ? r.paye_bands.map((b) => ({ upto: b.upto ?? '', rate: fractionToPct(b.rate) })) : [{ upto: '', rate: '' }],
  personal_relief: r?.personal_relief ?? '',
  disability_exemption: r?.disability_exemption ?? '',
  nssf_rate: r ? fractionToPct(r.nssf_rate) : '',
  nssf_lel: r?.nssf_lel ?? '',
  nssf_uel: r?.nssf_uel ?? '',
  shif_rate: r ? fractionToPct(r.shif_rate) : '',
  shif_min: r?.shif_min ?? '',
  shif_cap: r?.shif_cap ?? '',
  levy_employee_rate: r ? fractionToPct(r.levy_employee_rate) : '',
  levy_employer_rate: r ? fractionToPct(r.levy_employer_rate) : '',
  pension_cap: r?.pension_cap ?? '',
  insurance_relief_rate: r ? fractionToPct(r.insurance_relief_rate) : '',
  insurance_relief_cap: r?.insurance_relief_cap ?? '',
  nssf_deductible: r?.nssf_deductible ?? true,
  shif_deductible: r?.shif_deductible ?? true,
  levy_deductible: r?.levy_deductible ?? true,
  notes: r?.notes ?? '',
})

const MONEY_MSG = 'Enter an amount like 2400 or 2400.50'
const PCT_MSG = 'Enter a percentage from 0 to 100'
const money = (v: string) => (toMoneyString(v) ? null : MONEY_MSG)
const pct = (v: string) => (pctToFraction(v) ? null : PCT_MSG)

function bandsError(bands: BandValues[]): string | null {
  if (bands.some((b) => !pctToFraction(b.rate))) return `Every band needs a rate: ${PCT_MSG.toLowerCase()}`
  if (bands.at(-1)?.upto.trim()) return 'The last band must be open: leave its upper limit blank'
  const limits = bands.slice(0, -1).map((b) => toMoneyString(b.upto))
  if (limits.some((l) => l === null || toCents(l) <= 0)) return 'Every band but the last needs an upper limit'
  if (limits.some((l, i) => i > 0 && toCents(l!) <= toCents(limits[i - 1]!))) return 'Band limits must increase down the table'
  return null
}

function toBody(v: Values): StatutoryRateIn {
  return {
    effective_from: v.effective_from.trim(),
    paye_bands: v.bands.map((b, i) => ({ upto: i === v.bands.length - 1 ? null : toMoneyString(b.upto), rate: pctToFraction(b.rate)! })),
    personal_relief: toMoneyString(v.personal_relief)!,
    disability_exemption: toMoneyString(v.disability_exemption)!,
    nssf_rate: pctToFraction(v.nssf_rate)!,
    nssf_lel: toMoneyString(v.nssf_lel)!,
    nssf_uel: toMoneyString(v.nssf_uel)!,
    shif_rate: pctToFraction(v.shif_rate)!,
    shif_min: toMoneyString(v.shif_min)!,
    shif_cap: v.shif_cap.trim() ? toMoneyString(v.shif_cap) : null,
    levy_employee_rate: pctToFraction(v.levy_employee_rate)!,
    levy_employer_rate: pctToFraction(v.levy_employer_rate)!,
    pension_cap: toMoneyString(v.pension_cap)!,
    insurance_relief_rate: pctToFraction(v.insurance_relief_rate)!,
    insurance_relief_cap: toMoneyString(v.insurance_relief_cap)!,
    nssf_deductible: v.nssf_deductible,
    shif_deductible: v.shif_deductible,
    levy_deductible: v.levy_deductible,
    notes: v.notes.trim() || null,
  }
}

function RateModal({ rate, latest, onClose }: { rate?: StatutoryRate; latest?: StatutoryRate; onClose: () => void }) {
  const qc = useQueryClient()
  const form = useForm<Values>({
    initialValues: rate ? toValues(rate, true) : toValues(latest),
    validate: {
      effective_from: (v) => {
        const t = v.trim()
        if (!/^\d{4}-\d{2}-\d{2}$/.test(t) || !dayjs(t).isValid()) return 'Enter a date like 2027-07-01'
        return t.endsWith('-01') ? null : 'Use the first day of a month'
      },
      bands: (v) => bandsError(v),
      personal_relief: money,
      disability_exemption: money,
      nssf_rate: pct,
      nssf_lel: money,
      nssf_uel: money,
      shif_rate: pct,
      shif_min: money,
      shif_cap: (v) => (!v.trim() || toMoneyString(v) ? null : MONEY_MSG),
      levy_employee_rate: pct,
      levy_employer_rate: pct,
      pension_cap: money,
      insurance_relief_rate: pct,
      insurance_relief_cap: money,
    },
  })
  const save = useMutation({
    mutationFn: () => {
      const json = toBody(form.values)
      return rate
        ? api<StatutoryRate>(`/platform/statutory-rates/${rate.id}`, { method: 'PUT', json })
        : api<StatutoryRate>('/platform/statutory-rates', { method: 'POST', json })
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ratesKey })
      notifyOk(rate ? 'Rates saved' : 'Rates added')
      onClose()
    },
    onError: (err) => {
      // Someone approved a payroll run on this rate set meanwhile (or took the date): show the list as it is now.
      void qc.invalidateQueries({ queryKey: ratesKey })
      notifyError(err)
    },
  })
  const submit = form.onSubmit(() =>
    confirmAction({
      title: rate ? `Save the rates from ${formatDate(rate.effective_from)}?` : `Add rates effective ${formatDate(form.values.effective_from.trim())}?`,
      message: 'Payroll runs approved from now on use these rates from their effective date. A rate set that an approved run used can no longer be edited.',
      confirm: rate ? 'Save rates' : 'Create rates',
      onConfirm: () => save.mutate(),
    }),
  )
  const setBand = (i: number, patch: Partial<BandValues>) => form.setFieldValue('bands', form.values.bands.map((b, j) => (j === i ? { ...b, ...patch } : b)))
  const field = (name: keyof Values, label: string, description?: string) => (
    <TextInput label={label} description={description} inputMode="decimal" styles={{ input: { fontVariantNumeric: 'tabular-nums' } }} {...form.getInputProps(name)} />
  )
  const bands = form.values.bands
  return (
    <Modal opened onClose={onClose} title={rate ? `Edit rates from ${formatDate(rate.effective_from)}` : 'Add rates'} size="xl">
      <form onSubmit={submit} noValidate>
        <Stack gap="md">
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <TextInput label="Effective from" description="First day of a month, YYYY-MM-DD" placeholder="2027-07-01" {...form.getInputProps('effective_from')} />
          </SimpleGrid>
          <Stack gap={4}>
            <Text size="sm" fw={500}>
              PAYE bands
            </Text>
            <Text size="xs" c="dimmed">
              Monthly income up to each limit is taxed at that rate. The last band is open: leave its limit blank.
            </Text>
            {bands.map((b, i) => (
              <Group key={i} gap="sm" wrap="nowrap" align="flex-start">
                <TextInput
                  aria-label={`Band ${i + 1} up to`}
                  placeholder={i === bands.length - 1 ? 'No limit' : 'Up to'}
                  inputMode="decimal"
                  value={b.upto}
                  onChange={(e) => setBand(i, { upto: e.currentTarget.value })}
                  w={160}
                  styles={{ input: { fontVariantNumeric: 'tabular-nums' } }}
                />
                <TextInput
                  aria-label={`Band ${i + 1} rate (%)`}
                  placeholder="Rate %"
                  inputMode="decimal"
                  value={b.rate}
                  onChange={(e) => setBand(i, { rate: e.currentTarget.value })}
                  w={110}
                  rightSection={<Text size="xs" c="dimmed">%</Text>}
                  styles={{ input: { fontVariantNumeric: 'tabular-nums' } }}
                />
                <ActionIcon variant="subtle" color="red" mt={4} aria-label={`Remove band ${i + 1}`} disabled={bands.length < 2} onClick={() => form.setFieldValue('bands', bands.filter((_, j) => j !== i))}>
                  <IconTrash size={16} stroke={1.75} />
                </ActionIcon>
              </Group>
            ))}
            <Group>
              <Button size="xs" variant="default" leftSection={<IconPlus size={14} stroke={2} />} onClick={() => form.setFieldValue('bands', [...bands, { upto: '', rate: '' }])}>
                Add band
              </Button>
            </Group>
            {form.errors.bands && (
              <Text size="xs" c="red" role="alert">
                {form.errors.bands}
              </Text>
            )}
          </Stack>
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            {field('personal_relief', 'Personal relief', 'Monthly, off the PAYE')}
            {field('disability_exemption', 'Disability exemption', 'Monthly income exempt')}
            {field('pension_cap', 'Pension cap', 'Monthly deductible limit')}
            {field('nssf_rate', 'NSSF rate (%)')}
            {field('nssf_lel', 'NSSF lower limit')}
            {field('nssf_uel', 'NSSF upper limit')}
            {field('shif_rate', 'SHIF rate (%)')}
            {field('shif_min', 'SHIF minimum')}
            {field('shif_cap', 'SHIF cap', 'Blank for no cap')}
            {field('levy_employee_rate', 'Housing levy, employee (%)')}
            {field('levy_employer_rate', 'Housing levy, employer (%)')}
            <span />
            {field('insurance_relief_rate', 'Insurance relief rate (%)')}
            {field('insurance_relief_cap', 'Insurance relief cap')}
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <Switch label="NSSF reduces taxable pay" {...form.getInputProps('nssf_deductible', { type: 'checkbox' })} />
            <Switch label="SHIF reduces taxable pay" {...form.getInputProps('shif_deductible', { type: 'checkbox' })} />
            <Switch label="Housing levy reduces taxable pay" {...form.getInputProps('levy_deductible', { type: 'checkbox' })} />
          </SimpleGrid>
          <TextInput label="Notes" description="Where these rates come from (optional)" {...form.getInputProps('notes')} />
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Save
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

/** The rate set in force: the latest one effective on or before the first of this month (as the payroll API picks it). */
export function currentRateId(rates: StatutoryRate[]): number | null {
  const monthStart = dayjs(todayISO()).startOf('month').format('YYYY-MM-DD')
  const live = rates.filter((r) => r.effective_from <= monthStart).sort((a, b) => b.effective_from.localeCompare(a.effective_from))
  return live[0]?.id ?? null
}

export function StatutoryRatesPage() {
  const [editing, setEditing] = useState<StatutoryRate | 'new' | null>(null)
  const { data, isLoading, isError } = useQuery({ queryKey: ratesKey, queryFn: () => api<StatutoryRate[]>('/platform/statutory-rates') })
  const currentId = data ? currentRateId(data) : null
  const monthStart = dayjs(todayISO()).startOf('month').format('YYYY-MM-DD')
  const latest = data?.length ? [...data].sort((a, b) => b.effective_from.localeCompare(a.effective_from))[0] : undefined

  const columns: DataColumn<StatutoryRate>[] = [
    { key: 'from', label: 'Effective from', render: (r) => <RowKey>{formatDate(r.effective_from)}</RowKey> },
    { key: 'status', label: 'Status', render: (r) => (r.id === currentId ? <Badge variant="light" color="green">Current</Badge> : r.effective_from > monthStart ? <Badge variant="light" color="blue">Upcoming</Badge> : <Badge variant="light" color="gray">Superseded</Badge>) },
    { key: 'bands', label: 'PAYE bands', numeric: true, render: (r) => r.paye_bands.length },
    { key: 'relief', label: 'Personal relief', numeric: true, render: (r) => <Money value={r.personal_relief} /> },
    { key: 'nssf', label: 'NSSF %', numeric: true, render: (r) => fractionToPct(r.nssf_rate) },
    { key: 'shif', label: 'SHIF %', numeric: true, render: (r) => fractionToPct(r.shif_rate) },
    { key: 'levy', label: 'Housing levy %', numeric: true, render: (r) => fractionToPct(r.levy_employee_rate) },
    {
      key: 'actions',
      label: 'Actions',
      hideLabel: true,
      render: (r) => (
        <Group gap="xs" justify="flex-end" wrap="nowrap">
          {r.rate_in_use && (
            <Text size="xs" c="dimmed">
              In use by an approved run
            </Text>
          )}
          <Button size="xs" variant="default" disabled={r.rate_in_use} aria-label={`Edit rates from ${formatDate(r.effective_from)}`} onClick={() => setEditing(r)}>
            Edit
          </Button>
        </Group>
      ),
    },
  ]

  return (
    <>
      <PageHeader
        title="Statutory rates"
        description="PAYE bands, NSSF, SHIF and housing levy rates every HR-enabled company's payroll uses. A run uses the latest rate set effective on or before its month."
        actions={
          <Button leftSection={<IconPlus size={16} stroke={2} />} onClick={() => setEditing('new')}>
            Add rates
          </Button>
        }
      />
      <SectionCard flush>
        {isLoading && <TableSkeleton cols={7} />}
        {isError && (
          <Alert color="red" variant="light" m="md">
            Could not load the statutory rates.
          </Alert>
        )}
        {data && data.length === 0 && <EmptyState title="No rates yet" description="Payroll cannot run until a rate set is added." />}
        {data && data.length > 0 && <DataTable caption="Statutory rates" minWidth={820} rows={data} rowKey={(r) => r.id} columns={columns} />}
      </SectionCard>
      {editing && <RateModal key={editing === 'new' ? 'new' : editing.id} rate={editing === 'new' ? undefined : editing} latest={latest} onClose={() => setEditing(null)} />}
    </>
  )
}
