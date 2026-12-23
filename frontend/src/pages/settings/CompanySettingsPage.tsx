import { confirmAction } from '../../ui/confirm'
import { Alert, Button, FileButton, Group, Image, Input, NumberInput, SegmentedControl, SimpleGrid, Skeleton, Stack, Switch, Tabs, Text, TextInput } from '@mantine/core'
import { useAuth } from '../../auth/AuthProvider'
import { activeMembership } from '../../auth/home'
import { SalaryScaleTab } from './SalaryScaleTab'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { Company } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { formatDate, todayISO } from '../../dates'
import { ordinal, toMoneyString, toSignedMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { PageHeader, SectionCard } from '../../ui'
import { friendlyError } from '../auth/errors'

/** `{n}` is the only placeholder: it becomes the next number. */
const formatCheck = (v: string) => {
  const t = v.trim()
  if (t.split('{n}').length !== 2) return 'Include {n} exactly once, where the number goes'
  return t.length > 40 ? 'Keep it to 40 characters or fewer' : null
}
const example = (fmt: string, n: number) => (formatCheck(fmt) ? undefined : `Prints like ${fmt.trim().replace('{n}', String(n))}`)

/** A percentage above 0 and at most 50, with up to 2 decimals. */
const graceCheck = (v: number | string) => /^\d{1,2}$/.test(String(v).trim()) && Number(v) <= 15

/** When the penalty is actually charged, so payments recorded late (statement imports) still count. */
function chargeDayText(dueDay: number | string, grace: number | string): string {
  const due = Number(dueDay) || 1
  if (!graceCheck(grace)) return 'Payments dated by the due day but recorded later still count.'
  const day = due + Number(grace) + 1
  const when = day <= 28 ? `charged on the ${ordinal(day)}` : `charged ${Number(grace) + 1} days after the due day`
  return `Payments dated by the due day but recorded later still count; ${when}.`
}

const penaltyCheck = (v: string) => {
  const m = toMoneyString(v)
  return m !== null && Number(m) > 0 && Number(m) <= 50
}

const OPENING_INCOMPLETE = 'Enter both the balance and its date'

const dayCheck = (v: number | string) =>
  typeof v === 'number' && Number.isInteger(v) && v >= 1 && v <= 28 ? null : 'Must be between 1 and 28'

function Logo({ version, canEdit }: { version: number; canEdit: boolean }) {
  const qc = useQueryClient()
  const [ok, setOk] = useState(true)
  const upload = useMutation({
    mutationFn: (file: File) => {
      const fd = new FormData()
      fd.append('file', file)
      return api('/company/logo', { method: 'POST', body: fd })
    },
    onSuccess: () => {
      setOk(true)
      void qc.invalidateQueries({ queryKey: ['company-logo'] })
      notifyOk('Logo updated')
    },
    onError: notifyError,
  })
  return (
    <Group gap="lg">
      {ok ? (
        <Image src={`/api/company/logo?v=${version}`} alt="Company logo" h={64} w="auto" fit="contain" onError={() => setOk(false)} />
      ) : (
        <Text c="dimmed" size="sm" px="md" py="lg" style={{ border: '1px dashed var(--mantine-color-default-border)', borderRadius: 4 }}>
          No logo uploaded
        </Text>
      )}
      {canEdit && (
        <FileButton accept="image/png,image/jpeg" onChange={(f) => f && confirmAction({ title: 'Use this file as the company logo?', confirm: 'Upload logo', onConfirm: () => upload.mutate(f) })}>
          {(props) => (
            <Button variant="default" loading={upload.isPending} {...props}>
              Upload logo
            </Button>
          )}
        </FileButton>
      )}
    </Group>
  )
}

export function CompanySettingsPage() {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const canEdit = can('settings.company')
  const { me } = useAuth()
  // The salary scale is HR & Payroll's: a tab only where the platform switched the module on.
  const hrEnabled = Boolean((me && activeMembership(me))?.hr_enabled)
  const showSalary = hrEnabled && can('hr.view')
  const [tab, setTab] = useState('company')
  const { data, isLoading, isError } = useQuery({ queryKey: ['company'], queryFn: () => api<Company>('/company') })
  const logoVersion = useQuery({ queryKey: ['company-logo'], queryFn: () => Date.now(), staleTime: Infinity })
  const form = useForm({
    initialValues: {
      name: '', email: '', phone: '', po_box: '', address: '', paybill: '', token_paybill: '',
      water_rate: '', billing_day: 1 as number | string, due_day: 1 as number | string,
      move_in_charge_mode: 'prorated' as string,
      penalty_on: false, late_penalty_rate: '', late_penalty_grace_days: 3 as number | string,
      invoice_number_format: '', account_number_format: '',
      opening_cash_balance: '', opening_cash_date: null as string | null,
      kra_pin: '', nssf_employer_number: '', sha_employer_code: '',
    },
    validate: {
      name: (v) => (v.trim() ? null : 'Name is required'),
      water_rate: (v) => (toMoneyString(v) ? null : 'Enter an amount like 150 or 150.50'),
      billing_day: dayCheck,
      due_day: dayCheck,
      invoice_number_format: formatCheck,
      account_number_format: formatCheck,
      opening_cash_balance: (v, all) => {
        if (!v.trim()) return all.opening_cash_date ? OPENING_INCOMPLETE : null
        if (!all.opening_cash_date) return OPENING_INCOMPLETE
        return toSignedMoneyString(v) ? null : 'Enter an amount like 100000 or 100000.50 (-5000 if overdrawn)'
      },
      opening_cash_date: (v, all) => (!v && all.opening_cash_balance.trim() ? OPENING_INCOMPLETE : null),
      late_penalty_grace_days: (v, all) => (!all.penalty_on || graceCheck(v) ? null : 'Enter 0 to 15 days'),
      late_penalty_rate: (v, all) => (!all.penalty_on || penaltyCheck(v) ? null : 'Enter a rate between 0.01 and 50'),
    },
  })
  const { setValues, resetDirty } = form
  useEffect(() => {
    if (!data) return
    const v = {
      name: data.name, email: data.email ?? '', phone: data.phone ?? '', po_box: data.po_box ?? '',
      address: data.address ?? '', paybill: data.paybill ?? '', token_paybill: data.token_paybill ?? '',
      water_rate: data.water_rate, billing_day: data.billing_day, due_day: data.due_day,
      move_in_charge_mode: data.move_in_charge_mode,
      penalty_on: data.late_penalty_rate !== null, late_penalty_rate: data.late_penalty_rate ?? '',
      late_penalty_grace_days: data.late_penalty_grace_days,
      invoice_number_format: data.invoice_number_format, account_number_format: data.account_number_format,
      opening_cash_balance: data.opening_cash_balance ?? '', opening_cash_date: data.opening_cash_date,
      kra_pin: data.kra_pin ?? '', nssf_employer_number: data.nssf_employer_number ?? '', sha_employer_code: data.sha_employer_code ?? '',
    }
    setValues(v)
    resetDirty(v)
  }, [data, setValues, resetDirty])

  const save = useMutation({
    mutationFn: (v: typeof form.values) =>
      api<Company>('/company', {
        method: 'PUT',
        json: {
          name: v.name.trim(), email: v.email, phone: v.phone, po_box: v.po_box, address: v.address,
          paybill: v.paybill, token_paybill: v.token_paybill, water_rate: toMoneyString(v.water_rate),
          billing_day: Number(v.billing_day), due_day: Number(v.due_day), move_in_charge_mode: v.move_in_charge_mode,
          late_penalty_rate: v.penalty_on ? toMoneyString(v.late_penalty_rate) : null,
          ...(v.penalty_on && graceCheck(v.late_penalty_grace_days) ? { late_penalty_grace_days: Number(v.late_penalty_grace_days) } : {}),
          invoice_number_format: v.invoice_number_format.trim(), account_number_format: v.account_number_format.trim(),
          // Both or neither: clearing both removes the opening balance.
          opening_cash_balance: v.opening_cash_balance.trim() ? toSignedMoneyString(v.opening_cash_balance) : null,
          opening_cash_date: v.opening_cash_balance.trim() ? v.opening_cash_date : null,
          // Only HR companies show these fields; for the rest they are left out so the stored values stay.
          ...(hrEnabled
            ? { kra_pin: v.kra_pin.trim().toUpperCase() || null, nssf_employer_number: v.nssf_employer_number.trim() || null, sha_employer_code: v.sha_employer_code.trim() || null }
            : {}),
        },
      }),
    onSuccess: (c) => {
      qc.setQueryData(['company'], c)
      // the cashflow statement's opening and closing cash depend on the opening balance
      void qc.invalidateQueries({ queryKey: ['reports'] })
      notifyOk('Settings saved')
    },
    onError: (e) => {
      if ((e as { code?: string }).code === 'invalid_kra_pin') form.setFieldError('kra_pin', friendlyError(e))
      else notifyError(e)
    },
  })

  const header = (
    <PageHeader title="Company settings" />
  )
  if (isError)
    return (
      <>
        {header}
        <Alert color="red" variant="light">
          Could not load the company settings. Refresh the page to try again.
        </Alert>
      </>
    )
  if (isLoading || !data)
    return (
      <>
        {header}
        <Skeleton height={320} radius="md" />
      </>
    )
  const ro = !canEdit
  const content = (
      <Stack gap="lg">
        {ro && (
          <Alert color="gray" variant="light">
            Only company admins can change these settings.
          </Alert>
        )}
        <SectionCard title="Logo" description="Printed on invoices and shown in the tenant portal. PNG or JPEG.">
          <Logo version={logoVersion.data ?? 0} canEdit={canEdit} />
        </SectionCard>
        <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Save company settings?', confirm: 'Save settings', onConfirm: () => save.mutate(v) }))}>
          <Stack gap="lg">
            <SectionCard title="Contact details">
              <Stack gap="md">
                <TextInput label="Company name" disabled={ro} {...form.getInputProps('name')} />
                <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
                  <TextInput label="Email" disabled={ro} {...form.getInputProps('email')} />
                  <TextInput label="Phone" disabled={ro} {...form.getInputProps('phone')} />
                  <TextInput label="P.O. Box" disabled={ro} {...form.getInputProps('po_box')} />
                  <TextInput label="Address" disabled={ro} {...form.getInputProps('address')} />
                </SimpleGrid>
              </Stack>
            </SectionCard>
            <SectionCard title="M-Pesa" description="PayBill numbers tenants pay into. Both print on invoices and in the tenant portal.">
              <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
                <TextInput label="PayBill" description="Rent and charges, paid with the account number" inputMode="numeric" disabled={ro} {...form.getInputProps('paybill')} />
                <TextInput label="Token PayBill" description="Prepaid electricity tokens" inputMode="numeric" disabled={ro} {...form.getInputProps('token_paybill')} />
              </SimpleGrid>
            </SectionCard>
            <SectionCard title="Numbering" description="Write {n} where the running number goes. Changing a format only affects numbers issued from now on.">
              <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
                <TextInput
                  label="Invoice number format"
                  description={example(form.values.invoice_number_format, 1001) ?? 'For example INV{n}KE'}
                  disabled={ro}
                  {...form.getInputProps('invoice_number_format')}
                />
                <TextInput
                  label="Account number format"
                  description={example(form.values.account_number_format, 1001) ?? 'For example A{n}'}
                  disabled={ro}
                  {...form.getInputProps('account_number_format')}
                />
              </SimpleGrid>
            </SectionCard>
            <SectionCard title="Billing">
              <Stack gap="md">
                <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="md">
                  <TextInput
                    label="Water rate (KSh per unit)"
                    inputMode="decimal"
                    disabled={ro}
                    styles={{ input: { fontVariantNumeric: 'tabular-nums' } }}
                    {...form.getInputProps('water_rate')}
                  />
                  <NumberInput label="Billing day" min={1} max={28} clampBehavior="none" allowDecimal={false} disabled={ro} {...form.getInputProps('billing_day')} />
                  <NumberInput label="Due day" min={1} max={28} clampBehavior="none" allowDecimal={false} disabled={ro} {...form.getInputProps('due_day')} />
                </SimpleGrid>
                <Input.Wrapper label="Move-in charge">
                  <SegmentedControl
                    fullWidth
                    disabled={ro}
                    data={[{ value: 'prorated', label: 'Pro-rated' }, { value: 'full', label: 'Full month' }]}
                    {...form.getInputProps('move_in_charge_mode')}
                  />
                </Input.Wrapper>
              </Stack>
            </SectionCard>
            <SectionCard title="Late payment penalty">
              <Stack gap="md">
                <Switch
                  label="Charge a late payment penalty"
                  description={`Charged automatically on rent still unpaid at the end of the due day (the ${ordinal(Number(form.values.due_day) || 1)}). Only months due on or after the day you switch this on are charged.`}
                  disabled={ro}
                  {...form.getInputProps('penalty_on', { type: 'checkbox' })}
                />
                {data?.late_penalty_since && (
                  <Text size="sm" c="dimmed">
                    Charging since {formatDate(data.late_penalty_since)}
                  </Text>
                )}
                {form.values.penalty_on && (
                  <SimpleGrid cols={{ base: 1, sm: 2 }}>
                    <TextInput
                      label="Penalty rate (%)"
                      inputMode="decimal"
                      disabled={ro}
                      styles={{ input: { fontVariantNumeric: 'tabular-nums' } }}
                      {...form.getInputProps('late_penalty_rate')}
                    />
                    <TextInput
                      label="Days to wait before charging"
                      inputMode="numeric"
                      disabled={ro}
                      description={chargeDayText(form.values.due_day, form.values.late_penalty_grace_days)}
                      styles={{ input: { fontVariantNumeric: 'tabular-nums' } }}
                      {...form.getInputProps('late_penalty_grace_days')}
                    />
                  </SimpleGrid>
                )}
              </Stack>
            </SectionCard>
            <SectionCard title="Opening cash balance" description="The cash you held at the start of a day. The cashflow report adds the money moved since then to show opening and closing cash. Leave both empty to show net movement only.">
              <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
                <TextInput
                  label="Opening cash balance"
                  description="KSh"
                  inputMode="decimal"
                  disabled={ro}
                  styles={{ input: { fontVariantNumeric: 'tabular-nums' } }}
                  {...form.getInputProps('opening_cash_balance')}
                />
                <DateInput label="At the start of" description="Cash in hand and at the bank at the start of this day, before that day's receipts and payments." valueFormat="D MMM YYYY" maxDate={todayISO()} clearable disabled={ro} {...form.getInputProps('opening_cash_date')} />
              </SimpleGrid>
            </SectionCard>
            {hrEnabled && (
              <SectionCard title="Statutory numbers" description="Printed on the monthly returns summary and on P9s. They are not written into the upload files.">
                <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="md">
                  <TextInput label="KRA PIN" description="11 characters, like A123456789Z" disabled={ro} {...form.getInputProps('kra_pin')} />
                  <TextInput label="NSSF employer number" disabled={ro} {...form.getInputProps('nssf_employer_number')} />
                  <TextInput label="SHA employer code" disabled={ro} {...form.getInputProps('sha_employer_code')} />
                </SimpleGrid>
              </SectionCard>
            )}
            {canEdit && (
              <Group justify="flex-end">
                <Button type="submit" loading={save.isPending}>
                  Save
                </Button>
              </Group>
            )}
          </Stack>
        </form>
      </Stack>
  )
  return (
    <>
      {header}
      {showSalary ? (
        <Tabs value={tab} onChange={(v) => v && setTab(v)} keepMounted={false}>
          <Tabs.List mb="md">
            <Tabs.Tab value="company">Company</Tabs.Tab>
            <Tabs.Tab value="salary">Salary scale</Tabs.Tab>
          </Tabs.List>
          <Tabs.Panel value="company">{content}</Tabs.Panel>
          <Tabs.Panel value="salary">
            <SalaryScaleTab />
          </Tabs.Panel>
        </Tabs>
      ) : (
        content
      )}
    </>
  )
}
