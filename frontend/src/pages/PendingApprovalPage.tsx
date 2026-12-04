import { Button, Text } from '@mantine/core'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { AuthShell } from './auth/AuthShell'

export function PendingApprovalPage({ status = 'pending' }: { status?: 'pending' | 'suspended' }) {
  const { logout } = useAuth()
  const navigate = useNavigate()
  return (
    <AuthShell title={status === 'suspended' ? 'Access suspended' : 'Awaiting approval'}>
      <Text size="sm">
        {status === 'suspended'
          ? "This company's TenMS access is suspended. Contact TenMS support."
          : 'Your company has been registered and is waiting for approval. We will email you as soon as it is active.'}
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
