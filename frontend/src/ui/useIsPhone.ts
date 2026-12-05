import { useMantineTheme } from '@mantine/core'
import { useMediaQuery } from '@mantine/hooks'

/** True below the theme's `sm` breakpoint (48em): DataTables stack, steppers drop their labels. */
export function useIsPhone(): boolean {
  const theme = useMantineTheme()
  return useMediaQuery(`(max-width: ${parseFloat(theme.breakpoints.sm) - 0.01}em)`, false, { getInitialValueInEffect: false })
}
