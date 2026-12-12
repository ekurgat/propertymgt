import { Text, type TextProps } from '@mantine/core'
import { useContext } from 'react'
import { formatKsh } from '../format'
import { BareMoneyContext } from './bareMoney'

export interface MoneyProps extends Omit<TextProps, 'children'> {
  /** 2-decimal money string from the API, e.g. "19000.00" or "-500.00". Never a float. */
  value: string
  /**
   * amount (default): negatives print in the debit colour with a minus sign.
   * balance: positive = owed (ink); negative = credit, printed as "KSh 500.00 CR" in the credit colour.
   * arrears: as balance, but an amount owed prints in the debit colour (lists where arrears must stand out).
   */
  kind?: 'amount' | 'balance' | 'arrears'
  /** Leave out the "KSh" prefix. Default: on inside a DataTable's table layout, off elsewhere. */
  bare?: boolean
  /** Inline inside running text instead of a block. */
  inline?: boolean
}

/** A KSh figure on the tabular grid. Right-align it in tables via NumTd. */
export function Money({ value, kind = 'amount', bare, inline = true, ...rest }: MoneyProps) {
  const inTable = useContext(BareMoneyContext)
  const trimmed = value.trim()
  const signed = trimmed.startsWith('-')
  const negative = signed && /[1-9]/.test(trimmed)
  let label = formatKsh(signed && !negative ? trimmed.slice(1) : trimmed)
  let tone: 'debit' | 'credit' | undefined
  const owed = !signed && /[1-9]/.test(trimmed)
  if (kind !== 'amount' && negative) {
    label = `${formatKsh(trimmed.slice(1))} CR`
    tone = 'credit'
  } else if (kind === 'arrears' && owed) {
    tone = 'debit'
  } else if (negative) {
    tone = 'debit'
  }
  return (
    <Text component="span" inherit={inline && !rest.size} className="tenms-money" data-tone={tone} {...rest}>
      {(bare ?? inTable) ? label.replace('KSh ', '') : label}
    </Text>
  )
}
