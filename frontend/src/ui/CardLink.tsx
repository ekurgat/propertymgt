import { IconArrowRight } from '@tabler/icons-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

export interface CardLinkProps {
  to: string
  children: ReactNode
  /** debit: the arrears red instead of the link blue. */
  tone?: 'link' | 'debit'
}

/** The action link inside a card's footer: brand teal, semibold, trailing arrow. */
export function CardLink({ to, children, tone = 'link' }: CardLinkProps) {
  return (
    <Link to={to} className="tenms-card-link" data-tone={tone === 'debit' ? 'debit' : undefined}>
      <span>{children}</span>
      <IconArrowRight size={14} stroke={2} aria-hidden />
    </Link>
  )
}
