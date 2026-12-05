import { Alert, Anchor, Button, PasswordInput, Stack, Text } from '@mantine/core'
import { useForm } from '@mantine/form'
import { useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api } from '../../api/client'
import { AuthShell } from './AuthShell'
import { friendlyError } from './errors'

export function ResetPasswordPage() {
  const { token = '' } = useParams()
  const [done, setDone] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const form = useForm({
    initialValues: { password: '' },
    validate: { password: (v) => (v.length >= 8 ? null : 'Password must be at least 8 characters') },
  })

  const submit = form.onSubmit(async (values) => {
    setError(null)
    setBusy(true)
    try {
      await api('/auth/password-reset/confirm', {
        method: 'POST',
        json: { token, new_password: values.password },
      })
      setDone(true)
    } catch (e) {
      setError(friendlyError(e, 'reset'))
    } finally {
      setBusy(false)
    }
  })

  return (
    <AuthShell title="Set a new password">
      {done ? (
        <Alert color="green" variant="light">
          Your password has been updated. You can now sign in.
        </Alert>
      ) : (
        <form onSubmit={submit} noValidate>
          <Stack gap="sm">
            {error && (
              <Alert color="red" variant="light">
                {error}
              </Alert>
            )}
            <PasswordInput
              label="New password"
              description="At least 8 characters"
              autoComplete="new-password"
              {...form.getInputProps('password')}
            />
            <Button type="submit" loading={busy} fullWidth>
              Update password
            </Button>
          </Stack>
        </form>
      )}
      <Text size="sm" ta="center">
        <Anchor component={Link} to="/login">
          Back to sign in
        </Anchor>
      </Text>
    </AuthShell>
  )
}
