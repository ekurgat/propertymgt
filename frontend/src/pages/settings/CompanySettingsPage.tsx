import { Alert, Button, FileButton, Group, Image, Input, NumberInput, SegmentedControl, SimpleGrid, Skeleton, Stack, Text, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { api } from '../../api/client'
import type { Company } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { PageHeader, SectionCard } from '../../ui'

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
        <FileButton accept="image/png,image/jpeg" onChange={(f) => f && upload.mutate(f)}>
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
  const { me } = useAuth()
  const qc = useQueryClient()
  const canEdit = me?.companies.find((c) => c.id === me.active_company_id)?.role === 'company_admin'
  const { data, isLoading } = useQuery({ queryKey: ['company'], queryFn: () => api<Company>('/company') })
  const logoVersion = useQuery({ queryKey: ['company-logo'], queryFn: () => Date.now(), staleTime: Infinity })
  const form = useForm({
    initialValues: {
      name: '', email: '', phone: '', po_box: '', address: '', paybill: '', token_paybill: '',
      water_rate: '', billing_day: 1 as number | string, due_day: 1 as number | string,
      move_in_charge_mode: 'prorated' as string,
    },
    validate: {
      name: (v) => (v.trim() ? null : 'Name is required'),
      water_rate: (v) => (toMoneyString(v) ? null : 'Enter an amount like 150 or 150.50'),
      billing_day: dayCheck,
      due_day: dayCheck,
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
        },
      }),
    onSuccess: (c) => {
      qc.setQueryData(['company'], c)
      notifyOk('Settings saved')
    },
    onError: notifyError,
  })

  const header = (
    <PageHeader title="Company settings" description="Your details as they print on invoices and the tenant portal, and the rules for each month's billing." />
  )
  if (isLoading || !data)
    return (
      <>
        {header}
        <Skeleton height={320} radius="md" maw={760} />
      </>
    )
  const ro = !canEdit
  return (
    <>
      {header}
      <Stack maw={760} gap="lg">
        {ro && (
          <Alert color="gray" variant="light">
            Only company admins can change these settings.
          </Alert>
        )}
        <SectionCard title="Logo" description="Printed on invoices and shown in the tenant portal. PNG or JPEG.">
          <Logo version={logoVersion.data ?? 0} canEdit={canEdit} />
        </SectionCard>
        <form onSubmit={form.onSubmit((v) => save.mutate(v))}>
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
            <SectionCard title="M-Pesa" description="PayBill numbers tenants pay into.">
              <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
                <TextInput label="Paybill" disabled={ro} {...form.getInputProps('paybill')} />
                <TextInput label="Token paybill" disabled={ro} {...form.getInputProps('token_paybill')} />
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
    </>
  )
}
