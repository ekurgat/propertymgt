import { ActionIcon, Alert, Button, Group, Modal, Skeleton, Text, Tooltip } from '@mantine/core'
import { IconDownload, IconExternalLink, IconFileTypePdf, IconPhoto, IconRefresh } from '@tabler/icons-react'
import { useEffect, useState } from 'react'
import { apiBlob } from '../api/client'
import type { BlobResult } from '../api/client'
import { friendlyError } from '../pages/auth/errors'
import { fallbackPdfName, pdfPath } from './pdf'
import { useIsPhone } from './useIsPhone'

/** The outcome of one fetch, tagged with the request it answers; any other request reads as loading. */
type PdfResult = { request: string } & ({ status: 'ready'; url: string; name: string; image: boolean } | { status: 'error'; message: string })

export interface PdfPreviewModalProps {
  opened: boolean
  onClose: () => void
  /** Report name: the modal title and the basis of the fallback filename. */
  title: string
  /** API path of the PDF, with `format=pdf` already on it (see `pdfPath`). A path that serves a
   *  PNG or JPEG (e.g. a scanned agreement) is shown as an image. */
  path: string
  /** Download name when the server sends no Content-Disposition filename. */
  filename?: string
  /** Fetches the file instead of a GET of `path` (a generated table export). Keep it stable
   *  (useCallback); `path` still identifies the request. */
  load?: () => Promise<BlobResult>
}

/**
 * A large in-page PDF viewer: fetches the PDF through the api client (session cookie, refresh,
 * error codes), shows it in an iframe from a blob URL (an image response in an img instead),
 * and offers Download and Open in new tab.
 * The blob URL is revoked when the modal closes or the path changes.
 */
export function PdfPreviewModal({ opened, onClose, title, path, filename, load }: PdfPreviewModalProps) {
  const phone = useIsPhone()
  const [result, setResult] = useState<PdfResult | null>(null)
  const [attempt, setAttempt] = useState(0)
  const request = `${path}#${attempt}`

  useEffect(() => {
    if (!opened) return
    let cancelled = false
    let url: string | null = null
    ;(load ? load() : apiBlob(path))
      .then(({ blob, filename: served }) => {
        if (cancelled) return
        const image = blob.type === 'image/png' || blob.type === 'image/jpeg'
        // Some servers send a generic type; the iframe only renders inline as application/pdf.
        const shown = image || blob.type === 'application/pdf' ? blob : new Blob([blob], { type: 'application/pdf' })
        url = URL.createObjectURL(shown)
        setResult({ request, status: 'ready', url, name: served ?? filename ?? fallbackPdfName(title), image })
      })
      .catch((err: unknown) => {
        if (!cancelled) setResult({ request, status: 'error', message: friendlyError(err) })
      })
    return () => {
      cancelled = true
      if (url) URL.revokeObjectURL(url)
    }
  }, [opened, path, request, filename, title, load])

  // A result for an earlier request (or a closed modal) is stale: its URL has been revoked.
  const state = opened && result?.request === request ? result : { status: 'loading' as const }

  const ready = state.status === 'ready' ? state : null
  // Closing revokes the URL (effect cleanup), so forget the result with it.
  const close = () => {
    setResult(null)
    onClose()
  }
  const frameHeight = phone ? 'calc(100dvh - 76px)' : 'calc(100vh - 160px)'
  const downloadLabel = ready?.image ? 'Download' : 'Download PDF'
  const TitleIcon = ready?.image ? IconPhoto : IconFileTypePdf

  return (
    <Modal.Root opened={opened} onClose={close} size="90%" fullScreen={phone} centered={!phone}>
      <Modal.Overlay />
      <Modal.Content>
        <Modal.Header py="xs">
          <Group gap={8} wrap="nowrap" miw={0} style={{ flex: 1 }}>
            <TitleIcon size={18} stroke={1.75} aria-hidden />
            <Modal.Title style={{ overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{title}</Modal.Title>
          </Group>
          <Group gap="xs" wrap="nowrap">
            {ready &&
              (phone ? (
                <>
                  <Tooltip label={downloadLabel}>
                    <ActionIcon component="a" href={ready.url} download={ready.name} variant="default" size="lg" aria-label={downloadLabel}>
                      <IconDownload size={16} stroke={2} />
                    </ActionIcon>
                  </Tooltip>
                  <Tooltip label="Open in new tab">
                    <ActionIcon component="a" href={ready.url} target="_blank" rel="noopener" variant="default" size="lg" aria-label="Open in new tab">
                      <IconExternalLink size={16} stroke={2} />
                    </ActionIcon>
                  </Tooltip>
                </>
              ) : (
                <>
                  <Button component="a" href={ready.url} target="_blank" rel="noopener" variant="default" size="xs" leftSection={<IconExternalLink size={14} stroke={2} />}>
                    Open in new tab
                  </Button>
                  <Button component="a" href={ready.url} download={ready.name} size="xs" leftSection={<IconDownload size={14} stroke={2} />}>
                    {downloadLabel}
                  </Button>
                </>
              ))}
            <Modal.CloseButton aria-label="Close preview" />
          </Group>
        </Modal.Header>
        <Modal.Body p={0}>
          {state.status === 'loading' && (
            <div role="status" aria-label="Loading preview" style={{ padding: 'var(--mantine-spacing-md)' }}>
              <Skeleton height={`calc(${frameHeight} - 32px)`} radius="sm" />
            </div>
          )}
          {state.status === 'error' && (
            <Alert color="red" variant="light" m="md" title="Could not load the file">
              <Text size="sm" mb="sm">
                {state.message}
              </Text>
              <Button size="xs" variant="default" leftSection={<IconRefresh size={14} stroke={2} />} onClick={() => setAttempt((n) => n + 1)}>
                Try again
              </Button>
            </Alert>
          )}
          {ready &&
            (ready.image ? (
              <div style={{ height: frameHeight, overflow: 'auto', textAlign: 'center' }}>
                <img alt={title} src={ready.url} style={{ maxWidth: '100%', height: 'auto' }} />
              </div>
            ) : (
              <iframe title={`${title} PDF`} src={ready.url} style={{ display: 'block', width: '100%', height: frameHeight, border: 0 }} />
            ))}
        </Modal.Body>
      </Modal.Content>
    </Modal.Root>
  )
}

export interface PdfPreviewButtonProps {
  /** API path of the report without `format`; the button adds `format=pdf` (see `isPdfPath`). */
  path: string
  /** `path` already returns a PDF (e.g. `/invoices/7/pdf`): don't add `format=pdf`. */
  isPdfPath?: boolean
  title: string
  filename?: string
  label?: string
  /** Accessible name when the visible label alone is ambiguous (e.g. "PDF" in a table row). */
  ariaLabel?: string
  variant?: 'default' | 'filled' | 'subtle' | 'light'
  size?: 'xs' | 'sm' | 'md'
}

/** "Preview PDF": a button that opens the PdfPreviewModal; downloading happens from the modal. */
export function PdfPreviewButton({
  path, isPdfPath = false, title, filename, label = 'Preview PDF', ariaLabel, variant = 'default', size = 'xs',
}: PdfPreviewButtonProps) {
  const [opened, setOpened] = useState(false)
  return (
    <>
      <Button variant={variant} size={size} leftSection={<IconFileTypePdf size={14} stroke={2} />} onClick={() => setOpened(true)} aria-label={ariaLabel}>
        {label}
      </Button>
      <PdfPreviewModal opened={opened} onClose={() => setOpened(false)} title={title} path={isPdfPath ? path : pdfPath(path)} filename={filename} />
    </>
  )
}
