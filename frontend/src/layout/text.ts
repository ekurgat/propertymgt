/** Initials for the avatar: "Achieng Odera" → "AO", "ann@x.co" → "A". */
export function initials(nameOrEmail: string): string {
  const words = nameOrEmail.replace(/@.*/, '').split(/[\s._-]+/).filter(Boolean)
  return (words.length > 1 ? `${words[0][0]}${words[words.length - 1][0]}` : (words[0]?.[0] ?? '?')).toUpperCase()
}

/** The quick-search key hint: "⌘K" on Apple keyboards, "Ctrl K" elsewhere. */
export function quickSearchKeys(): string {
  const platform = typeof navigator === 'undefined' ? '' : navigator.platform || navigator.userAgent
  return /Mac|iPhone|iPad/i.test(platform) ? '⌘K' : 'Ctrl K'
}
