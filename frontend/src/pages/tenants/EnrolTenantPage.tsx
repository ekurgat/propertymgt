import { confirmAction } from '../../ui/confirm'
import { Alert, Box, Button, Checkbox, FileInput, Group, Select, SimpleGrid, Stack, Stepper, Text, TextInput, Title } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { notifications } from '@mantine/notifications'
import { IconPaperclip } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { BillingRunSummary, Company, EnrolOut, Property, Unit } from '../../api/types'
import { formatDate, todayISO } from '../../dates'
import { toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { friendlyError } from '../auth/errors'
import { DataTable, Money, PageHeader, SectionCard, useIsPhone, type DataColumn } from '../../ui'
import { chargeErrors, toChargesIn } from './chargeDrafts'
import { ChargesEditor } from './charges'
import { enrolPayload, type EnrolValues } from './enrol'
import { vehicleErrors, vehiclesText, toVehiclesIn } from './vehicles'
import { VehiclesEditor } from './VehiclesEditor'
import { moveInPreview, type PreviewLine } from './moveIn'
import { AGREEMENT_ACCEPT, AGREEMENT_NOT_UPLOADED, agreementFileError, uploadAgreement } from './agreement'

const STEPS = [
  { label: 'Tenant', description: 'Who is moving in' },
  { label: 'Unit and terms', description: 'Rent, deposit, charges' },
  { label: 'Meter and invite', description: 'Opening reading, portal' },
  { label: 'Review', description: 'Move-in invoice' },
]

const TITLES = ['Mr', 'Mrs', 'Ms', 'Miss', 'Dr']

const money = (label: string, required: boolean) => (v: string) => {
  if (!v.trim()) return required ? `${label} is required` : null
  return toMoneyString(v) ? null : 'Enter an amount like 19000 or 19000.50'
}

function Field({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="tenms-stack-pair">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

const previewColumns: DataColumn<PreviewLine>[] = [
  { key: 'description', label: 'Description', render: (l) => l.description },
  { key: 'amount', label: 'Amount', numeric: true, render: (l) => <Money value={l.amount} /> },
]

export function EnrolTenantPage() {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const phone = useIsPhone()
  const [params] = useSearchParams()
  const [active, setActive] = useState(0)
  // Optional tenancy agreement: uploaded right after a successful enrolment (which stays JSON).
  const [agreement, setAgreement] = useState<File | null>(null)
  const agreementError = agreement ? agreementFileError(agreement) : null

  const form = useForm<EnrolValues>({
    initialValues: {
      title: '',
      full_name: '',
      email: '',
      phone: '',
      id_number: '',
      emergency_name: '',
      emergency_phone: '',
      vehicles: [],
      property_id: params.get('property'),
      unit_id: params.get('unit'),
      start_date: todayISO(),
      monthly_rent: '',
      deposit_amount: '',
      account_number: '',
      charges: [],
      opening_reading: '',
      invite: false,
    },
    validate: (v) => {
      if (active === 0) {
        return {
          full_name: v.full_name.trim() ? null : 'Full name is required',
          email: !v.email.trim() || /^\S+@\S+\.\S+$/.test(v.email.trim()) ? null : 'Enter a valid email',
          ...vehicleErrors(v.vehicles),
        }
      }
      if (active === 1) {
        return {
          property_id: v.property_id ? null : 'Choose a property',
          unit_id: v.unit_id ? null : 'Choose a vacant unit',
          start_date: v.start_date ? null : 'Choose the move-in date',
          monthly_rent: money('Monthly rent', true)(v.monthly_rent),
          deposit_amount: money('Deposit', false)(v.deposit_amount),
          ...chargeErrors(v.charges),
        }
      }
      if (active === 2) {
        return {
          opening_reading: money('Reading', false)(v.opening_reading),
          invite: v.invite && !v.email.trim() ? 'Add an email on the first step to invite this tenant' : null,
        }
      }
      return {}
    },
  })

  const properties = useQuery({ queryKey: ['properties', { archived: false }], queryFn: () => api<Property[]>('/properties') })
  const pid = form.values.property_id
  const units = useQuery({
    queryKey: ['units', Number(pid), { archived: false }],
    queryFn: () => api<Unit[]>(`/properties/${pid}/units`),
    enabled: !!pid,
  })
  const company = useQuery({ queryKey: ['company'], queryFn: () => api<Company>('/company') })
  const runs = useQuery({ queryKey: ['billing-runs'], queryFn: () => api<BillingRunSummary[]>('/billing-runs') })

  const vacant = useMemo(() => (units.data ?? []).filter((u) => u.is_active && !u.occupied), [units.data])
  const unit = vacant.find((u) => String(u.id) === form.values.unit_id)

  // Fill rent and deposit from the unit's default rent once per selected unit (a pick here, or
  // a unit preselected from the property page once its units load). Later edits, including
  // clearing the field, are left alone.
  const { setFieldValue } = form
  const prefilledFor = useRef<number | null>(null)
  useEffect(() => {
    if (!unit || prefilledFor.current === unit.id) return
    prefilledFor.current = unit.id
    setFieldValue('monthly_rent', unit.default_rent)
    setFieldValue('deposit_amount', unit.default_rent)
  }, [unit, setFieldValue])

  const enrol = useMutation({
    mutationFn: async (v: EnrolValues) => {
      const out = await api<EnrolOut>('/tenants/enrol', { method: 'POST', json: enrolPayload(v) })
      let attached: boolean | null = null
      if (agreement) {
        // The enrolment stands whatever happens to the upload.
        attached = await uploadAgreement(out.tenancy_id, agreement).then(
          () => true,
          () => false,
        )
      }
      return { out, attached }
    },
    onSuccess: ({ out, attached }) => {
      void qc.invalidateQueries({ queryKey: ['tenants'] })
      void qc.invalidateQueries({ queryKey: ['units'] })
      void qc.invalidateQueries({ queryKey: ['properties'] })
      void qc.invalidateQueries({ queryKey: ['invoices'] })
      notifyOk(`Tenant enrolled on account ${out.account_number}. Move-in invoice ${out.invoice_number} issued.${attached ? ' Agreement attached.' : ''}`)
      if (attached === false) notifications.show({ color: 'yellow', message: AGREEMENT_NOT_UPLOADED, autoClose: false })
      navigate(`/tenants/${out.tenant_id}`)
    },
    onError: notifyError,
  })

  const v = form.values
  const preview = useMemo(() => {
    if (active !== 3 || !v.start_date || !toMoneyString(v.monthly_rent)) return null
    return moveInPreview({
      startDate: v.start_date,
      monthlyRent: toMoneyString(v.monthly_rent)!,
      deposit: toMoneyString(v.deposit_amount || '0') ?? '0.00',
      charges: toChargesIn(v.charges),
      mode: company.data?.move_in_charge_mode ?? 'prorated',
      issuedPeriods: (runs.data ?? []).filter((r) => r.status === 'issued').map((r) => r.period),
    })
  }, [active, v.start_date, v.monthly_rent, v.deposit_amount, v.charges, company.data, runs.data])

  const next = () => {
    if (form.validate().hasErrors) return
    setActive((a) => Math.min(a + 1, STEPS.length - 1))
  }
  const back = () => setActive((a) => Math.max(a - 1, 0))
  const property = properties.data?.find((p) => String(p.id) === v.property_id)

  return (
    <>
      <PageHeader
        back={{ to: '/tenants', label: 'Tenants' }}
        title="Enrol tenant"
      />
      <SectionCard>
        <form
          noValidate
          onSubmit={(e) => {
            e.preventDefault()
            if (active < STEPS.length - 1) next()
            else if (!agreementError) confirmAction({ title: 'Enrol this tenant?', confirm: 'Enrol tenant', onConfirm: () => enrol.mutate(form.values) })
          }}
        >
          <Stepper active={active} onStepClick={(s) => s < active && setActive(s)} allowNextStepsSelect={false} color="control" size="sm" mb="lg">
            {STEPS.map((s) => (
              <Stepper.Step key={s.label} label={phone ? undefined : s.label} description={phone ? undefined : s.description} aria-label={s.label} />
            ))}
          </Stepper>
          {phone && (
            <Text className="tenms-condensed" fw={700} mb="md">
              Step {active + 1} of {STEPS.length}: {STEPS[active].label}
            </Text>
          )}

          {active === 0 && (
            <Stack gap="md">
              <Group gap="md" align="flex-start" wrap="nowrap" maw={640}>
                <Select label="Title" data={TITLES} clearable w={110} {...form.getInputProps('title')} value={form.values.title || null} onChange={(t) => form.setFieldValue('title', t ?? '')} />
                <TextInput label="Full name" required data-autofocus style={{ flex: 1 }} {...form.getInputProps('full_name')} />
              </Group>
              <SimpleGrid cols={{ base: 1, sm: 3 }}>
                <TextInput label="Phone" inputMode="tel" {...form.getInputProps('phone')} />
                <TextInput label="Email" type="email" description="Needed to invite them to the tenant portal" {...form.getInputProps('email')} />
                <TextInput label="ID or passport number" {...form.getInputProps('id_number')} />
              </SimpleGrid>
              <SimpleGrid cols={{ base: 1, sm: 3 }}>
                <TextInput label="Emergency contact name" {...form.getInputProps('emergency_name')} />
                <TextInput label="Emergency contact phone" inputMode="tel" {...form.getInputProps('emergency_phone')} />
              </SimpleGrid>
              <VehiclesEditor value={form.values.vehicles} onChange={(next) => form.setFieldValue('vehicles', next)} errors={form.errors} />
            </Stack>
          )}

          {active === 1 && (
            <Stack gap="md">
              <SimpleGrid cols={{ base: 1, sm: 3 }}>
                <Select
                  label="Property"
                  required
                  searchable
                  data={(properties.data ?? []).filter((p) => p.is_active).map((p) => ({ value: String(p.id), label: p.name }))}
                  {...form.getInputProps('property_id')}
                  onChange={(p) => {
                    form.setFieldValue('property_id', p)
                    form.setFieldValue('unit_id', null)
                  }}
                />
                <Select
                  label="Unit"
                  required
                  searchable
                  disabled={!pid}
                  nothingFoundMessage="No vacant units in this property"
                  placeholder={pid ? (units.isLoading ? 'Loading units…' : `${vacant.length} vacant`) : 'Choose a property first'}
                  data={vacant.map((u) => ({ value: String(u.id), label: u.label }))}
                  {...form.getInputProps('unit_id')}
                  onChange={(id) => form.setFieldValue('unit_id', id)}
                />
                <DateInput label="Move-in date" required valueFormat="D MMM YYYY" {...form.getInputProps('start_date')} />
              </SimpleGrid>
              <SimpleGrid cols={{ base: 1, sm: 3 }}>
                <TextInput label="Monthly rent" required inputMode="decimal" leftSection={<Text size="xs" c="dimmed">KSh</Text>} leftSectionWidth={44} description="Defaults to the unit's rent" {...form.getInputProps('monthly_rent')} />
                <TextInput label="Deposit" inputMode="decimal" leftSection={<Text size="xs" c="dimmed">KSh</Text>} leftSectionWidth={44} description="Billed on the move-in invoice" {...form.getInputProps('deposit_amount')} />
                <TextInput label="Account number" placeholder="Allocated automatically" description="Leave blank to use the next number" {...form.getInputProps('account_number')} />
              </SimpleGrid>
              <Box>
                <Title order={3} fz="md" mb={4}>
                  Recurring charges
                </Title>
                <Text size="sm" c="dimmed" mb="sm">
                  Billed every month with the rent, and pro-rated on the move-in invoice like the rent.
                </Text>
                <ChargesEditor value={v.charges} onChange={(c) => form.setFieldValue('charges', c)} errors={form.errors} />
              </Box>
            </Stack>
          )}

          {active === 2 && (
            <Stack gap="md" maw={560}>
              <TextInput
                label="Opening water reading"
                inputMode="decimal"
                rightSection={<Text size="xs" c="dimmed">m³</Text>}
                description={
                  unit?.water_meter_number
                    ? `Meter ${unit.water_meter_number}, read on the move-in date. The first water bill starts from it.`
                    : 'Read on the move-in date. The first water bill starts from it.'
                }
                {...form.getInputProps('opening_reading')}
              />
              <Checkbox
                label="Invite to the tenant portal"
                description={v.email.trim() ? `Sends a sign-up link to ${v.email.trim()}.` : 'Add an email on the first step to send an invitation.'}
                disabled={!v.email.trim()}
                {...form.getInputProps('invite', { type: 'checkbox' })}
              />
            </Stack>
          )}

          {active === 3 && (
            <Stack gap="lg">
              <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="lg">
                <dl className="tenms-stack-pairs">
                  <Field label="Tenant">{[v.title, v.full_name.trim()].filter(Boolean).join(' ')}</Field>
                  <Field label="Phone">{v.phone.trim() || '—'}</Field>
                  <Field label="Email">{v.email.trim() || '—'}</Field>
                  <Field label="Vehicles">{v.vehicles.length ? vehiclesText(toVehiclesIn(v.vehicles)) : 'None'}</Field>
                  <Field label="Portal invite">{v.invite && v.email.trim() ? 'Yes' : 'No'}</Field>
                </dl>
                <dl className="tenms-stack-pairs">
                  <Field label="Unit">{[unit?.label, property?.name].filter(Boolean).join(' · ')}</Field>
                  <Field label="Move-in">{v.start_date ? formatDate(v.start_date) : '—'}</Field>
                  <Field label="Account">{v.account_number.trim().toUpperCase() || 'Next number'}</Field>
                  <Field label="Opening reading">{v.opening_reading.trim() ? `${v.opening_reading.trim()} m³` : 'None'}</Field>
                </dl>
              </SimpleGrid>
              <Box>
                <Title order={3} fz="md" mb={4}>
                  Move-in invoice (estimate)
                </Title>
                <Text size="sm" c="dimmed" mb="sm" maw="70ch">
                  {company.data?.move_in_charge_mode === 'full'
                    ? 'This company bills the full first month. '
                    : 'Rent and charges are pro-rated from the move-in date to the month end. '}
                  The issued invoice is the final figure.
                </Text>
                {preview && (
                  <Box style={{ border: '1px solid var(--tenms-rule)', borderRadius: 'var(--mantine-radius-md)' }}>
                    <DataTable pageSize={0} caption="Move-in invoice estimate" minWidth={0} rows={preview.lines} rowKey={(l) => l.key} columns={previewColumns} layout="table" />
                    <Group justify="space-between" px="sm" py="xs" style={{ borderTop: '1px solid var(--tenms-rule-strong)' }}>
                      <Text className="tenms-condensed" fw={700}>
                        Estimated total
                      </Text>
                      <Money value={preview.total} fw={700} />
                    </Group>
                  </Box>
                )}
              </Box>
              <FileInput
                label="Tenancy agreement"
                description="Optional. The signed agreement as a PDF or photo (PNG or JPEG), up to 10 MB. Uploaded once the tenant is enrolled."
                placeholder="Choose a file"
                accept={AGREEMENT_ACCEPT}
                leftSection={<IconPaperclip size={16} stroke={1.75} />}
                value={agreement}
                onChange={setAgreement}
                error={agreementError}
                clearable
                maw={480}
              />
              {enrol.isError && (
                <Alert color="red" variant="light" role="alert">
                  The tenant was not enrolled. {friendlyError(enrol.error)}
                </Alert>
              )}
            </Stack>
          )}

          <Group justify="space-between" mt="xl">
            {active > 0 ? (
              <Button variant="default" onClick={back}>
                Back
              </Button>
            ) : (
              <span />
            )}
            <Button type="submit" loading={enrol.isPending}>
              {active < STEPS.length - 1 ? 'Next' : 'Enrol tenant'}
            </Button>
          </Group>
        </form>
      </SectionCard>
    </>
  )
}
