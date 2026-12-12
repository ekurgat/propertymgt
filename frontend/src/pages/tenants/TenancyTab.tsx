import { confirmAction } from '../../ui/confirm'
import { Box, Button, Group, Modal, SegmentedControl, Stack, Text, TextInput } from '@mantine/core'
import { DateInput } from '@mantine/dates'
import { useForm } from '@mantine/form'
import { IconCash, IconDoorExit, IconMailForward, IconReceiptRefund } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { api } from '../../api/client'
import type { EndOut, TenancyOut, TenantDetail } from '../../api/types'
import { formatDate, todayISO } from '../../dates'
import { formatKsh, fromCents, toCents, toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { Money, SectionCard } from '../../ui'
import { chargeErrors, toChargesIn, toDraft, type ChargeDraft } from './chargeDrafts'
import { ChargesEditor } from './charges'
import { MoveOutChargesSection } from './MoveOutCharges'
import { TenancyAgreementCard } from './TenancyAgreement'
import { pendingCharges, useMoveOutCharges } from './moveOutQueries'
import { usePermissions } from '../../auth/permissions'

const KSH = (
  <Text size="xs" c="dimmed">
    KSh
  </Text>
)

function Pair({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="tenms-stack-pair">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function useInvalidateTenant(tenantId: number, tenancyId: number) {
  const qc = useQueryClient()
  return () => {
    void qc.invalidateQueries({ queryKey: ['tenant', tenantId] })
    void qc.invalidateQueries({ queryKey: ['tenancy', tenancyId] })
    void qc.invalidateQueries({ queryKey: ['tenants'] })
    void qc.invalidateQueries({ queryKey: ['invoices'] })
    // ending a tenancy frees its unit
    void qc.invalidateQueries({ queryKey: ['units'] })
    void qc.invalidateQueries({ queryKey: ['properties'] })
  }
}

function TermsForm({ tenancy }: { tenancy: TenancyOut }) {
  const invalidate = useInvalidateTenant(tenancy.tenant_id, tenancy.id)
  const form = useForm<{ monthly_rent: string; charges: ChargeDraft[] }>({
    initialValues: { monthly_rent: tenancy.monthly_rent, charges: tenancy.charges.map(toDraft) },
    validate: (v) => ({
      monthly_rent: toMoneyString(v.monthly_rent) ? null : 'Enter an amount like 19000',
      ...chargeErrors(v.charges),
    }),
  })
  const { setValues, resetDirty } = form
  // Load the terms when another tenancy is shown, and after a save (onSuccess). A background
  // refetch of the same tenancy must not wipe unsaved edits.
  const loadedId = useRef<number | null>(null)
  useEffect(() => {
    if (loadedId.current === tenancy.id) return
    loadedId.current = tenancy.id
    const values = { monthly_rent: tenancy.monthly_rent, charges: tenancy.charges.map(toDraft) }
    setValues(values)
    resetDirty(values)
  }, [tenancy, setValues, resetDirty])

  const save = useMutation({
    mutationFn: (v: typeof form.values) =>
      api<TenancyOut>(`/tenancies/${tenancy.id}`, {
        method: 'PATCH',
        json: { monthly_rent: toMoneyString(v.monthly_rent), charges: toChargesIn(v.charges) },
      }),
    onSuccess: (saved) => {
      invalidate()
      const values = { monthly_rent: saved.monthly_rent, charges: saved.charges.map(toDraft) }
      setValues(values)
      resetDirty(values)
      notifyOk('Rent and charges saved. They apply from the next billing run.')
    },
    onError: notifyError,
  })

  return (
    <SectionCard title="Rent and recurring charges" description="Changes apply from the next billing run. Issued invoices are not changed.">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Save rent and charges?', confirm: 'Save changes', onConfirm: () => save.mutate(v) }))}>
        <Stack gap="md">
          <TextInput label="Monthly rent" required inputMode="decimal" leftSection={KSH} leftSectionWidth={44} maw={240} {...form.getInputProps('monthly_rent')} />
          <ChargesEditor value={form.values.charges} onChange={(c) => form.setFieldValue('charges', c)} errors={form.errors} />
          <Group justify="flex-end">
            <Button type="submit" loading={save.isPending} disabled={!form.isDirty()}>
              Save changes
            </Button>
          </Group>
        </Stack>
      </form>
    </SectionCard>
  )
}

type Settlement = 'deduct' | 'tenant_pays'

/** Balance + pending charges, less the deposit when it is deducted: what is left to settle
 *  (before any final water bill). */
function SettlementSummary({ tenancy, chargesTotal, settlement, status }: { tenancy: TenancyOut; chargesTotal: string; settlement: Settlement; status: 'pending' | 'error' | 'success' }) {
  if (status === 'pending') {
    return (
      <Text size="sm" c="dimmed" role="status">
        Loading move-out charges…
      </Text>
    )
  }
  const deducted = settlement === 'deduct' ? toCents(tenancy.deposit_held) : 0
  const result = toCents(tenancy.balance) + toCents(chargesTotal) - deducted
  return (
    <Box role="group" aria-label="Settlement summary">
      <dl className="tenms-stack-pairs">
        <Pair label="Current balance">
          <Money value={tenancy.balance} kind="balance" />
        </Pair>
        {status === 'success' && (
          <Pair label="Move-out charges">
            <Money value={chargesTotal} />
          </Pair>
        )}
        <Pair label="Deposit held">
          <Money value={tenancy.deposit_held} />
        </Pair>
        {status === 'success' && (
          <Pair label={result < 0 ? 'Refund due' : result > 0 ? 'Tenant owes' : 'Settled'}>
            <Money value={fromCents(Math.abs(result))} fw={600} />
          </Pair>
        )}
      </dl>
      {status === 'error' ? (
        <Text size="sm" c="red" role="alert" mt={4}>
          Could not load the move-out charges.
        </Text>
      ) : (
        <Text size="xs" c="dimmed" mt={4}>
          Before any final water bill.
        </Text>
      )}
    </Box>
  )
}

function EndTenancyModal({ tenancy, opened, onClose }: { tenancy: TenancyOut; opened: boolean; onClose: () => void }) {
  const invalidate = useInvalidateTenant(tenancy.tenant_id, tenancy.id)
  const held = toCents(tenancy.deposit_held) > 0
  const defaultSettlement: Settlement = held ? 'deduct' : 'tenant_pays'
  const charges = useMoveOutCharges(tenancy.id, opened)
  const { total: chargesTotal } = pendingCharges(charges.data)
  const form = useForm({
    initialValues: { end_date: todayISO() as string | null, final_reading: '', settlement: defaultSettlement as Settlement },
    validate: {
      end_date: (v) => (v ? null : 'Choose the move-out date'),
      final_reading: (v) => (!v.trim() || toMoneyString(v) ? null : 'Enter a reading like 1250 or 1250.5'),
    },
  })
  const { setValues: setEndValues } = form
  useEffect(() => {
    if (opened) setEndValues({ end_date: todayISO(), final_reading: '', settlement: defaultSettlement })
  }, [opened, defaultSettlement, setEndValues])
  const end = useMutation({
    mutationFn: (v: typeof form.values) =>
      api<EndOut>(`/tenancies/${tenancy.id}/end`, {
        method: 'POST',
        json: {
          end_date: v.end_date,
          ...(v.final_reading.trim() ? { final_reading: toMoneyString(v.final_reading) } : {}),
          apply_deposit: v.settlement === 'deduct',
        },
      }),
    onSuccess: (out) => {
      invalidate()
      const parts = ['Tenancy ended.']
      if (out.final_invoice_number) parts.push(`Final invoice ${out.final_invoice_number} issued.`)
      if (toCents(out.deposit_applied) > 0) parts.push(`Deposit of ${formatKsh(out.deposit_applied)} applied.`)
      notifyOk(parts.join(' '))
      onClose()
    },
    onError: notifyError,
  })
  const settlement = form.values.settlement
  return (
    <Modal opened={opened} onClose={onClose} title="End tenancy">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'End this tenancy?', confirm: 'End tenancy', danger: true, onConfirm: () => end.mutate(v) }))}>
        <Stack gap="md">
          <Text size="sm">
            Moves the tenant out of {tenancy.unit_label} and marks the unit vacant. A final water reading and any move-out charges are billed on a final invoice.
          </Text>
          <DateInput label="Move-out date" required valueFormat="D MMM YYYY" minDate={tenancy.start_date} data-autofocus {...form.getInputProps('end_date')} />
          <TextInput label="Final water reading" inputMode="decimal" rightSection={<Text size="xs" c="dimmed">m³</Text>} description="Optional. Leave blank to skip the final water bill." {...form.getInputProps('final_reading')} />
          <Stack gap={6}>
            <Text size="sm" fw={500} id={`settlement-${tenancy.id}`}>
              Settling the charges
            </Text>
            <SegmentedControl
              aria-labelledby={`settlement-${tenancy.id}`}
              fullWidth
              disabled={!held}
              data={[
                { value: 'deduct', label: 'Deduct from the deposit' },
                { value: 'tenant_pays', label: 'Tenant pays the charges' },
              ]}
              {...form.getInputProps('settlement')}
            />
            <Text size="xs" c="dimmed">
              {!held
                ? 'No deposit is held for this tenancy, so the tenant pays the charges.'
                : settlement === 'deduct'
                  ? 'The whole deposit held is credited on the final invoice. Any credit left over is paid back with Refund.'
                  : 'The deposit stays held. Once the tenant has paid, use Apply deposit and then Refund to return it.'}
            </Text>
          </Stack>
          <SettlementSummary tenancy={tenancy} chargesTotal={chargesTotal} settlement={settlement} status={charges.status} />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" color="red" loading={end.isPending}>
              End tenancy now
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

function RefundModal({ tenancy, opened, onClose }: { tenancy: TenancyOut; opened: boolean; onClose: () => void }) {
  const invalidate = useInvalidateTenant(tenancy.tenant_id, tenancy.id)
  const creditCents = Math.max(0, -toCents(tenancy.balance))
  const credit = creditCents > 0 ? fromCents(creditCents) : ''
  const form = useForm({
    initialValues: { amount: credit, reason: '' },
    validate: {
      amount: (v) =>
        !toMoneyString(v) || toCents(v) <= 0
          ? 'Enter an amount greater than zero'
          : toCents(v) > creditCents
            ? `A refund can be at most the credit of ${formatKsh(fromCents(creditCents))}`
            : null,
      reason: (v) => (v.trim() ? null : 'Say why the money was paid back'),
    },
  })
  const { setValues } = form
  useEffect(() => {
    if (opened) setValues({ amount: credit, reason: '' })
  }, [opened, credit, setValues])
  const refund = useMutation({
    mutationFn: (v: typeof form.values) =>
      api(`/tenancies/${tenancy.id}/refund`, { method: 'POST', json: { amount: toMoneyString(v.amount), reason: v.reason.trim() } }),
    onSuccess: () => {
      invalidate()
      notifyOk('Refund recorded')
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened={opened} onClose={onClose} title="Record refund">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Record this refund?', confirm: 'Record refund', onConfirm: () => refund.mutate(v) }))}>
        <Stack gap="md">
          <Text size="sm">
            Money paid back to the tenant out of their credit of <Money value={credit || '0.00'} fw={600} />. To return a deposit, apply it to the balance first.
          </Text>
          <TextInput label="Amount" required inputMode="decimal" leftSection={KSH} leftSectionWidth={44} data-autofocus {...form.getInputProps('amount')} />
          <TextInput label="Reason" required placeholder="Credit returned by M-Pesa" {...form.getInputProps('reason')} />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={refund.isPending}>
              Record refund
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

function ApplyDepositModal({ tenancy, opened, onClose }: { tenancy: TenancyOut; opened: boolean; onClose: () => void }) {
  const invalidate = useInvalidateTenant(tenancy.tenant_id, tenancy.id)
  const heldCents = toCents(tenancy.deposit_held)
  const form = useForm({
    initialValues: { amount: tenancy.deposit_held },
    validate: {
      amount: (v) =>
        !toMoneyString(v) || toCents(v) <= 0
          ? 'Enter an amount greater than zero'
          : toCents(v) > heldCents
            ? `At most the ${formatKsh(tenancy.deposit_held)} deposit held`
            : null,
    },
  })
  const { setValues } = form
  useEffect(() => {
    if (opened) setValues({ amount: tenancy.deposit_held })
  }, [opened, tenancy.deposit_held, setValues])
  const apply = useMutation({
    mutationFn: (v: typeof form.values) => api(`/tenancies/${tenancy.id}/apply-deposit`, { method: 'POST', json: { amount: toMoneyString(v.amount) } }),
    onSuccess: () => {
      invalidate()
      notifyOk('Deposit applied to the balance')
      onClose()
    },
    onError: notifyError,
  })
  return (
    <Modal opened={opened} onClose={onClose} title="Apply deposit">
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Apply the deposit to the balance?', confirm: 'Apply deposit', onConfirm: () => apply.mutate(v) }))}>
        <Stack gap="md">
          <Text size="sm">
            Credits the deposit held (<Money value={tenancy.deposit_held} fw={600} />) to the balance. Any amount beyond what the tenant owes becomes a credit you can refund.
          </Text>
          <TextInput label="Amount" required inputMode="decimal" leftSection={KSH} leftSectionWidth={44} data-autofocus {...form.getInputProps('amount')} />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={apply.isPending}>
              Apply deposit
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

export function TenancyTab({ tenant, tenancy }: { tenant: TenantDetail; tenancy: TenancyOut }) {
  const { can } = usePermissions()
  const [ending, setEnding] = useState(false)
  const [refunding, setRefunding] = useState(false)
  const [applying, setApplying] = useState(false)
  const invite = useMutation({
    mutationFn: () => api(`/tenants/${tenant.id}/invite`, { method: 'POST' }),
    onSuccess: () => notifyOk(`Invitation sent to ${tenant.email}`),
    onError: notifyError,
  })
  const active = tenancy.status === 'active'
  const chargesTotal = fromCents(tenancy.charges.reduce((s, c) => s + toCents(c.amount), 0))

  return (
    <Stack gap="md">
      <SectionCard
        title={`${tenancy.unit_label} · ${tenancy.property_name}`}
        description={active ? `Since ${formatDate(tenancy.start_date)}` : `${formatDate(tenancy.start_date)} to ${tenancy.end_date ? formatDate(tenancy.end_date) : '—'}`}
        actions={
          <>
            {tenant.email && !tenant.has_portal_account && can('tenants.manage') && (
              <Button variant="default" size="xs" leftSection={<IconMailForward size={14} stroke={2} />} loading={invite.isPending} onClick={() => confirmAction({ title: `Send a portal invitation to ${tenant.email}?`, confirm: 'Send invitation', onConfirm: () => invite.mutate() })}>
                Invite to portal
              </Button>
            )}
            {toCents(tenancy.deposit_held) > 0 && can('tenancies.end') && (
              <Button variant="default" size="xs" leftSection={<IconReceiptRefund size={14} stroke={2} />} onClick={() => setApplying(true)}>
                Apply deposit
              </Button>
            )}
            {toCents(tenancy.balance) < 0 && can('tenancies.end') && (
              <Button variant="default" size="xs" leftSection={<IconCash size={14} stroke={2} />} onClick={() => setRefunding(true)}>
                Refund
              </Button>
            )}
            {active && can('tenancies.end') && (
              <Button variant="default" size="xs" leftSection={<IconDoorExit size={14} stroke={2} />} onClick={() => setEnding(true)}>
                End tenancy
              </Button>
            )}
          </>
        }
      >
        <dl className="tenms-facts">
          <Pair label="Account number">{tenancy.account_number}</Pair>
          <Pair label="Monthly rent">
            <Money value={tenancy.monthly_rent} />
          </Pair>
          <Pair label="Recurring charges">{tenancy.charges.length ? <Money value={chargesTotal} /> : 'None'}</Pair>
          <Pair label="Deposit charged">
            <Money value={tenancy.deposit_amount} />
          </Pair>
          <Pair label="Deposit held">
            <Money value={tenancy.deposit_held} />
          </Pair>
          <Pair label="Tenant portal">{tenant.has_portal_account ? 'Signed up' : tenant.email ? 'Not signed up' : 'No email on file'}</Pair>
        </dl>
      </SectionCard>
      <TenancyAgreementCard tenancy={tenancy} />
      {active && <TermsForm tenancy={tenancy} />}
      {active && <MoveOutChargesSection tenancy={tenancy} />}
      <EndTenancyModal tenancy={tenancy} opened={ending} onClose={() => setEnding(false)} />
      <RefundModal tenancy={tenancy} opened={refunding} onClose={() => setRefunding(false)} />
      <ApplyDepositModal tenancy={tenancy} opened={applying} onClose={() => setApplying(false)} />
    </Stack>
  )
}
