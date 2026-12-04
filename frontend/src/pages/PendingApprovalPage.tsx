import { Button, Text } from '@mantine/core'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../auth/AuthProvider'
import { AuthShell } from './auth/AuthShell'

export function PendingApprovalPage() {
  const { logout } = useAuth()
  const navigate = useNavigate()
  return (
    <AuthShell title="Awaiting approval">
      <Text size="sm">
        Your company has been registered and is waiting for approval. We will email you as soon as it is active.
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
