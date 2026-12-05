import { Alert, Button, Center, Loader, PasswordInput, Stack, Text, TextInput } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { api } from '../../api/client'
import type { InvitationOut, MeOut } from '../../api/types'
import { useAuth } from '../../auth/AuthProvider'
import { homePath } from '../../auth/home'
import { AuthShell } from './AuthShell'
import { friendlyError } from './errors'

export function AcceptInvitePage() {
  const { token = '' } = useParams()
  const { setMe } = useAuth()
  const navigate = useNavigate()
  const [invite, setInvite] = useState<InvitationOut | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const form = useForm({
    initialValues: { full_name: '', password: '' },
    validate: {
      full_name: (v) => (invite && !invite.account_exists && !v.trim() ? 'Enter your full name' : null),
      password: (v) =>
        !v ? 'Enter a password' : invite && !invite.account_exists && v.length < 8 ? 'Password must be at least 8 characters' : null,
    },
  })

  useEffect(() => {
    api<InvitationOut>(`/invitations/${encodeURIComponent(token)}`)
      .then((inv) => {
        setInvite(inv)
        if (inv.full_name) form.setFieldValue('full_name', inv.full_name)
      })
      .catch((e) => setLoadError(friendlyError(e)))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [token])

  const submit = form.onSubmit(async (values) => {
    if (!invite) return
    setError(null)
    setBusy(true)
    try {
      const body = invite.account_exists
        ? { password: values.password }
        : { full_name: values.full_name.trim(), password: values.password }
      const me = await api<MeOut>(`/invitations/${encodeURIComponent(token)}/accept`, { method: 'POST', json: body })
      setMe(me)
      navigate(homePath(me), { replace: true })
    } catch (e) {
      setError(friendlyError(e))
    } finally {
      setBusy(false)
    }
  })

  if (loadError) {
    return (
      <AuthShell title="Invitation">
        <Alert color="red" variant="light">
          {loadError}
        </Alert>
        <Button component={Link} to="/login" variant="light">
          Go to sign in
        </Button>
      </AuthShell>
    )
  }
  if (!invite) {
    return (
      <Center h="100vh">
        <Loader />
      </Center>
    )
  }

  return (
    <AuthShell
      title={`Join ${invite.company_name}`}
      subtitle={
        invite.account_exists
          ? `Enter your TenMS password to join ${invite.company_name}.`
          : `Set up your account to join ${invite.company_name}.`
      }
    >
      <form onSubmit={submit} noValidate>
        <Stack gap="sm">
          <Text size="sm">
            Invited as <b>{invite.email}</b>
          </Text>
          {error && (
            <Alert color="red" variant="light">
              {error}
            </Alert>
          )}
          {!invite.account_exists && <TextInput label="Full name" {...form.getInputProps('full_name')} />}
          <PasswordInput
            label={invite.account_exists ? 'Password' : 'New password'}
            description={invite.account_exists ? undefined : 'At least 8 characters'}
            autoComplete={invite.account_exists ? 'current-password' : 'new-password'}
            {...form.getInputProps('password')}
          />
          <Button type="submit" loading={busy} fullWidth>
            {invite.account_exists ? 'Join company' : 'Create account and join'}
          </Button>
        </Stack>
      </form>
    </AuthShell>
  )
}
