import { ActionIcon, Alert, Anchor, Button, Group, Modal, PasswordInput, Stack, Text, TextInput, UnstyledButton } from '@mantine/core'
import { useForm } from '@mantine/form'
import { IconDots } from '@tabler/icons-react'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import { useAuth } from '../../auth/AuthProvider'
import { homePath } from '../../auth/home'
import { AuthShell } from './AuthShell'
import { friendlyError } from './errors'

/** Seeded demo account that can fill the sign-in form. The server lists these in local dev only. */
interface DemoAccount {
  key: string
  label: string
  email: string
  password: string
}

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
  const demo = useQuery({
    queryKey: ['demo-accounts'],
    queryFn: () => api<DemoAccount[]>('/auth/demo-accounts'),
    retry: false,
    staleTime: Infinity,
  })
  const demoAccounts = Array.isArray(demo.data) ? demo.data : []
  const [demoOpen, setDemoOpen] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const form = useForm({
    initialValues: { email: '', password: '' },
    validate: {
      email: (v) => (v.trim() ? null : 'Enter your email'),
      password: (v) => (v ? null : 'Enter your password'),
    },
  })

  const submit = form.onSubmit(async (values) => {
    setError(null)
    setBusy(true)
    try {
      const me = await login(values.email.trim(), values.password)
      navigate(homePath(me), { replace: true })
    } catch (e) {
      setError(friendlyError(e))
    } finally {
      setBusy(false)
    }
  })

  const fillDemo = (account: DemoAccount) => {
    form.setValues({ email: account.email, password: account.password })
    form.clearErrors()
    setError(null)
    setDemoOpen(false)
  }

  return (
    <AuthShell title="TenMS">
      <form onSubmit={submit} noValidate>
        <Stack gap="md">
          {error && (
            <Alert color="red" variant="light">
              {error}
            </Alert>
          )}
          <TextInput label="Email" type="email" autoComplete="username" placeholder="you@company.com" {...form.getInputProps('email')} />
          <Stack gap={6}>
            <PasswordInput label="Password" autoComplete="current-password" placeholder="Enter your password" {...form.getInputProps('password')} />
            <Group justify="flex-end">
              <Anchor component={Link} to="/forgot-password" size="sm">
                Forgot password?
              </Anchor>
            </Group>
          </Stack>
          <Button type="submit" loading={busy} fullWidth size="md">
            Sign in
          </Button>
          <Text size="sm" ta="center" c="dimmed">
            New company?{' '}
            <Anchor component={Link} to="/signup">
              Create an account
            </Anchor>
          </Text>
          {demoAccounts.length > 0 && (
            <Group justify="center">
              <ActionIcon
                variant="subtle"
                color="gray"
                aria-label="Use a demo account"
                title="Demo accounts"
                onClick={() => setDemoOpen(true)}
              >
                <IconDots size={18} />
              </ActionIcon>
            </Group>
          )}
        </Stack>
      </form>
      <Modal opened={demoOpen} onClose={() => setDemoOpen(false)} title="Demo accounts" centered size="sm">
        <Stack gap="xs">
          <Text size="sm" c="dimmed">
            Pick an account to fill in the sign-in form.
          </Text>
          {demoAccounts.map((a) => (
            <UnstyledButton
              key={a.key}
              onClick={() => fillDemo(a)}
              aria-label={`Use ${a.label} demo account`}
              p="sm"
              style={{ border: '1px solid var(--mantine-color-default-border)', borderRadius: 'var(--mantine-radius-md)' }}
            >
              <Text size="sm" fw={600}>
                {a.label}
              </Text>
              <Text size="xs" c="dimmed" truncate>
                {a.email}
              </Text>
            </UnstyledButton>
          ))}
        </Stack>
      </Modal>
    </AuthShell>
  )
}
