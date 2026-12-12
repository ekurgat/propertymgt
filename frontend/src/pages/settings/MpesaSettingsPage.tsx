import { confirmAction } from '../../ui/confirm'
import { ActionIcon, Alert, Button, Group, Input, PasswordInput, SegmentedControl, SimpleGrid, Skeleton, Stack, Text, TextInput, Tooltip } from '@mantine/core'
import { useForm } from '@mantine/form'
import { modals } from '@mantine/modals'
import { IconCheck, IconCopy, IconPlugConnected, IconRefresh } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { ApiError, api } from '../../api/client'
import type { MpesaCallback, MpesaConfig, MpesaEnvironment, MpesaRegisterOut } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { formatDateTime } from '../../dates'
import { toSignedMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, Money, PageHeader, RowKey, SectionCard, StatusBadge, TableSkeleton, type DataColumn } from '../../ui'
import { friendlyError } from '../auth/errors'
import { copyText } from '../portal/portal'

const CALLBACK_ERRORS: Record<string, string> = {
  invalid_amount: 'The amount is not valid',
  invalid_trans_time: 'The transaction time is not valid',
  invalid_callback: 'No transaction ID',
}

/** Why a callback made no payment, for the list. */
const callbackNote = (c: MpesaCallback) =>
  c.status === 'duplicate'
    ? 'Already recorded'
    : c.status === 'failed'
      ? `${CALLBACK_ERRORS[c.error ?? ''] ?? 'Could not be processed'}: enter it by hand`
      : c.error
        ? `${CALLBACK_ERRORS[c.error] ?? c.error}: held in Unmatched at the time received`
        : null

function CopyField({ label, value }: { label: string; value: string }) {
  const [copied, setCopied] = useState(false)
  useEffect(() => {
    if (!copied) return
    const t = setTimeout(() => setCopied(false), 2000)
    return () => clearTimeout(t)
  }, [copied])
  return (
    <TextInput
      label={label}
      value={value}
      readOnly
      onFocus={(e) => e.currentTarget.select()}
      rightSection={
        <Tooltip label={copied ? 'Copied' : `Copy ${label.toLowerCase()}`} withArrow={false}>
          <ActionIcon variant="subtle" color="gray" aria-label={copied ? `${label} copied` : `Copy ${label.toLowerCase()}`} onClick={() => void copyText(value).then(setCopied)}>
            {copied ? <IconCheck size={16} stroke={1.75} /> : <IconCopy size={16} stroke={1.75} />}
          </ActionIcon>
        </Tooltip>
      }
    />
  )
}

const callbackColumns: DataColumn<MpesaCallback>[] = [
  { key: 'trans', label: 'Transaction', render: (c) => <RowKey>{c.trans_id ?? 'No ID'}</RowKey> },
  { key: 'received', label: 'Received', render: (c) => formatDateTime(c.received_at) },
  { key: 'account', label: 'Account', render: (c) => c.account?.trim() || <Dash /> },
  {
    key: 'amount',
    label: 'Amount',
    numeric: true,
    render: (c) => {
      const m = c.amount ? toSignedMoneyString(c.amount) : null
      return m ? <Money value={m} /> : (c.amount ?? <Dash />)
    },
  },
  {
    key: 'status',
    label: 'Status',
    render: (c) => {
      const note = callbackNote(c)
      return (
        <Stack gap={2} align="flex-start">
          <Group gap={4}>
            <StatusBadge status={c.status} />
            {c.payment_status && <StatusBadge status={c.payment_status} />}
          </Group>
          {note && (
            <Text size="xs" c={c.status === 'failed' ? 'red' : 'dimmed'}>
              {note}
            </Text>
          )}
        </Stack>
      )
    },
  },
]

function RecentCallbacks() {
  const { data, isLoading } = useQuery({ queryKey: ['mpesa-callbacks'], queryFn: () => api<MpesaCallback[]>('/company/mpesa/callbacks') })
  return (
    <SectionCard title="Recent callbacks" description="The last 50 payments Safaricom sent, newest first. Matched ones are on the tenant's account; the rest wait in Payments › Unmatched." flush>
      {isLoading || !data ? (
        <TableSkeleton rows={3} cols={5} />
      ) : data.length === 0 ? (
        <EmptyState title="No callbacks yet" description="Payments into your PayBill appear here once the URLs are registered." />
      ) : (
        <DataTable nowrap={false} caption="Recent M-Pesa callbacks" columns={callbackColumns} rows={data} rowKey={(c) => c.id} />
      )}
    </SectionCard>
  )
}

function Registration({ config }: { config: MpesaConfig }) {
  const qc = useQueryClient()
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null)
  const register = useMutation({
    mutationFn: () => api<MpesaRegisterOut>('/company/mpesa/register', { method: 'POST' }),
    onSuccess: (out) => {
      const { message, ...cfg } = out
      qc.setQueryData(['mpesa'], cfg)
      setResult({ ok: true, text: `Safaricom accepted the URLs: ${message}` })
    },
    onError: (err) => {
      const daraja = err instanceof ApiError && typeof err.extra.message === 'string' ? ` Safaricom said: ${err.extra.message}` : ''
      setResult({ ok: false, text: friendlyError(err) + daraja })
    },
  })
  const rotate = useMutation({
    mutationFn: () => api<MpesaConfig>('/company/mpesa/rotate-token', { method: 'POST' }),
    onSuccess: (cfg) => {
      qc.setQueryData(['mpesa'], cfg)
      setResult(null)
      notifyOk('New callback URLs issued. Register them now.')
    },
    onError: notifyError,
  })
  const confirmRotate = () =>
    modals.openConfirmModal({
      title: 'Issue new callback URLs?',
      children: (
        <Text size="sm">
          The current URLs stop working immediately: payments Safaricom sends to them are refused until you register the new URLs. Do this if the URLs may have leaked.
        </Text>
      ),
      labels: { confirm: 'Issue new URLs', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => rotate.mutate(),
    })
  if (!config.confirmation_url || !config.validation_url) return null
  return (
    <SectionCard
      title="Callback URLs"
      description="Safaricom sends each PayBill payment here. Register them once, and again after changing the shortcode or environment or issuing new URLs."
      actions={
        <>
          <Button variant="default" leftSection={<IconRefresh size={16} stroke={2} />} loading={rotate.isPending} onClick={confirmRotate}>
            New URLs
          </Button>
          <Button variant="default" leftSection={<IconPlugConnected size={16} stroke={2} />} loading={register.isPending} onClick={() => confirmAction({ title: 'Register the callback URLs with Safaricom?', confirm: 'Register URLs', onConfirm: () => register.mutate() })}>
            Register URLs
          </Button>
        </>
      }
    >
      <Stack gap="md">
        <CopyField label="Confirmation URL" value={config.confirmation_url} />
        <CopyField label="Validation URL" value={config.validation_url} />
        <Text size="sm" c="dimmed">
          {config.registered_at ? `Registered ${formatDateTime(config.registered_at)}.` : 'Not registered yet: register these URLs so payments arrive.'} Keep these URLs private: anyone with them can post payments to your account.
        </Text>
        {result && (
          <Alert color={result.ok ? 'teal' : 'red'} variant="light" role="status">
            {result.text}
          </Alert>
        )}
      </Stack>
    </SectionCard>
  )
}

export function MpesaSettingsPage() {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const isAdmin = can('settings.mpesa')
  const { data, isLoading } = useQuery({ queryKey: ['mpesa'], queryFn: () => api<MpesaConfig>('/company/mpesa'), enabled: isAdmin })
  const form = useForm({
    initialValues: { shortcode: '', environment: 'sandbox' as MpesaEnvironment, consumer_key: '', consumer_secret: '' },
    validate: {
      shortcode: (v) => (/^\d{5,10}$/.test(v.trim()) ? null : 'Enter the 5 to 10 digit PayBill shortcode'),
      consumer_key: (v) => (v.trim() || data?.consumer_key_set ? null : 'Enter the consumer key'),
      consumer_secret: (v) => (v.trim() || data?.consumer_secret_set ? null : 'Enter the consumer secret'),
    },
  })
  const { setValues, resetDirty } = form
  useEffect(() => {
    if (!data) return
    // The key and secret are never sent back: their fields start empty.
    const v = { shortcode: data.shortcode ?? '', environment: data.environment, consumer_key: '', consumer_secret: '' }
    setValues(v)
    resetDirty(v)
  }, [data, setValues, resetDirty])

  const save = useMutation({
    mutationFn: (v: typeof form.values) =>
      api<MpesaConfig>('/company/mpesa', {
        method: 'PUT',
        json: {
          shortcode: v.shortcode.trim(),
          environment: v.environment,
          // blank keeps the saved value
          ...(v.consumer_key.trim() ? { consumer_key: v.consumer_key.trim() } : {}),
          ...(v.consumer_secret.trim() ? { consumer_secret: v.consumer_secret.trim() } : {}),
        },
      }),
    onSuccess: (cfg) => {
      qc.setQueryData(['mpesa'], cfg)
      notifyOk('M-Pesa settings saved')
    },
    onError: notifyError,
  })

  const header = (
    <PageHeader
      title="M-Pesa"
    />
  )
  if (!isAdmin)
    return (
      <>
        {header}
        <Alert color="gray" variant="light">
          Your role does not include the M-Pesa connection. Ask a company admin if you need it.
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
  const saved = 'Saved. Leave blank to keep it'
  return (
    <>
      {header}
      <Stack gap="lg">
        <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Save M-Pesa settings?', confirm: 'Save settings', onConfirm: () => save.mutate(v) }))}>
          <SectionCard title="Daraja app" description="From your app on developer.safaricom.co.ke. The key and secret are stored encrypted and never shown again.">
            <Stack gap="md">
              <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
                <TextInput label="Shortcode" description="Your PayBill number" inputMode="numeric" {...form.getInputProps('shortcode')} />
                <Input.Wrapper label="Environment" description="Sandbox for testing with Safaricom's test credentials">
                  <SegmentedControl
                    fullWidth
                    data={[{ value: 'sandbox', label: 'Sandbox' }, { value: 'production', label: 'Production' }]}
                    {...form.getInputProps('environment')}
                  />
                </Input.Wrapper>
                <TextInput label="Consumer key" autoComplete="off" placeholder={data.consumer_key_set ? saved : undefined} {...form.getInputProps('consumer_key')} />
                <PasswordInput
                  label="Consumer secret"
                  autoComplete="new-password"
                  placeholder={data.consumer_secret_set ? saved : undefined}
                  {...form.getInputProps('consumer_secret')}
                />
              </SimpleGrid>
              <Group justify="flex-end">
                <Button type="submit" loading={save.isPending}>
                  Save
                </Button>
              </Group>
            </Stack>
          </SectionCard>
        </form>
        <Registration config={data} />
        {data.configured && <RecentCallbacks />}
      </Stack>
    </>
  )
}
