import type { EnrolIn } from '../../api/types'
import { toMoneyString } from '../../format'
import { toChargesIn, type ChargeDraft } from './chargeDrafts'
import { toVehiclesIn, type VehicleDraft } from './vehicles'

export interface EnrolValues {
  title: string
  full_name: string
  email: string
  phone: string
  id_number: string
  emergency_name: string
  emergency_phone: string
  vehicles: VehicleDraft[]
  property_id: string | null
  unit_id: string | null
  start_date: string | null
  monthly_rent: string
  deposit_amount: string
  account_number: string
  charges: ChargeDraft[]
  opening_reading: string
  invite: boolean
}

/** The API body: blank optional text is left out, money normalised to 2dp strings. */
export function enrolPayload(v: EnrolValues): EnrolIn {
  const opt = (s: string) => (s.trim() ? s.trim() : undefined)
  const body: EnrolIn = {
    title: opt(v.title),
    full_name: v.full_name.trim(),
    email: opt(v.email),
    phone: opt(v.phone),
    id_number: opt(v.id_number),
    emergency_name: opt(v.emergency_name),
    emergency_phone: opt(v.emergency_phone),
    vehicles: v.vehicles.length ? toVehiclesIn(v.vehicles) : undefined,
    unit_id: Number(v.unit_id),
    start_date: v.start_date ?? '',
    monthly_rent: toMoneyString(v.monthly_rent) ?? v.monthly_rent,
    deposit_amount: toMoneyString(v.deposit_amount || '0') ?? v.deposit_amount,
    account_number: opt(v.account_number)?.toUpperCase(),
    charges: toChargesIn(v.charges),
    opening_reading: v.opening_reading.trim() ? (toMoneyString(v.opening_reading) ?? v.opening_reading) : undefined,
    invite: v.invite && !!v.email.trim(),
  }
  return Object.fromEntries(Object.entries(body).filter(([, x]) => x !== undefined)) as unknown as EnrolIn
}
