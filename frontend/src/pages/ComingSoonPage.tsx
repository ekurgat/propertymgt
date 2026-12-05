import { IconHourglass } from '@tabler/icons-react'
import { EmptyState, PageHeader, SectionCard } from '../ui'

/** Placeholder for back-office sections that are linked from the rail but not built yet. */
export function ComingSoonPage({ title }: { title: string }) {
  return (
    <>
      <PageHeader title={title} />
      <SectionCard>
        <EmptyState
          icon={<IconHourglass size={20} stroke={1.75} />}
          title="Coming soon"
          description={`${title} is being built and will appear here in an upcoming release.`}
        />
      </SectionCard>
    </>
  )
}
