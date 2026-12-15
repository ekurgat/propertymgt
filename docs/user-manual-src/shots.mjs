// Capture TenMS screens for the user manual over the Chrome DevTools protocol.
import { spawn } from 'node:child_process'
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs'
import path from 'node:path'

const [envFile, outDir, only] = process.argv.slice(2)
const BASE = 'http://localhost:5173'
const env = Object.fromEntries(readFileSync(envFile, 'utf8').split(/\r?\n/)
  .filter((l) => l.includes('=') && !l.startsWith('#')).map((l) => [l.slice(0, l.indexOf('=')), l.slice(l.indexOf('=') + 1)]))
mkdirSync(outDir, { recursive: true })
const sleep = (ms) => new Promise((r) => setTimeout(r, ms))

const chrome = spawn('C:/Program Files/Google/Chrome/Application/chrome.exe', [
  '--headless=new', '--remote-debugging-port=9333', `--user-data-dir=${path.join(outDir, '..', 'chrome-profile')}`,
  '--window-size=1440,900', '--hide-scrollbars', '--no-first-run', 'about:blank'], { stdio: 'ignore' })

let ws, seq = 0
const pending = new Map()
const send = (method, params = {}) => new Promise((resolve, reject) => {
  const id = ++seq
  pending.set(id, { resolve, reject })
  ws.send(JSON.stringify({ id, method, params }))
})
const evaluate = async (expression) => {
  const r = await send('Runtime.evaluate', { expression, awaitPromise: true, returnByValue: true })
  if (r.exceptionDetails) throw new Error(JSON.stringify(r.exceptionDetails).slice(0, 400))
  return r.result.value
}
const go = async (route, wait = 2500) => { await send('Page.navigate', { url: BASE + route }); await sleep(wait) }
const shot = async (name) => {
  if (only && !name.includes(only)) return
  const { data } = await send('Page.captureScreenshot', { format: 'png' })
  writeFileSync(path.join(outDir, name + '.png'), Buffer.from(data, 'base64'))
  console.log('shot', name)
}
const api = (p) => evaluate(`fetch('/api${p}', {credentials: 'include'}).then(r => r.ok ? r.json() : null)`)
const login = async (email, password) => {
  await send('Network.clearBrowserCookies')
  await go('/login', 1500)
  const status = await evaluate(`fetch('/api/auth/login', {method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({email: ${JSON.stringify(email)}, password: ${JSON.stringify(password)}})}).then(r => r.status)`)
  if (status !== 200) throw new Error(`login ${email} -> ${status}`)
}

try {
  let target
  for (let i = 0; i < 40 && !target; i++) {
    await sleep(500)
    try { target = (await (await fetch('http://127.0.0.1:9333/json')).json()).find((t) => t.type === 'page') } catch { /* not up yet */ }
  }
  ws = new WebSocket(target.webSocketDebuggerUrl)
  await new Promise((r) => { ws.onopen = r })
  ws.onmessage = (m) => {
    const msg = JSON.parse(m.data)
    const p = pending.get(msg.id)
    if (p) { pending.delete(msg.id); msg.error ? p.reject(new Error(msg.error.message)) : p.resolve(msg.result) }
  }
  await send('Page.enable'); await send('Network.enable'); await send('Runtime.enable')
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1.5, mobile: false })

  // signed out
  await send('Network.clearBrowserCookies')
  await go('/login'); await shot('01-login')
  await go('/signup'); await shot('02-signup')
  await go('/forgot-password'); await shot('03-forgot')

  // company admin
  await login(env.DEMO_ADMIN_EMAIL, env.DEMO_ADMIN_PASSWORD)
  const props = await api('/properties')
  const tenants = await api('/tenants')
  const runs = await api('/billing-runs')
  const invoices = await api('/invoices')
  const tList = Array.isArray(tenants) ? tenants : tenants?.items ?? []
  const iList = Array.isArray(invoices) ? invoices : invoices?.items ?? []
  const issuedRun = runs?.find((r) => r.status === 'issued') ?? runs?.[0]
  const draftRun = runs?.find((r) => r.status === 'draft')
  const inv = iList.find((i) => i.status === 'open') ?? iList[0]
  console.log('ids', props?.[0]?.id, tList[0]?.id, issuedRun?.id, draftRun?.id, inv?.id)
  const staffRoutes = [
    ['10-dashboard', '/dashboard', 4000], ['11-properties', '/properties'],
    ['12-property', `/properties/${(props?.find((p) => p.name === 'Kilima Court') ?? props?.[0])?.id}`], ['13-tenants', '/tenants'],
    ['14-enrol', '/tenants/new'], ['15-tenant', `/tenants/${(tList.find((t) => /Wanjiru/.test(t.full_name)) ?? tList[0])?.id}`],
    ['16-readings', '/readings'], ['17-billing', '/billing'],
    ['18-billing-run', `/billing/${(draftRun ?? issuedRun)?.id}`], ['19-invoices', '/invoices'],
    ['20-invoice', `/invoices/${inv?.id}`], ['21-payments', '/payments'],
    ['22-maintenance', '/maintenance'], ['23-reports', '/reports', 3500],
    ['24-settings-company', '/settings/company'], ['25-settings-users', '/settings/staff'],
    ['26-settings-roles', '/settings/roles'], ['27-settings-import', '/settings/import'],
    ['28-settings-mpesa', '/settings/mpesa'], ['29-inbox', '/inbox'],
  ]
  for (const [name, route, wait] of staffRoutes) { await go(route, wait); await shot(name) }

  // tenant portal
  await login(env.DEMO_TENANT_EMAIL, env.DEMO_TENANT_PASSWORD)
  for (const [name, route] of [['40-portal', '/portal'], ['41-portal-invoices', '/portal/invoices'],
    ['42-portal-payments', '/portal/payments'], ['43-portal-water', '/portal/water'],
    ['44-portal-requests', '/portal/requests']]) { await go(route); await shot(name) }

  // platform admin
  await login(env.DEMO_PLATFORM_ADMIN_EMAIL, env.DEMO_PLATFORM_ADMIN_PASSWORD)
  for (const [name, route] of [['50-platform', '/platform'], ['51-platform-companies', '/platform/companies'],
    ['52-platform-billing', '/platform/billing']]) { await go(route, 3000); await shot(name) }
} catch (e) {
  console.error('FAILED', e.message)
  process.exitCode = 1
} finally {
  try { ws?.close() } catch { /* ignore */ }
  chrome.kill()
}
