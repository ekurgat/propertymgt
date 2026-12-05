import { ActionIcon, Group, Stack, Text, Tooltip } from '@mantine/core'
import { IconCheck, IconCopy } from '@tabler/icons-react'
import { useEffect, useState, type ReactNode } from 'react'
import { copyText } from './portal'

/** One label: value pair in a `dl.tenms-stack-pairs`. */
export function Pair({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="tenms-stack-pair">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

/**
 * A value a tenant types into M-Pesa (PayBill, account number), with a copy button beside it.
 * When the browser cannot copy, the value becomes select-all and a hint asks to press and hold.
 */
export function CopyValue({ value, label }: { value: string; label: string }) {
  const [state, setState] = useState<'idle' | 'copied' | 'failed'>('idle')
  useEffect(() => {
    if (state !== 'copied') return
    const t = setTimeout(() => setState('idle'), 2000)
    return () => clearTimeout(t)
  }, [state])
  const copy = () => void copyText(value).then((ok) => setState(ok ? 'copied' : 'failed'))
  const copied = state === 'copied'
  return (
    <Stack gap={0} align="flex-end">
      <Group gap={4} wrap="nowrap" justify="flex-end">
        <Text span className="tenms-rowkey" fz="md" style={{ fontVariantNumeric: 'tabular-nums', userSelect: state === 'failed' ? 'all' : undefined }}>
          {value}
        </Text>
        <Tooltip label={copied ? 'Copied' : `Copy ${label}`} withArrow={false} position="left">
          <ActionIcon className="tenms-tap" size="lg" onClick={copy} aria-label={copied ? `${label} copied` : `Copy ${label}`}>
            {copied ? <IconCheck size={18} stroke={1.75} /> : <IconCopy size={18} stroke={1.75} />}
          </ActionIcon>
        </Tooltip>
      </Group>
      {state === 'failed' && (
        <Text size="xs" c="dimmed" role="status">
          Press and hold to copy
        </Text>
      )}
    </Stack>
  )
}
