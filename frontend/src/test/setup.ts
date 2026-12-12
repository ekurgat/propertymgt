import '@testing-library/jest-dom/vitest'
import { vi } from 'vitest'

window.matchMedia =
  window.matchMedia ||
  ((query: string) =>
    ({
      matches: false,
      media: query,
      onchange: null,
      addListener: () => {},
      removeListener: () => {},
      addEventListener: () => {},
      removeEventListener: () => {},
      dispatchEvent: () => false,
    }) as MediaQueryList)

class RO {
  observe() {}
  unobserve() {}
  disconnect() {}
}
globalThis.ResizeObserver = globalThis.ResizeObserver || RO
window.HTMLElement.prototype.scrollIntoView = () => {}

// Page tests exercise what a form sends, not the "are you sure?" step: confirmAction runs its
// action at once here. The dialog itself is covered in src/ui/confirm.test.tsx (which unmocks it).
vi.mock('../ui/confirm', () => ({ confirmAction: (o: { onConfirm: () => void }) => o.onConfirm() }))
