const MESSAGES: Record<string, string> = {
  invalid_credentials: 'Email or password is incorrect.',
  too_many_attempts: 'Too many attempts. Try again in 15 minutes.',
  email_taken: 'An account with this email already exists. Sign in instead.',
  invitation_not_found: 'This invitation link is not valid.',
  invitation_expired: 'This invitation has expired. Ask your administrator to send a new one.',
  invitation_used: 'This invitation has already been used.',
  password_too_short: 'Password must be at least 8 characters.',
  validation_error: 'Please check the details you entered.',
  invalid_token: 'Your session has expired. Please sign in again.',
  not_authenticated: 'Please sign in to continue.',
  csrf_failed: 'Your session could not be verified. Refresh the page and try again.',
  company_suspended: "This company's access is suspended. Contact TenMS support.",
  company_pending: 'This company is still waiting for approval.',
  not_a_member: 'You are not a member of that company.',
  membership_not_found: 'That staff member could not be found.',
  no_company: "You don't have access to any company. Ask your company admin to invite you.",
  last_admin: 'A company needs at least one active admin.',
  invalid_logo: 'Logo must be a PNG or JPEG image under 1 MB.',
  duplicate_name: 'A property with this name already exists.',
  duplicate_label: 'A unit with this label already exists in this property.',
  forbidden: 'You do not have permission to do that.',
  invalid_status: 'That company is no longer in the expected state. Refresh and try again.',
  not_found: 'That record could not be found.',
  already_member: 'That person is already a member of this company.',
  unit_not_found: 'That unit could not be found.',
  unit_occupied: 'That unit already has an active tenant.',
  duplicate_account_number: 'That account number is already in use.',
  duplicate_email: 'Another tenant already uses this email.',
  tenant_email_required: 'Add an email address for this tenant to invite them.',
  tenancy_ended: 'This tenancy has already ended.',
  end_before_start: 'The move-out date cannot be before the move-in date.',
  end_before_last_reading: 'The move-out date must be after the last billed meter reading.',
  reading_below_previous: 'The meter reading is lower than the previous reading.',
  invoice_not_draft: 'Only draft invoices can be changed.',
  reading_already_billed: 'A different reading on that date has already been billed.',
  no_previous_reading: 'There is no earlier meter reading to bill water from.',
  tenancy_overlap: "The move-in date is before the previous tenancy's move-out date.",
  reading_above_next: 'The meter reading is higher than a later reading for this unit.',
  duplicate_unit: 'Each unit can only have one reading per date.',
  run_exists: 'A billing run for that month already exists.',
  run_issued: 'This billing run has already been issued.',
  invalid_period: 'The billing period must be the first day of a month.',
  amount_required: 'Enter an amount, or both a quantity and a rate.',
  invoice_not_open: 'Only an open invoice can be voided.',
  invoice_has_payments: 'This invoice has payments against it and cannot be voided.',
  duplicate_reference: 'A payment with this reference has already been recorded.',
  invalid_amount: 'The amount must not be zero.',
  negative_amount_not_allowed: 'Only "other" and "damages" lines can be negative.',
  tenancy_has_draft: 'This tenancy has a draft invoice. Issue or remove it before voiding.',
  period_not_after_last_run: 'The billing period must be after the latest billing run.',
  reading_conflict: 'Someone saved a reading for this unit and date at the same time. Try again.',
}

/** On the password-reset page an invalid token means the emailed link, not a session. */
const RESET_MESSAGES: Record<string, string> = {
  invalid_token: 'This reset link is invalid or has expired.',
}

export function friendlyError(err: unknown, context?: 'reset'): string {
  const code = (err as { code?: string } | null)?.code
  if (context === 'reset' && code && RESET_MESSAGES[code]) return RESET_MESSAGES[code]
  return (code && MESSAGES[code]) || 'Something went wrong. Please try again.'
}
