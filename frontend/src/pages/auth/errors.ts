const MESSAGES: Record<string, string> = {
  invalid_credentials: 'Email or password is incorrect.',
  too_many_attempts: 'Too many attempts. Try again in 15 minutes.',
  email_taken: 'An account with this email already exists. Sign in instead.',
  invitation_not_found: 'This invitation link is not valid.',
  invitation_expired: 'This invitation has expired. Ask your administrator to send a new one.',
  invitation_used: 'This invitation has already been used.',
  password_too_short: 'Password must be at least 8 characters.',
  validation_error: 'Please check the details you entered.',
  invalid_token: 'This reset link is invalid or has expired.',
  last_admin: 'A company needs at least one active admin.',
  invalid_logo: 'Logo must be a PNG or JPEG image under 1 MB.',
  duplicate_name: 'A property with this name already exists.',
  duplicate_label: 'A unit with this label already exists in this property.',
  forbidden: 'You do not have permission to do that.',
  invalid_status: 'That company is no longer in the expected state. Refresh and try again.',
  not_found: 'That record could not be found.',
  already_member: 'You are already a member of this company.',
}

export function friendlyError(err: unknown): string {
  const code = (err as { code?: string } | null)?.code
  return (code && MESSAGES[code]) || 'Something went wrong. Please try again.'
}
