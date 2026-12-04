import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { api } from '../api/client'
import type { MeOut } from '../api/types'

interface AuthValue {
  me: MeOut | null
  loading: boolean
  login: (email: string, password: string) => Promise<MeOut>
  logout: () => Promise<void>
  switchCompany: (companyId: number) => Promise<void>
  refresh: () => Promise<void>
  setMe: (me: MeOut | null) => void
}

const AuthContext = createContext<AuthValue | null>(null)

export function AuthProvider({ children }: { children: ReactNode }) {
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

  const login = useCallback(async (email: string, password: string) => {
    const result = await api<MeOut>('/auth/login', { method: 'POST', json: { email, password } })
    setMe(result)
    return result
  }, [])

  const logout = useCallback(async () => {
    try {
      await api('/auth/logout', { method: 'POST' })
    } finally {
      setMe(null)
    }
  }, [])

  const switchCompany = useCallback(async (companyId: number) => {
    setMe(await api<MeOut>('/auth/switch-company', { method: 'POST', json: { company_id: companyId } }))
  }, [])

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
