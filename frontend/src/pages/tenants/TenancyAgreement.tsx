import { confirmAction } from '../../ui/confirm'
import { Button, FileButton, Group, Stack, Text } from '@mantine/core'
import { modals } from '@mantine/modals'
import { IconEye, IconFileUpload, IconReplace, IconTrash } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useRef, useState } from 'react'
import { api } from '../../api/client'
import type { TenancyOut } from '../../api/types'
import { formatDate } from '../../dates'
import { notifyError, notifyOk } from '../../lib'
import { SectionCard } from '../../ui'
import { PdfPreviewModal } from '../../ui/PdfPreviewModal'
import { AGREEMENT_ACCEPT, agreementFileError, agreementPath, agreementUploadError, fileSize, uploadAgreement } from './agreement'
import { usePermissions } from '../../auth/permissions'

/** The tenancy agreement: View (preview before download), Replace and Remove, or Upload. */
export function TenancyAgreementCard({ tenancy }: { tenancy: TenancyOut }) {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const [viewing, setViewing] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const resetPicker = useRef<() => void>(null)
  const doc = tenancy.agreement
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ['tenant', tenancy.tenant_id] })
    void qc.invalidateQueries({ queryKey: ['tenancy', tenancy.id] })
  }

  const upload = useMutation({
    mutationFn: (file: File) => uploadAgreement(tenancy.id, file),
    onSuccess: () => {
      setError(null)
      refresh()
      notifyOk(doc ? 'Agreement replaced' : 'Agreement uploaded')
    },
    onError: (err) => setError(agreementUploadError(err)),
  })
  const remove = useMutation({
    mutationFn: () => api(agreementPath(tenancy.id), { method: 'DELETE' }),
    onSuccess: () => {
      refresh()
      notifyOk('Agreement removed')
    },
    onError: notifyError,
  })

  const choose = (file: File | null) => {
    resetPicker.current?.() // the same file can be picked again after a failure
    if (!file) return
    const tooBig = agreementFileError(file)
    if (tooBig) setError(tooBig)
    else confirmAction({ title: 'Attach this file as the tenancy agreement?', confirm: 'Attach agreement', onConfirm: () => upload.mutate(file) })
  }
  const confirmRemove = () =>
    modals.openConfirmModal({
      title: 'Remove the agreement?',
      children: <Text size="sm">{doc?.filename} will be deleted from this tenancy.</Text>,
      labels: { confirm: 'Remove agreement', cancel: 'Cancel' },
      confirmProps: { color: 'red' },
      onConfirm: () => remove.mutate(),
    })

  const picker = (label: string, icon: typeof IconFileUpload) => {
    if (!can('tenants.manage')) return null
    const Icon = icon
    return (
      <FileButton accept={AGREEMENT_ACCEPT} onChange={choose} resetRef={resetPicker}>
        {(props) => (
          <Button variant="default" size="xs" leftSection={<Icon size={14} stroke={2} />} loading={upload.isPending} {...props}>
            {label}
          </Button>
        )}
      </FileButton>
    )
  }

  return (
    <SectionCard
      title="Tenancy agreement"
      description="The signed agreement, as a PDF or a photo (PNG or JPEG), up to 10 MB."
      actions={
        doc ? (
          <>
            <Button variant="default" size="xs" leftSection={<IconEye size={14} stroke={2} />} onClick={() => setViewing(true)}>
              View
            </Button>
            {picker('Replace', IconReplace)}
            {can('tenants.manage') && (
              <Button variant="default" size="xs" color="red" leftSection={<IconTrash size={14} stroke={2} />} loading={remove.isPending} onClick={confirmRemove}>
                Remove
              </Button>
            )}
          </>
        ) : (
          picker('Upload agreement', IconFileUpload)
        )
      }
    >
      <Stack gap={4}>
        {doc ? (
          <Group gap="xs" wrap="wrap">
            <Text fw={600} style={{ overflowWrap: 'anywhere' }}>
              {doc.filename}
            </Text>
            <Text size="sm" c="dimmed">
              {fileSize(doc.size)} · uploaded {formatDate(doc.uploaded_at)}
            </Text>
          </Group>
        ) : (
          <Text size="sm" c="dimmed">
            No agreement attached.
          </Text>
        )}
        {error && (
          <Text size="sm" c="red" role="alert">
            {error}
          </Text>
        )}
      </Stack>
      {doc && <PdfPreviewModal opened={viewing} onClose={() => setViewing(false)} title="Tenancy agreement" path={agreementPath(tenancy.id)} filename={doc.filename} />}
    </SectionCard>
  )
}
