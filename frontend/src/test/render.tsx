import { MantineProvider } from '@mantine/core'
import { ModalsProvider } from '@mantine/modals'
import { Notifications } from '@mantine/notifications'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { MemoryRouter } from 'react-router-dom'
import type { MeOut, MembershipRole } from '../api/types'
import { cssVariablesResolver, theme } from '../theme'

export function makeMe(role: MembershipRole = 'company_admin', admin = false, hrEnabled = false): MeOut {
  return {
    user: { id: 1, email: 'a@b.co', full_name: 'Ann', is_platform_admin: admin },
    companies: [{ id: 5, name: 'Co', role, roles: [role], status: 'active', hr_enabled: hrEnabled }],
    active_company_id: 5,
  }
}

export function renderPage(ui: ReactElement, path = '/') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <MantineProvider theme={theme} cssVariablesResolver={cssVariablesResolver}>
      <Notifications />
      <ModalsProvider>
        <QueryClientProvider client={client}>
          <MemoryRouter initialEntries={[path]}>{ui}</MemoryRouter>
        </QueryClientProvider>
      </ModalsProvider>
    </MantineProvider>,
  )
}
