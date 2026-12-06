import { MantineProvider } from '@mantine/core'
import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { BrandLogo } from './BrandLogo'

const renderLogo = (scheme: 'light' | 'dark', ui: React.ReactElement) =>
  render(<MantineProvider forceColorScheme={scheme}>{ui}</MantineProvider>)

describe('BrandLogo', () => {
  it('uses the navy logo in light mode', () => {
    renderLogo('light', <BrandLogo />)
    expect(screen.getByAltText('TenMS').getAttribute('src')).toContain('logo-light-bg')
  })
  it('uses the colour logo in dark mode', () => {
    renderLogo('dark', <BrandLogo />)
    expect(screen.getByAltText('TenMS').getAttribute('src')).toContain('logo-dark-bg')
  })
  it('surface="dark" wins over a light scheme', () => {
    renderLogo('light', <BrandLogo surface="dark" />)
    expect(screen.getByAltText('TenMS').getAttribute('src')).toContain('logo-dark-bg')
  })
  it('surface="light" wins over a dark scheme', () => {
    renderLogo('dark', <BrandLogo surface="light" />)
    expect(screen.getByAltText('TenMS').getAttribute('src')).toContain('logo-light-bg')
  })
  it('the mark variant uses the mark-only crops and the height prop', () => {
    renderLogo('light', <BrandLogo variant="mark" surface="dark" height={28} />)
    const img = screen.getByAltText('TenMS')
    expect(img.getAttribute('src')).toContain('logo-mark-dark-bg')
    expect(img.getAttribute('height')).toBe('28')
  })
})
