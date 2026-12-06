import type { Vehicle } from '../../api/types'

export const MAX_VEHICLES = 10

export interface VehicleDraft {
  reg_number: string
  color: string
}

/** Grow or shrink the list to `count` rows, keeping what was typed in the rows that stay. */
export function resizeVehicles(list: VehicleDraft[], count: number): VehicleDraft[] {
  const n = Math.max(0, Math.min(MAX_VEHICLES, Math.floor(count) || 0))
  return Array.from({ length: n }, (_, i) => list[i] ?? { reg_number: '', color: '' })
}

/** Same form the server stores: upper case, single spaces. */
export const normalReg = (s: string) => s.trim().split(/\s+/).join(' ').toUpperCase()

/** Form errors keyed by path (vehicles.0.reg_number …). */
export function vehicleErrors(list: VehicleDraft[]): Record<string, string | null> {
  const errors: Record<string, string | null> = {}
  const seen = new Set<string>()
  list.forEach((v, i) => {
    const reg = normalReg(v.reg_number)
    errors[`vehicles.${i}.reg_number`] = !reg
      ? 'Enter the registration number'
      : reg.length < 2 || reg.length > 20
        ? 'Use 2 to 20 characters'
        : seen.has(reg)
          ? 'Listed twice'
          : null
    seen.add(reg)
    errors[`vehicles.${i}.color`] = v.color.trim() ? (v.color.trim().length > 30 ? 'Use at most 30 characters' : null) : 'Enter the colour'
  })
  return errors
}

export const toVehiclesIn = (list: VehicleDraft[]): Vehicle[] =>
  list.map((v) => ({ reg_number: normalReg(v.reg_number), color: v.color.trim().split(/\s+/).join(' ') }))

/** "KDA 123A (White), KCB 9X (Blue)" */
export const vehiclesText = (list: Vehicle[]) => list.map((v) => `${v.reg_number} (${v.color})`).join(', ')
