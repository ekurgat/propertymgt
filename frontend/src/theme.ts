import {
  ActionIcon,
  alpha,
  Anchor,
  AppShell,
  Badge,
  Button,
  Checkbox,
  createTheme,
  type CSSVariablesResolver,
  type MantineColorsTuple,
  virtualColor,
  Menu,
  Modal,
  Notification,
  Paper,
  Popover,
  SegmentedControl,
  Switch,
  Table,
  Tabs,
  Title,
  Tooltip,
} from '@mantine/core'

/*
 * TenMS visual system, "The Slate Ledger".
 * Modern SaaS: a slate (#405267) sidebar and primary colour on a white page,
 * white cards with a hairline border and a soft slate-tinted shadow, 8px
 * corners, pill badges. DESIGN.md documents it.
 */

// Shade 5 is the filled shade in both schemes (primaryShade below).
const marigold: MantineColorsTuple = [
  '#FFF8E1', '#FFEFB8', '#FFE48A', '#FFD85A', '#FCCB2E',
  '#F2B705', '#D49E00', '#A87C00', '#7A5A00', '#4D3900',
]
// The main theme colour. Shade 5 is #405267, the filled shade in both schemes.
const slate: MantineColorsTuple = [
  '#EEF1F5', '#DCE2EA', '#B9C4D2', '#93A3B7', '#627589',
  '#405267', '#374759', '#2E3B4A', '#242F3B', '#1A222B',
]
// Light-scheme neutrals: cool greys (blue channel at or above red).
const gray: MantineColorsTuple = [
  '#F3F4F6', '#E9EBEE', '#DADDE1', '#C5C9CF', '#9EA3AA',
  '#7A8088', '#575D65', '#40454C', '#2B2F35', '#1A1D21',
]
// Dark-scheme neutrals: ink.
const dark: MantineColorsTuple = [
  '#D9DBD6', '#B9BCB5', '#959A92', '#6A6F68', '#41454A',
  '#30343A', '#25282D', '#1C1E22', '#151719', '#0E0F11',
]
const red: MantineColorsTuple = [
  '#FEF1F0', '#FDE0DD', '#F9B8B1', '#F28B80', '#E8695C',
  '#B42318', '#A01F15', '#8A1A11', '#73150E', '#4A0D08',
]
const green: MantineColorsTuple = [
  '#EDF7F1', '#D5EEDF', '#A8DABD', '#74C197', '#4DAE7C',
  '#1E7B4F', '#196B44', '#145A39', '#0F4A2E', '#08301D',
]
const orange: MantineColorsTuple = [
  '#FFF4EA', '#FFE4CC', '#FDC596', '#F9A35E', '#F08A3E',
  '#B54708', '#9C3D07', '#833305', '#6A2904', '#461B02',
]

const sans = "'Archivo Variable', Archivo, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"

export const INK = '#15171A'

export const theme = createTheme({
  primaryColor: 'slate',
  primaryShade: { light: 5, dark: 4 },
  autoContrast: true,
  luminanceThreshold: 0.3,
  black: INK,
  white: '#FFFFFF',
  colors: {
    slate, marigold, gray, dark, red, green, orange,
    // Selection controls follow the primary colour in both schemes.
    control: virtualColor({ name: 'control', light: 'slate', dark: 'slate' }),
  },
  fontFamily: sans,
  fontFamilyMonospace: "ui-monospace, 'Cascadia Mono', Consolas, monospace",
  fontSmoothing: true,
  fontSizes: { xs: '0.75rem', sm: '0.8125rem', md: '0.9375rem', lg: '1.0625rem', xl: '1.25rem' },
  lineHeights: { xs: '1.4', sm: '1.45', md: '1.5', lg: '1.5', xl: '1.4' },
  spacing: { xs: '0.5rem', sm: '0.75rem', md: '1rem', lg: '1.5rem', xl: '2rem' },
  radius: { xs: '4px', sm: '6px', md: '8px', lg: '12px', xl: '16px' },
  defaultRadius: 'md',
  shadows: {
    xs: '0 1px 2px rgb(36 47 59 / 0.05)',
    sm: '0 1px 2px rgb(36 47 59 / 0.04), 0 2px 6px rgb(36 47 59 / 0.05)',
    md: '0 4px 14px rgb(36 47 59 / 0.08), 0 1px 3px rgb(36 47 59 / 0.05)',
    lg: '0 12px 32px rgb(36 47 59 / 0.12), 0 2px 6px rgb(36 47 59 / 0.05)',
    xl: '0 20px 48px rgb(36 47 59 / 0.16), 0 4px 10px rgb(36 47 59 / 0.06)',
  },
  headings: {
    fontFamily: sans,
    fontWeight: '650',
    textWrap: 'balance',
    sizes: {
      h1: { fontSize: '1.875rem', lineHeight: '1.2' },
      h2: { fontSize: '1.625rem', lineHeight: '1.25' },
      h3: { fontSize: '1.25rem', lineHeight: '1.25' },
      h4: { fontSize: '1.0625rem', lineHeight: '1.3' },
      h5: { fontSize: '0.9375rem', lineHeight: '1.35' },
      h6: { fontSize: '0.8125rem', lineHeight: '1.4' },
    },
  },
  focusRing: 'auto',
  cursorType: 'pointer',
  components: {
    Title: Title.extend({ classNames: { root: 'tenms-heading' } }),
    Button: Button.extend({ defaultProps: { radius: 'md' }, classNames: { root: 'tenms-button' } }),
    ActionIcon: ActionIcon.extend({ defaultProps: { variant: 'subtle', color: 'gray' } }),
    Anchor: Anchor.extend({ defaultProps: { underline: 'always' }, classNames: { root: 'tenms-anchor' } }),
    Badge: Badge.extend({ defaultProps: { radius: 'xl', variant: 'light', tt: 'none' }, classNames: { root: 'tenms-badge' } }),
    Paper: Paper.extend({ defaultProps: { withBorder: true, radius: 'lg', shadow: 'xs' } }),
    Modal: Modal.extend({
      defaultProps: { radius: 'lg', shadow: 'xl', overlayProps: { backgroundOpacity: 0.35, blur: 3 } },
      classNames: { title: 'tenms-modal-title' },
    }),
    Menu: Menu.extend({ defaultProps: { shadow: 'md', radius: 'md', transitionProps: { transition: 'pop-top-right', duration: 150 } } }),
    Popover: Popover.extend({ defaultProps: { shadow: 'md', radius: 'md', transitionProps: { transition: 'pop', duration: 150 } } }),
    Tooltip: Tooltip.extend({ defaultProps: { color: 'dark', radius: 'md', openDelay: 300, withArrow: true } }),
    Switch: Switch.extend({ defaultProps: { color: 'control' } }),
    Checkbox: Checkbox.extend({ defaultProps: { color: 'control', autoContrast: true } }),
    SegmentedControl: SegmentedControl.extend({ defaultProps: { radius: 'md' }, classNames: { root: 'tenms-segmented' } }),
    Tabs: Tabs.extend({ defaultProps: { color: 'control' }, classNames: { tab: 'tenms-tab' } }),
    Table: Table.extend({
      defaultProps: { verticalSpacing: 'xs', horizontalSpacing: 'sm', highlightOnHover: true },
      classNames: { table: 'tenms-table' },
    }),
    Notification: Notification.extend({ defaultProps: { radius: 'lg', withBorder: true } }),
    AppShell: AppShell.extend({ classNames: { main: 'tenms-main' } }),
  },
})

/** Scheme-specific roles the stock resolver gets wrong for this palette. */
const TINTED = ['slate', 'marigold', 'gray', 'red', 'green', 'orange'] as const

/** Dark-scheme light variants: a translucent tint of the colour, not Mantine's near-black default. */
function darkTints(t: Parameters<CSSVariablesResolver>[0]) {
  const out: Record<string, string> = {}
  for (const c of TINTED) {
    out[`--mantine-color-${c}-light`] = alpha(t.colors[c][5], c === 'gray' ? 0.3 : 0.24)
    out[`--mantine-color-${c}-light-hover`] = alpha(t.colors[c][5], c === 'gray' ? 0.4 : 0.32)
    out[`--mantine-color-${c}-light-color`] = c === 'gray' ? t.colors.dark[0] : t.colors[c][2]
  }
  return out
}

export const cssVariablesResolver: CSSVariablesResolver = (t) => ({
  variables: {
    '--tenms-wdth-condensed': '100%',
  },
  light: {
    '--tenms-ground': '#FFFFFF',
    '--tenms-panel': '#FFFFFF',
    '--tenms-table-head': '#F7F8FA',
    '--tenms-rule': t.colors.gray[2],
    '--tenms-rule-strong': t.colors.gray[3],
    '--tenms-rail': t.colors.slate[5],
    '--tenms-rail-text': '#F1F3F6',
    '--tenms-rail-dim': t.colors.slate[1],
    '--tenms-focus': t.colors.slate[5],
    '--tenms-credit': t.colors.green[6],
    '--tenms-debit': t.colors.red[6],
    '--tenms-chart-billed': t.colors.slate[2],
    '--tenms-chart-collected': t.colors.slate[5],
    '--tenms-chart-ink': INK,
    '--mantine-color-anchor': INK,
    '--mantine-color-error': t.colors.red[5],
    '--mantine-color-success': t.colors.green[6],
    '--mantine-color-placeholder': t.colors.gray[6],
    '--mantine-color-default-border': t.colors.gray[3],
    '--mantine-color-dimmed': t.colors.gray[6],
  },
  dark: {
    ...darkTints(t),
    '--tenms-ground': t.colors.dark[7],
    '--tenms-panel': t.colors.dark[6],
    '--tenms-table-head': t.colors.dark[7],
    '--tenms-rule': t.colors.dark[4],
    '--tenms-rule-strong': t.colors.dark[3],
    '--tenms-rail': t.colors.slate[9],
    '--tenms-rail-text': t.colors.dark[0],
    '--tenms-rail-dim': t.colors.dark[2],
    '--tenms-focus': t.colors.slate[3],
    '--tenms-credit': t.colors.green[3],
    '--tenms-debit': t.colors.red[3],
    '--tenms-chart-billed': t.colors.dark[3],
    '--tenms-chart-collected': t.colors.slate[3],
    '--tenms-chart-ink': t.colors.dark[0],
    '--mantine-color-body': t.colors.dark[6],
    '--mantine-color-default': t.colors.dark[7],
    '--mantine-color-anchor': t.colors.dark[0],
    '--mantine-color-error': t.colors.red[3],
    '--mantine-color-success': t.colors.green[3],
    '--mantine-color-placeholder': t.colors.dark[2],
    '--mantine-color-dimmed': t.colors.dark[2],
  },
})
