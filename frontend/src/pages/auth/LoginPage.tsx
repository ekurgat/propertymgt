import { Alert, Anchor, Badge, Box, Button, Card, Group, PasswordInput, Stack, Text, TextInput, Title } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../../auth/AuthProvider'
import { friendlyError } from './errors'

const FEATURES = ['Rent & invoices', 'Water billing', 'M-Pesa payments']

export function LoginPage() {
  const { login } = useAuth()
  const navigate = useNavigate()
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
      await login(values.email.trim(), values.password)
      navigate('/properties', { replace: true })
    } catch (e) {
      setError(friendlyError(e))
    } finally {
      setBusy(false)
    }
  })

  return (
    <Box
      mih="100vh"
      style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', justifyContent: 'center', gap: 48 }}
      p="xl"
    >
      <Stack gap="md" maw={480} style={{ flex: '1 1 320px' }}>
        <Text fw={800} size="2rem" c="blue">
          TenMS
        </Text>
        <Text tt="uppercase" fw={600} size="xs" c="dimmed" style={{ letterSpacing: '0.12em' }}>
          Property operations
        </Text>
        <Title order={1} lh={1.15}>
          Rent, utilities and tenants, all in one place.
        </Title>
        <Group gap="xs">
          {FEATURES.map((f) => (
            <Badge key={f} variant="light" size="lg">
              {f}
            </Badge>
          ))}
        </Group>
      </Stack>
      <Card withBorder shadow="sm" padding="xl" w="100%" maw={420} style={{ flex: '1 1 320px' }}>
        <form onSubmit={submit} noValidate>
          <Stack gap="md">
            <Title order={3}>Sign in</Title>
            {error && (
              <Alert color="red" variant="light">
                {error}
              </Alert>
            )}
            <TextInput label="Email" type="email" autoComplete="username" {...form.getInputProps('email')} />
            <PasswordInput label="Password" autoComplete="current-password" {...form.getInputProps('password')} />
            <Anchor component={Link} to="/forgot-password" size="sm">
              Forgot password?
            </Anchor>
            <Button type="submit" loading={busy} fullWidth>
              Sign in
            </Button>
            <Text size="sm" ta="center">
              New company?{' '}
              <Anchor component={Link} to="/signup">
                Create an account
              </Anchor>
            </Text>
          </Stack>
        </form>
      </Card>
    </Box>
  )
}
