import { useComputedColorScheme } from '@mantine/core'
import darkFull from '../assets/logo-dark-bg.png'
import lightFull from '../assets/logo-light-bg.png'
import darkMark from '../assets/logo-mark-dark-bg.png'
import lightMark from '../assets/logo-mark-light-bg.png'

interface BrandLogoProps {
  /** The background the logo sits on: `light` -> navy logo, `dark` -> colour logo, `auto` follows the colour scheme. */
  surface?: 'light' | 'dark' | 'auto'
  height?: number
  /** `full` is the mark with the "10 MS / TenMS" text; `mark` is the house-and-key alone. */
  variant?: 'full' | 'mark'
}

const SOURCES = { full: { light: lightFull, dark: darkFull }, mark: { light: lightMark, dark: darkMark } }

export function BrandLogo({ surface = 'auto', height = 40, variant = 'full' }: BrandLogoProps) {
  const scheme = useComputedColorScheme('light')
  const on = surface === 'auto' ? scheme : surface
  return <img src={SOURCES[variant][on]} alt="TenMS" height={height} style={{ height, width: 'auto', display: 'block' }} />
}
