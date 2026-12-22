import { IconLock } from '@tabler/icons-react'
import type { ReactNode } from 'react'
import { Navigate } from 'react-router-dom'
import type { PermissionKey } from '../api/types'
import { EmptyState, PageHeader, SectionCard } from '../ui'
import { usePermissions } from './permissions'

/**
 * Shows a back-office page only to those who hold `perm` (or any one of them, given a list). Others see a short "no access"
 * panel, or are sent to `redirect` when given (the dashboard sends them to Properties, which
 * every staff member can open).
 */
export function RequirePerm({ perm, redirect, children }: { perm: PermissionKey | PermissionKey[]; redirect?: string; children: ReactNode }) {
  const { can, ready } = usePermissions()
  if (!ready) return null
  if ([perm].flat().some(can)) return <>{children}</>
  if (redirect) return <Navigate to={redirect} replace />
  return (
    <>
      <PageHeader title="No access" />
      <SectionCard>
        <EmptyState
          icon={<IconLock size={20} stroke={1.75} />}
          title="Your role does not include this page"
          description="Ask a company admin to change your role's permissions if you need it."
        />
      </SectionCard>
    </>
  )
}
