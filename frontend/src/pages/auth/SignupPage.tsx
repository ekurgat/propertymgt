import { Alert, Anchor, Button, PasswordInput, Stack, Text, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import type { MeOut } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { AuthShell } from './AuthShell'
import { friendlyError } from './errors'

export function SignupPage() {
  const { setMe } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const form = useForm({
    initialValues: { company_name: '', full_name: '', email: '', phone: '', password: '' },
    validate: {
      company_name: (v) => (v.trim() ? null : 'Enter your company name'),
      full_name: (v) => (v.trim() ? null : 'Enter your full name'),
      email: (v) => (/^\S+@\S+\.\S+$/.test(v) ? null : 'Enter a valid email'),
      phone: (v) => (v.trim() ? null : 'Enter your phone number'),
      password: (v) => (v.length >= 8 ? null : 'Password must be at least 8 characters'),
    },
  })

  const submit = form.onSubmit(async (values) => {
    setError(null)
    setBusy(true)
    try {
      const me = await api<MeOut>('/signup', { method: 'POST', json: values })
      setMe(me)
      navigate('/pending', { replace: true })
    } catch (e) {
      setError(friendlyError(e))
    } finally {
      setBusy(false)
    }
  })

  return (
    <AuthShell title="Create your company" subtitle="Start managing properties with TenMS.">
      <form onSubmit={submit} noValidate>
        <Stack gap="sm">
          {error && (
            <Alert color="red" variant="light">
              {error}
            </Alert>
          )}
          <TextInput label="Company name" {...form.getInputProps('company_name')} />
          <TextInput label="Your full name" autoComplete="name" {...form.getInputProps('full_name')} />
          <TextInput label="Email" type="email" autoComplete="email" {...form.getInputProps('email')} />
          <TextInput label="Phone" type="tel" autoComplete="tel" {...form.getInputProps('phone')} />
          <PasswordInput
            label="Password"
            description="At least 8 characters"
            autoComplete="new-password"
            {...form.getInputProps('password')}
          />
          <Button type="submit" loading={busy} fullWidth>
            Create account
          </Button>
          <Text size="sm" ta="center">
            Already have an account?{' '}
            <Anchor component={Link} to="/login">
              Sign in
            </Anchor>
          </Text>
        </Stack>
      </form>
    </AuthShell>
  )
}
