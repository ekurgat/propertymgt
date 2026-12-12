import {
  ActionIcon,
  Alert,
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
  Pagination,
  Paper,
  Popover,
  SegmentedControl,
  Stepper,
  Switch,
  Table,
  Tabs,
  Title,
  Tooltip,
} from '@mantine/core'

/*
 * TenMS visual system, "The Slate Ledger", light by default.
 * A white sidebar and top bar around a cool pale page (#f7f8fa); white cards with a 1px #e6e9ee
 * border, 14px corners and the faintest shadow; pill badges. One brand accent, the teal of the
 * TenMS logo, marks what can be pressed and where you are; text is the logo's navy ink. Type is
 * Geist. DESIGN.md documents it.
 */

// Shade 5 is the filled shade in both schemes (primaryShade below).
const marigold: MantineColorsTuple = [
  '#FFF8E1', '#FFEFB8', '#FFE48A', '#FFD85A', '#FCCB2E',
  '#F2B705', '#D49E00', '#A87C00', '#7A5A00', '#4D3900',
]
// The brand accent: the teal line of the TenMS logo. Shade 7 (#0a6f5f, 6:1 under white text) is
// the light-scheme filled shade and shade 8 its hover; the dark scheme fills with shade 5.
const brand: MantineColorsTuple = [
  '#EDFAF6', '#D5F4EB', '#A9E8D8', '#72D8C1', '#38C2A6',
  '#14A88D', '#0B8A74', '#0A6F5F', '#0B584D', '#083F38',
]
// Slate: the ink family behind avatars, neutral bars and the dark-scheme surfaces. Shade 6 (#1e293b) is its
// usual solid.
const slate: MantineColorsTuple = [
  '#F1F5F9', '#E2E8F0', '#CBD5E1', '#94A3B8', '#64748B',
  '#334155', '#1E293B', '#172033', '#0F172A', '#0B1120',
]
// Light-scheme neutrals, tinted toward slate: page #f7f8fa (0), subtle surface #f1f3f6 (1), card
// border #e6e9ee (2), muted text #5f6b7c (6), text #0f172a (9).
const gray: MantineColorsTuple = [
  '#F7F8FA', '#F1F3F6', '#E6E9EE', '#D9DEE5', '#C5CCD6',
  '#9AA4B2', '#5F6B7C', '#465263', '#2E3948', '#0F172A',
]
// Dark-scheme neutrals: text #c1c2c5 (0), muted #909296 (2), border #373a40 (4), subtle #2c2e33 (5),
// cards #25262b (6), page #1a1b1e (7).
const dark: MantineColorsTuple = [
  '#C1C2C5', '#A6A7AB', '#909296', '#5C5F66', '#373A40',
  '#2C2E33', '#25262B', '#1A1B1E', '#141517', '#101113',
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

// Semantic accents. Teal: collected money and a rising trend. Amber: drafts and suggestions.
// Blue: in-card action links. (Orange: unmatched, action needed; red: arrears.)
const teal: MantineColorsTuple = [
  '#F0FDFA', '#CCFBF1', '#99F6E4', '#5EEAD4', '#2DD4BF',
  '#0D9488', '#0F766E', '#115E59', '#134E4A', '#042F2E',
]
const amber: MantineColorsTuple = [
  '#FFFBEB', '#FEF3C7', '#FDE68A', '#FCD34D', '#FBBF24',
  '#D97706', '#B45309', '#92400E', '#78350F', '#451A03',
]
const blue: MantineColorsTuple = [
  '#EFF6FF', '#DBEAFE', '#BFDBFE', '#93C5FD', '#60A5FA',
  '#2563EB', '#1D4ED8', '#1E40AF', '#1E3A8A', '#172554',
]

const sans = "'Geist Variable', Geist, system-ui, -apple-system, 'Segoe UI', Roboto, sans-serif"

export const INK = '#0F172A'

export const theme = createTheme({
  primaryColor: 'brand',
  primaryShade: { light: 7, dark: 5 },
  autoContrast: true,
  luminanceThreshold: 0.3,
  black: INK,
  white: '#FFFFFF',
  colors: {
    brand, slate, marigold, gray, dark, red, green, orange, teal, amber, blue,
    // Selection controls follow the primary colour in both schemes.
    control: virtualColor({ name: 'control', light: 'brand', dark: 'brand' }),
  },
  fontFamily: sans,
  fontFamilyMonospace: "ui-monospace, 'Cascadia Mono', Consolas, monospace",
  fontSmoothing: true,
  fontSizes: { xs: '0.75rem', sm: '0.8125rem', md: '0.9375rem', lg: '1.0625rem', xl: '1.25rem' },
  lineHeights: { xs: '1.4', sm: '1.45', md: '1.5', lg: '1.5', xl: '1.4' },
  spacing: { xs: '0.5rem', sm: '0.75rem', md: '1rem', lg: '1.25rem', xl: '1.75rem' },
  radius: { xs: '4px', sm: '6px', md: '8px', lg: '14px', xl: '18px' },
  defaultRadius: 'md',
  shadows: {
    xs: '0 1px 2px rgb(15 23 42 / 0.04)',
    sm: '0 1px 2px rgb(15 23 42 / 0.04), 0 2px 6px rgb(15 23 42 / 0.05)',
    md: '0 4px 14px rgb(15 23 42 / 0.08), 0 1px 3px rgb(15 23 42 / 0.05)',
    lg: '0 12px 32px rgb(15 23 42 / 0.12), 0 2px 6px rgb(15 23 42 / 0.05)',
    xl: '0 20px 48px rgb(15 23 42 / 0.16), 0 4px 10px rgb(15 23 42 / 0.06)',
  },
  headings: {
    fontFamily: sans,
    fontWeight: '680',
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
      defaultProps: { radius: 'xl', shadow: 'xl', overlayProps: { backgroundOpacity: 0.4, blur: 4 } },
      classNames: { title: 'tenms-modal-title', header: 'tenms-modal-header', body: 'tenms-modal-body', close: 'tenms-modal-close' },
    }),
    Menu: Menu.extend({
      defaultProps: { shadow: 'lg', radius: 'lg', transitionProps: { transition: 'pop-top-right', duration: 150 } },
      classNames: { dropdown: 'tenms-menu', item: 'tenms-menu-item', label: 'tenms-menu-label' },
    }),
    Popover: Popover.extend({ defaultProps: { shadow: 'lg', radius: 'lg', transitionProps: { transition: 'pop', duration: 150 } } }),
    Tooltip: Tooltip.extend({ defaultProps: { color: 'dark', radius: 'sm', openDelay: 300, withArrow: true }, classNames: { tooltip: 'tenms-tooltip' } }),
    Switch: Switch.extend({ defaultProps: { color: 'control' } }),
    Checkbox: Checkbox.extend({ defaultProps: { color: 'control', autoContrast: true, radius: 'sm' } }),
    SegmentedControl: SegmentedControl.extend({ defaultProps: { radius: 'md' }, classNames: { root: 'tenms-segmented' } }),
    // Tabs read as the mockup's pill segments: a subtle track with the current tab raised on white.
    Tabs: Tabs.extend({ defaultProps: { color: 'control', variant: 'pills' }, classNames: { list: 'tenms-tabs-list', tab: 'tenms-tab' } }),
    Table: Table.extend({
      defaultProps: { verticalSpacing: 'xs', horizontalSpacing: 'sm', highlightOnHover: true },
      classNames: { table: 'tenms-table' },
    }),
    Notification: Notification.extend({ defaultProps: { radius: 'lg', withBorder: true }, classNames: { root: 'tenms-notification' } }),
    Alert: Alert.extend({ defaultProps: { radius: 'md', variant: 'light' }, classNames: { root: 'tenms-alert', title: 'tenms-alert-title' } }),
    Pagination: Pagination.extend({ defaultProps: { radius: 'md' }, classNames: { control: 'tenms-page-control' } }),
    Stepper: Stepper.extend({ classNames: { stepIcon: 'tenms-step-icon', separator: 'tenms-step-separator', stepLabel: 'tenms-step-label' } }),
    AppShell: AppShell.extend({ classNames: { main: 'tenms-main' } }),
  },
})

/** Scheme-specific roles the stock resolver gets wrong for this palette. */
const TINTED = ['brand', 'slate', 'marigold', 'gray', 'red', 'green', 'orange', 'teal', 'amber', 'blue'] as const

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
    // Light variants of the accents need a deeper text shade than the filled one to read on their tint.
    '--mantine-color-teal-light-color': t.colors.teal[6],
    '--mantine-color-amber-light-color': t.colors.amber[6],
    '--mantine-color-blue-light-color': t.colors.blue[6],
    '--tenms-ground': t.colors.gray[0],
    '--tenms-panel': '#FFFFFF',
    '--tenms-subtle': t.colors.gray[1],
    '--tenms-table-head': '#FAFBFC',
    '--tenms-rule': t.colors.gray[2],
    '--tenms-rule-strong': t.colors.gray[3],
    // The rail (sidebar, auth aside, phone tab bar) is a white panel with ink type.
    '--tenms-rail': '#FFFFFF',
    '--tenms-rail-text': t.colors.gray[8],
    '--tenms-rail-strong': t.colors.gray[9],
    '--tenms-rail-dim': t.colors.gray[6],
    '--tenms-rail-line': t.colors.gray[2],
    '--tenms-rail-hover': t.colors.gray[1],
    '--tenms-rail-well': t.colors.gray[0],
    '--tenms-rail-active': t.colors.brand[0],
    '--tenms-rail-active-text': t.colors.brand[8],
    '--tenms-rail-active-line': t.colors.brand[2],
    '--tenms-focus': t.colors.brand[7],
    '--tenms-credit': t.colors.green[6],
    '--tenms-debit': t.colors.red[6],
    '--tenms-collected': t.colors.teal[6],
    '--tenms-link': t.colors.brand[7],
    '--tenms-tint-orange': '#FFF7ED',
    '--tenms-chart-billed': '#C9D3E0',
    '--tenms-chart-collected': t.colors.brand[6],
    '--tenms-chart-ink': INK,
    '--mantine-color-anchor': INK,
    '--mantine-color-error': t.colors.red[5],
    '--mantine-color-success': t.colors.green[6],
    '--mantine-color-placeholder': t.colors.gray[6],
    '--mantine-color-default-border': t.colors.gray[4],
    '--mantine-color-dimmed': t.colors.gray[6],
  },
  dark: {
    ...darkTints(t),
    '--tenms-ground': t.colors.dark[7],
    '--tenms-panel': t.colors.dark[6],
    '--tenms-subtle': t.colors.dark[5],
    '--tenms-table-head': t.colors.dark[5],
    '--tenms-rule': t.colors.dark[4],
    '--tenms-rule-strong': t.colors.dark[3],
    '--tenms-rail': t.colors.dark[7],
    '--tenms-rail-text': t.colors.dark[0],
    '--tenms-rail-strong': '#FFFFFF',
    '--tenms-rail-dim': t.colors.dark[2],
    '--tenms-rail-line': t.colors.dark[4],
    '--tenms-rail-hover': 'rgb(255 255 255 / 0.05)',
    '--tenms-rail-well': 'rgb(255 255 255 / 0.03)',
    '--tenms-rail-active': alpha(t.colors.brand[5], 0.18),
    '--tenms-rail-active-text': t.colors.brand[2],
    '--tenms-rail-active-line': alpha(t.colors.brand[5], 0.35),
    '--tenms-focus': t.colors.brand[3],
    '--tenms-credit': t.colors.green[3],
    '--tenms-debit': t.colors.red[3],
    '--tenms-collected': t.colors.teal[3],
    '--tenms-link': t.colors.brand[3],
    '--tenms-tint-orange': 'rgb(67 20 7 / 0.2)',
    '--tenms-chart-billed': '#55657A',
    '--tenms-chart-collected': t.colors.brand[4],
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
