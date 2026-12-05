import { ActionIcon, Group, Text, Tooltip, CopyButton } from '@mantine/core'
import { IconCheck, IconCopy } from '@tabler/icons-react'
import type { ReactNode } from 'react'

/** One label: value pair in a `dl.tenms-stack-pairs`. */
export function Pair({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="tenms-stack-pair">
      <dt>{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

/** A value a tenant types into M-Pesa (PayBill, account number), with a copy button beside it. */
export function CopyValue({ value, label }: { value: string; label: string }) {
  return (
    <Group gap={4} wrap="nowrap" justify="flex-end">
      <Text span className="tenms-rowkey" fz="md" style={{ fontVariantNumeric: 'tabular-nums' }}>
        {value}
      </Text>
      <CopyButton value={value} timeout={2000}>
        {({ copied, copy }) => (
          <Tooltip label={copied ? 'Copied' : `Copy ${label}`} withArrow={false} position="left">
            <ActionIcon className="tenms-tap" size="lg" onClick={copy} aria-label={copied ? `${label} copied` : `Copy ${label}`}>
              {copied ? <IconCheck size={18} stroke={1.75} /> : <IconCopy size={18} stroke={1.75} />}
            </ActionIcon>
          </Tooltip>
        )}
      </CopyButton>
    </Group>
  )
}
