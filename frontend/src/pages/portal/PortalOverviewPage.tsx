import { Alert, Anchor, Grid, SimpleGrid, Skeleton, Stack, Text } from '@mantine/core'
import { IconCash, IconFileInvoice, IconHome } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { api } from '../../api/client'
import type { PortalInvoiceRow, PortalOverview, PortalPayment, PortalTenancy } from '../../api/types'
import { formatDate, formatMonth, todayISO } from '../../dates'
import { toCents } from '../../format'
import { Dash, DataTable, EmptyState, Money, PageHeader, PdfPreviewButton, RowKey, SectionCard, StatCard, StatusBadge, type DataColumn } from '../../ui'
import { methodLabel, plural } from '../payments/payments'
import { balanceTone, invoiceHref, portalKeys } from './portal'
import { CopyValue, Pair } from './shared'

const openColumns: DataColumn<PortalInvoiceRow>[] = [
  { key: 'number', label: 'Invoice', render: (i) => <RowKey to={invoiceHref(i.id)}>{i.number}</RowKey> },
  { key: 'period', label: 'Month', render: (i) => formatMonth(i.period) },
  { key: 'due_on', label: 'Due', render: (i) => (i.due_on ? formatDate(i.due_on) : <Dash />) },
  { key: 'balance_due', label: 'Balance due', numeric: true, render: (i) => <Money value={i.balance_due} kind="balance" /> },
]

const paymentColumns: DataColumn<PortalPayment>[] = [
  { key: 'date', label: 'Paid', render: (p) => <RowKey>{formatDate(p.paid_at)}</RowKey> },
  { key: 'reference', label: 'Reference', render: (p) => p.reference ?? methodLabel(p.method) },
  { key: 'for_month', label: 'For month', render: (p) => (p.for_month ? formatMonth(p.for_month) : <Dash />) },
  { key: 'amount', label: 'Amount', numeric: true, render: (p) => <Money value={p.amount} /> },
]

function balanceHint(balance: string): string {
  const tone = balanceTone(balance)
  if (tone === 'debit') return 'Pay by M-Pesa to the PayBill and account number below'
  if (tone === 'credit') return 'In credit: it comes off your next invoice'
  return 'Nothing owed right now'
}

function TenancyCard({ t, companyName }: { t: PortalTenancy; companyName: string }) {
  return (
    <SectionCard title={`${t.unit_label}, ${t.property_name}`} actions={<StatusBadge status={t.status} />}>
      <dl className="tenms-stack-pairs">
        <Pair label="Property">{t.property_name}</Pair>
        <Pair label="Unit">{t.unit_label}</Pair>
        <Pair label="Monthly rent">
          <Money value={t.monthly_rent} />
        </Pair>
        <Pair label="Since">{formatDate(t.start_date)}</Pair>
        {t.end_date && <Pair label="Ended">{formatDate(t.end_date)}</Pair>}
        <Pair label="Balance">
          <Money value={t.balance} kind="arrears" />
        </Pair>
        <Pair label="M-Pesa PayBill">{t.paybill ? <CopyValue value={t.paybill} label="PayBill number" /> : <Dash />}</Pair>
        <Pair label="Account number">
          <CopyValue value={t.account_number} label="account number" />
        </Pair>
      </dl>
      <Text size="xs" c="dimmed" mt="sm">
        {t.paybill
          ? `In M-Pesa, choose Lipa na M-Pesa, PayBill, enter ${t.paybill} as the business number and ${t.account_number} as the account number.`
          : `${companyName} has not set a PayBill number yet. Ask them how to pay, and quote account ${t.account_number}.`}
      </Text>
    </SectionCard>
  )
}

export function PortalOverviewPage() {
  const { data: d, isLoading, isError } = useQuery({ queryKey: portalKeys.overview, queryFn: () => api<PortalOverview>('/portal/overview') })

  if (isError)
    return (
      <>
        <PageHeader title="Welcome" />
        <Alert color="red" variant="light">
          Could not load your tenancy. Check your connection and try again.
        </Alert>
      </>
    )
  if (isLoading || !d)
    return (
      <>
        <PageHeader title={<Skeleton height={28} width={220} radius="sm" />} />
        <Stack gap="lg">
          <Skeleton height={96} />
          <Skeleton height={280} />
        </Stack>
      </>
    )

  const { tenant, company } = d
  const active = d.tenancies.filter((t) => t.status === 'active')
  // the earliest due date among invoices that still have something to pay
  const nextDue = d.open_invoices
    .filter((i) => toCents(i.balance_due) > 0)
    .map((i) => i.due_on)
    .filter((x): x is string => Boolean(x))
    .sort()[0]
  const firstName = tenant.full_name.split(/\s+/)[0] || tenant.full_name

  return (
    <>
      <PageHeader
        title={`Welcome, ${firstName}`}
        description={`Your tenancy with ${company.name}: what you owe, your invoices and the payments that reached your account.`}
        actions={active.length > 0 ? <PdfPreviewButton path="/portal/statement" title="Statement of account" label="Statement (PDF)" size="sm" /> : undefined}
      />
      <Stack gap="lg">
        <Grid gap="lg">
          <Grid.Col span={{ base: 12, xs: 4 }}>
            <StatCard label="Balance" value={<Money value={d.balance} kind="balance" />} tone={balanceTone(d.balance)} hint={balanceHint(d.balance)} />
          </Grid.Col>
          <Grid.Col span={{ base: 6, xs: 4 }}>
            <StatCard label="Open invoices" value={d.open_invoices.length} hint={nextDue ? `${nextDue < todayISO() ? 'Overdue since' : 'Next due'} ${formatDate(nextDue)}` : 'Nothing waiting to be paid'} />
          </Grid.Col>
          <Grid.Col span={{ base: 6, xs: 4 }}>
            <StatCard
              label="Tenancies"
              value={active.length}
              hint={d.tenancies.length > active.length ? `${plural(d.tenancies.length - active.length, 'ended tenancy', 'ended tenancies')} too` : active.length ? 'Active' : 'None active'}
            />
          </Grid.Col>
        </Grid>

        <SimpleGrid cols={{ base: 1, md: 2 }} spacing="lg">
          {d.tenancies.length === 0 ? (
            <SectionCard title="Your tenancy">
              <EmptyState
                icon={<IconHome size={20} stroke={1.75} />}
                title="No tenancy yet"
                description={`${company.name} has not linked a unit to your account yet. Your rent, PayBill and account number appear here once they do.`}
              />
            </SectionCard>
          ) : (
            d.tenancies.map((t) => <TenancyCard key={t.id} t={t} companyName={company.name} />)
          )}
          <SectionCard title={company.name} description="Your property manager.">
            <dl className="tenms-stack-pairs">
              <Pair label="Phone">
                {company.phone ? (
                  <Anchor href={`tel:${company.phone.replace(/\s/g, '')}`} inherit>
                    {company.phone}
                  </Anchor>
                ) : (
                  <Dash />
                )}
              </Pair>
              <Pair label="Email">
                {company.email ? (
                  <Anchor href={`mailto:${company.email}`} inherit>
                    {company.email}
                  </Anchor>
                ) : (
                  <Dash />
                )}
              </Pair>
              {company.token_paybill && (
                <Pair label="Electricity tokens">
                  <CopyValue value={company.token_paybill} label="token PayBill number" />
                </Pair>
              )}
            </dl>
          </SectionCard>
        </SimpleGrid>

        <SectionCard
          flush
          title="Open invoices"
          actions={
            <Anchor component={Link} to="/portal/invoices" size="sm">
              All invoices
            </Anchor>
          }
        >
          {d.open_invoices.length ? (
            <DataTable caption="Open invoices" minWidth={520} rows={d.open_invoices} rowKey={(i) => i.id} columns={openColumns} />
          ) : (
            <EmptyState icon={<IconFileInvoice size={20} stroke={1.75} />} title="No open invoices" description={`When ${company.name} issues your next invoice, it appears here.`} />
          )}
        </SectionCard>

        <SectionCard
          flush
          title="Recent payments"
          actions={
            <Anchor component={Link} to="/portal/payments" size="sm">
              All payments
            </Anchor>
          }
        >
          {d.recent_payments.length ? (
            <DataTable caption="Recent payments" minWidth={520} rows={d.recent_payments} rowKey={(p) => p.id} columns={paymentColumns} />
          ) : (
            <EmptyState
              icon={<IconCash size={20} stroke={1.75} />}
              title="No payments yet"
              description="Payments to your account number appear here once they are matched to your tenancy."
            />
          )}
        </SectionCard>

        <SectionCard title="Your details" description={`Wrong or out of date? Ask ${company.name} to correct it.`}>
          <SimpleGrid cols={{ base: 1, md: 2 }} spacing="xl" verticalSpacing={4}>
            <dl className="tenms-stack-pairs">
              <Pair label="Name">{[tenant.title, tenant.full_name].filter(Boolean).join(' ')}</Pair>
              <Pair label="Email">{tenant.email ?? <Dash />}</Pair>
              <Pair label="Phone">{tenant.phone ?? <Dash />}</Pair>
            </dl>
            <dl className="tenms-stack-pairs">
              <Pair label="ID number">{tenant.id_number ?? <Dash />}</Pair>
              <Pair label="Emergency contact">{[tenant.emergency_name, tenant.emergency_phone].filter(Boolean).join(' · ') || <Dash />}</Pair>
            </dl>
          </SimpleGrid>
        </SectionCard>
      </Stack>
    </>
  )
}
