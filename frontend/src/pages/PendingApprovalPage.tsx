import { Button, Text } from '@mantine/core'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { AuthShell } from './auth/AuthShell'

const TITLES = { pending: 'Awaiting approval', suspended: 'Access suspended', no_access: 'No company access' }
const BODIES = {
  pending: 'Your company has been registered and is waiting for approval. We will email you as soon as it is active.',
  suspended: "This company's TenMS access is suspended. Contact TenMS support.",
  no_access: "You don't have access to any company. Ask your company admin to invite you.",
}

export function PendingApprovalPage({ status = 'pending' }: { status?: 'pending' | 'suspended' | 'no_access' }) {
  const { logout } = useAuth()
  const navigate = useNavigate()
  return (
    <AuthShell title={TITLES[status]}>
      <Text size="sm">
        {BODIES[status]}
      </Text>
      <Button
        variant="light"
        onClick={async () => {
          await logout()
          navigate('/login')
        }}
      >
        Sign out
      </Button>
    </AuthShell>
  )
}
