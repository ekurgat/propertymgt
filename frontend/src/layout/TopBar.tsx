import { ActionIcon, Text, UnstyledButton, useComputedColorScheme, useMantineColorScheme } from '@mantine/core'
import { IconClock, IconMoon, IconSun } from '@tabler/icons-react'
import { forwardRef, useEffect, useState, type ComponentPropsWithoutRef } from 'react'
import { initials } from './text'

/** Date and time in Nairobi, refreshed every 30 seconds, beside the "Nairobi · EAT" pill. */
export function Clock() {
  const [now, setNow] = useState(() => new Date())
  useEffect(() => {
    const t = setInterval(() => setNow(new Date()), 30_000)
    return () => clearInterval(t)
  }, [])
  return (
    <>
      <Text size="sm" fw={500} c="dimmed" style={{ fontVariantNumeric: 'tabular-nums', whiteSpace: 'nowrap' }}>
        {now.toLocaleString('en-KE', { dateStyle: 'medium', timeStyle: 'short', timeZone: 'Africa/Nairobi' })}
      </Text>
      <span className="tenms-pill">
        <IconClock size={12} stroke={2} aria-hidden />
        Nairobi · EAT
      </span>
    </>
  )
}

/** The bordered light/dark switch. */
export function ColorSchemeButton({ className }: { className?: string }) {
  const { setColorScheme } = useMantineColorScheme()
  const computed = useComputedColorScheme('light', { getInitialValueInEffect: true })
  return (
    <ActionIcon
      variant="default"
      size="lg"
      className={className}
      aria-label="Toggle color scheme"
      onClick={() => setColorScheme(computed === 'light' ? 'dark' : 'light')}
    >
      {computed === 'light' ? <IconMoon size={17} stroke={1.75} /> : <IconSun size={17} stroke={1.75} />}
    </ActionIcon>
  )
}

interface UserPillProps extends ComponentPropsWithoutRef<'button'> {
  name: string
}

/** Avatar initials and the user's name in a bordered pill; the target of the account menu. */
export const UserPill = forwardRef<HTMLButtonElement, UserPillProps>(function UserPill({ name, className, ...rest }, ref) {
  return (
    <UnstyledButton ref={ref} className={`tenms-user-pill${className ? ` ${className}` : ''}`} {...rest}>
      <span className="tenms-avatar" aria-hidden>
        {initials(name)}
      </span>
      <Text span size="xs" fw={600} visibleFrom="xs" maw={160} truncate>
        {name}
      </Text>
    </UnstyledButton>
  )
})
