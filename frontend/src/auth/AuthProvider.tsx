import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, onSessionEvent } from '../api/client'
import type { MeOut } from '../api/types'

interface AuthValue {
  me: MeOut | null
  loading: boolean
  login: (email: string, password: string) => Promise<MeOut>
  logout: () => Promise<void>
  switchCompany: (companyId: number) => Promise<MeOut>
  refresh: () => Promise<void>
  setMe: (me: MeOut | null) => void
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [me, setMe] = useState<MeOut | null>(null)
  const [loading, setLoading] = useState(true)

  const refresh = useCallback(async () => {
    try {
      setMe(await api<MeOut>('/auth/me'))
    } catch {
      setMe(null)
    }
  }, [])

  useEffect(() => {
    void refresh().finally(() => setLoading(false))
  }, [refresh])

  useEffect(
    () =>
      onSessionEvent((e) => {
        if (e === 'session_expired') {
          queryClient.clear()
          setMe(null)
        } else {
          void refresh()
        }
      }),
    [queryClient, refresh],
  )

  const login = useCallback(async (email: string, password: string) => {
    const result = await api<MeOut>('/auth/login', { method: 'POST', json: { email, password } })
    queryClient.clear()
    setMe(result)
    return result
  }, [queryClient])

  const logout = useCallback(async () => {
    try {
      await api('/auth/logout', { method: 'POST' })
    } finally {
      queryClient.clear()
      setMe(null)
    }
  }, [queryClient])

  const switchCompany = useCallback(async (companyId: number) => {
    const next = await api<MeOut>('/auth/switch-company', { method: 'POST', json: { company_id: companyId } })
    queryClient.clear()
    setMe(next)
    return next
  }, [queryClient])

  const value = useMemo(
    () => ({ me, loading, login, logout, switchCompany, refresh, setMe }),
    [me, loading, login, logout, switchCompany, refresh],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within AuthProvider')
  return ctx
}
