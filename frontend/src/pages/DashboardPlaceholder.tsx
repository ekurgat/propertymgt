import { IconLayoutDashboard } from '@tabler/icons-react'
import { EmptyState, PageHeader, SectionCard } from '../ui'

export function DashboardPlaceholder() {
  return (
    <>
      <PageHeader title="Dashboard" />
      <SectionCard>
        <EmptyState
          icon={<IconLayoutDashboard size={20} stroke={1.75} />}
          title="Dashboard — coming in a later release"
        />
      </SectionCard>
    </>
  )
}
