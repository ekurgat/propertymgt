import { confirmAction } from '../../ui/confirm'
import { Alert, Button, Group, Select, SimpleGrid, Skeleton, Stack, Tabs, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { api } from '../../api/client'
import { toVehiclesIn, vehicleErrors, type VehicleDraft } from './vehicles'
import { VehiclesEditor } from './VehiclesEditor'
import type { TenancyOut, TenantDetail } from '../../api/types'
import { formatDate } from '../../dates'
import { notifyError, notifyOk } from '../../lib'
import { Money, PageHeader, SectionCard, StatCard, StatusBadge } from '../../ui'
import { toCents } from '../../format'
import { InvoicesTab, PaymentsTab, StatementTab, WaterTab } from './TenancyRecords'
import { TenancyTab } from './TenancyTab'
import { RecordPaymentModal } from '../payments/PaymentModals'
import { IconCash, IconDroplet, IconFileInvoice, IconHash, IconHome, IconId, IconKey, IconMail, IconPhone, IconReceipt, IconReportMoney } from '@tabler/icons-react'
import { initials } from '../../layout/text'
import { usePermissions } from '../../auth/permissions'

const PROFILE_FIELDS = ['title', 'full_name', 'email', 'phone', 'id_number', 'emergency_name', 'emergency_phone'] as const
type Profile = Record<(typeof PROFILE_FIELDS)[number], string> & { vehicles: VehicleDraft[] }

const toProfile = (t: TenantDetail): Profile => ({
  ...(Object.fromEntries(PROFILE_FIELDS.map((f) => [f, t[f] ?? ''])) as Record<(typeof PROFILE_FIELDS)[number], string>),
  vehicles: (t.vehicles ?? []).map((v) => ({ ...v })),
})

function DetailsTab({ tenant }: { tenant: TenantDetail }) {
  const qc = useQueryClient()
  const form = useForm<Profile>({
    initialValues: toProfile(tenant),
    validate: (v) => ({
      full_name: v.full_name.trim() ? null : 'Full name is required',
      email: !v.email.trim() || /^\S+@\S+\.\S+$/.test(v.email.trim()) ? null : 'Enter a valid email',
      ...vehicleErrors(v.vehicles),
    }),
  })
  const { setValues, resetDirty } = form
  useEffect(() => {
    setValues(toProfile(tenant))
    resetDirty()
  }, [tenant, setValues, resetDirty])
  const save = useMutation({
    mutationFn: (v: Profile) =>
      api<TenantDetail>(`/tenants/${tenant.id}`, {
        method: 'PATCH',
        json: {
          ...Object.fromEntries(PROFILE_FIELDS.map((f) => [f, f === 'full_name' ? v[f].trim() : v[f].trim() || null])),
          vehicles: toVehiclesIn(v.vehicles),
        },
      }),
    onSuccess: (t) => {
      qc.setQueryData(['tenant', tenant.id], t)
      void qc.invalidateQueries({ queryKey: ['tenants'] })
      notifyOk('Tenant details saved')
    },
    onError: notifyError,
  })
  return (
    <SectionCard title="Tenant details" description="Contact details shown on invoices and used for the tenant portal invitation, and the tenant's vehicles.">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Save tenant details?', confirm: 'Save details', onConfirm: () => save.mutate(v) }))}>
        <Stack gap="md">
          <Group gap="md" align="flex-start" wrap="nowrap" maw={640}>
            <Select label="Title" data={['Mr', 'Mrs', 'Ms', 'Miss', 'Dr']} clearable w={110} {...form.getInputProps('title')} value={form.values.title || null} onChange={(t) => form.setFieldValue('title', t ?? '')} />
            <TextInput label="Full name" required style={{ flex: 1 }} {...form.getInputProps('full_name')} />
          </Group>
          <SimpleGrid cols={{ base: 1, sm: 3 }}>
            <TextInput label="Phone" inputMode="tel" {...form.getInputProps('phone')} />
            <TextInput label="Email" type="email" {...form.getInputProps('email')} />
            <TextInput label="ID or passport number" {...form.getInputProps('id_number')} />
            <TextInput label="Emergency contact name" {...form.getInputProps('emergency_name')} />
            <TextInput label="Emergency contact phone" inputMode="tel" {...form.getInputProps('emergency_phone')} />
          </SimpleGrid>
          <VehiclesEditor value={form.values.vehicles} onChange={(next) => form.setFieldValue('vehicles', next)} errors={form.errors} />
          <Group justify="flex-end">
            <Button type="submit" loading={save.isPending} disabled={!form.isDirty()}>
              Save details
            </Button>
          </Group>
        </Stack>
      </form>
    </SectionCard>
  )
}

function balanceTone(t: TenancyOut): { tone: 'default' | 'debit' | 'credit'; hint: string } {
  const c = toCents(t.balance)
  if (c > 0) return { tone: 'debit', hint: 'Owed by the tenant' }
  if (c < 0) return { tone: 'credit', hint: 'In credit' }
  return { tone: 'default', hint: 'Settled' }
}

const tenancyLabel = (t: TenancyOut) =>
  `${t.unit_label} · ${t.property_name} (${formatDate(t.start_date)} to ${t.end_date ? formatDate(t.end_date) : 'now'})`

export function TenantDetailPage() {
  const { can } = usePermissions()
  const id = Number(useParams().id)
  const [picked, setPicked] = useState<number | null>(null)
  const [tab, setTab] = useState<string | null>('tenancy')
  const [paying, setPaying] = useState(false)
  const { data: tenant, isError, isLoading } = useQuery({ queryKey: ['tenant', id], queryFn: () => api<TenantDetail>(`/tenants/${id}`) })

  if (isError)
    return (
      <>
        <PageHeader title="Tenant" back={{ to: '/tenants', label: 'Tenants' }} />
        <Alert color="red" variant="light">
          Tenant not found.
        </Alert>
      </>
    )

  const tenancies = tenant?.tenancies ?? []
  const tenancy = tenancies.find((t) => t.id === picked) ?? tenancies.find((t) => t.status === 'active') ?? tenancies[0]
  const name = tenant ? [tenant.title, tenant.full_name].filter(Boolean).join(' ') : null
  const bal = tenancy && balanceTone(tenancy)

  return (
    <div className="tenms-dense">
      <PageHeader
        back={{ to: '/tenants', label: 'Tenants' }}
        title={name ?? <Skeleton height={28} width={240} radius="sm" />}
        lead={
          tenant && (
            <span className="tenms-avatar tenms-avatar-lg" aria-hidden>
              {initials(tenant.full_name)}
            </span>
          )
        }
        description={
          tenant && (
            <span className="tenms-meta">
              {tenancy && (
                <span>
                  <IconHome size={14} stroke={1.75} aria-hidden />
                  {tenancy.unit_label}, {tenancy.property_name}
                </span>
              )}
              {tenancy && (
                <span>
                  <IconHash size={14} stroke={1.75} aria-hidden />
                  Account {tenancy.account_number}
                </span>
              )}
              {tenant.phone && (
                <span>
                  <IconPhone size={14} stroke={1.75} aria-hidden />
                  {tenant.phone}
                </span>
              )}
              {tenant.email && (
                <span>
                  <IconMail size={14} stroke={1.75} aria-hidden />
                  {tenant.email}
                </span>
              )}
            </span>
          )
        }
        actions={
          <>
            {tenancies.length > 1 && (
              <Select
                aria-label="Tenancy"
                allowDeselect={false}
                w={320}
                maw="100%"
                value={tenancy ? String(tenancy.id) : null}
                onChange={(v) => setPicked(Number(v))}
                data={tenancies.map((t) => ({ value: String(t.id), label: tenancyLabel(t) }))}
              />
            )}
            {tenancy && can('payments.record') && (
              <Button leftSection={<IconCash size={16} stroke={2} />} onClick={() => setPaying(true)}>
                Record payment
              </Button>
            )}
          </>
        }
      />
      {isLoading && <Skeleton height={88} mb="md" />}
      {tenancy && bal && (
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md" mb="md">
          <StatCard label="Balance" value={<Money value={tenancy.balance} kind="balance" />} tone={bal.tone} hint={bal.hint} />
          <StatCard label="Monthly rent" value={<Money value={tenancy.monthly_rent} />} hint={tenancy.charges.length ? `Plus ${tenancy.charges.length} recurring charge${tenancy.charges.length > 1 ? 's' : ''}` : 'No recurring charges'} />
          <StatCard
            label="Deposit held"
            value={<Money value={tenancy.deposit_held} />}
            hint={<>of <Money value={tenancy.deposit_amount} /> charged</>}
            progress={toCents(tenancy.deposit_amount) > 0 ? { value: Math.max(0, Math.min(100, (toCents(tenancy.deposit_held) / toCents(tenancy.deposit_amount)) * 100)), color: 'brand', label: 'Share of the deposit charged that is held' } : undefined}
          />
          <StatCard
            label="Tenancy"
            value={<StatusBadge status={tenancy.status} />}
            hint={tenancy.status === 'active' ? `Since ${formatDate(tenancy.start_date)}` : `Ended ${tenancy.end_date ? formatDate(tenancy.end_date) : ''}`}
          />
        </SimpleGrid>
      )}
      {tenant && (
        <Tabs value={tenancy ? tab : 'details'} onChange={setTab} keepMounted={false}>
          <Tabs.List mb="sm" style={{ flexWrap: 'wrap' }}>
            <Tabs.Tab value="details" leftSection={<IconId size={16} stroke={1.75} aria-hidden />}>
              Details
            </Tabs.Tab>
            <Tabs.Tab value="tenancy" disabled={!tenancy} leftSection={<IconKey size={16} stroke={1.75} aria-hidden />}>
              Tenancy
            </Tabs.Tab>
            <Tabs.Tab value="statement" disabled={!tenancy} leftSection={<IconReportMoney size={16} stroke={1.75} aria-hidden />}>
              Statement
            </Tabs.Tab>
            <Tabs.Tab value="invoices" disabled={!tenancy} leftSection={<IconFileInvoice size={16} stroke={1.75} aria-hidden />}>
              Invoices
            </Tabs.Tab>
            <Tabs.Tab value="payments" disabled={!tenancy} leftSection={<IconReceipt size={16} stroke={1.75} aria-hidden />}>
              Payments
            </Tabs.Tab>
            <Tabs.Tab value="water" disabled={!tenancy} leftSection={<IconDroplet size={16} stroke={1.75} aria-hidden />}>
              Water
            </Tabs.Tab>
          </Tabs.List>
          <Tabs.Panel value="details">
            <DetailsTab tenant={tenant} />
          </Tabs.Panel>
          {tenancy && (
            <>
              <Tabs.Panel value="tenancy">
                <TenancyTab tenant={tenant} tenancy={tenancy} />
              </Tabs.Panel>
              <Tabs.Panel value="statement">
                <StatementTab tenancyId={tenancy.id} />
              </Tabs.Panel>
              <Tabs.Panel value="invoices">
                <InvoicesTab tenancyId={tenancy.id} />
              </Tabs.Panel>
              <Tabs.Panel value="payments">
                <PaymentsTab tenancyId={tenancy.id} />
              </Tabs.Panel>
              <Tabs.Panel value="water">
                <WaterTab tenancyId={tenancy.id} />
              </Tabs.Panel>
            </>
          )}
        </Tabs>
      )}
      {paying && tenant && tenancy && (
        <RecordPaymentModal
          tenancy={{
            tenancyId: tenancy.id,
            label: `${tenant.full_name} · ${tenancy.account_number}`,
            amount: toCents(tenancy.balance) > 0 ? tenancy.balance : undefined,
          }}
          onClose={() => setPaying(false)}
        />
      )}
    </div>
  )
}
