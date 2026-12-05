import { Text, type TextProps } from '@mantine/core'
import { formatKsh } from '../format'

export interface MoneyProps extends Omit<TextProps, 'children'> {
  /** 2-decimal money string from the API, e.g. "19000.00" or "-500.00". Never a float. */
  value: string
  /**
   * amount (default): negatives print in the debit colour with a minus sign.
   * balance: positive = owed (ink); negative = credit, printed as "KSh 500.00 CR" in the credit colour.
   */
  kind?: 'amount' | 'balance'
  /** Inline inside running text instead of a block. */
  inline?: boolean
}

/** A KSh figure on the tabular grid. Right-align it in tables via NumTd. */
export function Money({ value, kind = 'amount', inline = true, ...rest }: MoneyProps) {
  const trimmed = value.trim()
  const signed = trimmed.startsWith('-')
  const negative = signed && /[1-9]/.test(trimmed)
  let label = formatKsh(signed && !negative ? trimmed.slice(1) : trimmed)
  let tone: 'debit' | 'credit' | undefined
  if (kind === 'balance' && negative) {
    label = `${formatKsh(trimmed.slice(1))} CR`
    tone = 'credit'
  } else if (negative) {
    tone = 'debit'
  }
  return (
    <Text component="span" inherit={inline && !rest.size} className="tenms-money" data-tone={tone} {...rest}>
      {label}
    </Text>
  )
}
