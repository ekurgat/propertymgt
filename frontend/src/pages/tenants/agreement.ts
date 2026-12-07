import { api, ApiError } from '../../api/client'
import type { TenancyAgreement } from '../../api/types'
import { friendlyError } from '../auth/errors'

export const AGREEMENT_ACCEPT = 'application/pdf,image/png,image/jpeg'
export const MAX_AGREEMENT_BYTES = 10 * 1024 * 1024
export const AGREEMENT_NOT_UPLOADED = 'Tenant enrolled, but the agreement was not uploaded — add it from the tenancy page.'
const TOO_LARGE = 'The agreement is too large. The limit is 10 MB.'

/** A reason to refuse the chosen file before uploading it, or null. */
export function agreementFileError(file: File): string | null {
  return file.size > MAX_AGREEMENT_BYTES ? TOO_LARGE : null
}

/** The message for a failed agreement upload (the shared 413 text names another limit). */
export function agreementUploadError(err: unknown): string {
  return err instanceof ApiError && err.code === 'file_too_large' ? TOO_LARGE : friendlyError(err)
}

/** Attach or replace the tenancy's agreement (multipart, CSRF header from the api client). */
export function uploadAgreement(tenancyId: number, file: File): Promise<TenancyAgreement> {
  const fd = new FormData()
  fd.append('file', file)
  return api<TenancyAgreement>(`/tenancies/${tenancyId}/agreement`, { method: 'PUT', body: fd })
}

export function agreementPath(tenancyId: number): string {
  return `/tenancies/${tenancyId}/agreement`
}

/** "1.2 MB" / "340 KB" */
export function fileSize(bytes: number): string {
  if (bytes >= 1024 * 1024) return `${(bytes / (1024 * 1024)).toFixed(1)} MB`
  return `${Math.max(1, Math.round(bytes / 1024))} KB`
}
