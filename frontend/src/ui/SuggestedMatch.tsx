import { IconSparkles } from '@tabler/icons-react'
import type { SuggestedMatch as Suggestion } from '../api/types'

/** The likely owner of an unmatched payment, as the API suggests it: an amber chip with a sparkle. */
export function SuggestedMatch({ match }: { match: Suggestion }) {
  return (
    <span className="tenms-suggest">
      <IconSparkles size={12} stroke={2} aria-hidden />
      <span>
        Suggested: {match.account_number} · {match.tenant_name} ({match.reason})
      </span>
    </span>
  )
}
