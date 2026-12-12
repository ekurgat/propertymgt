import { describe, expect, it } from 'vitest'
import { areaFromAddress, roundCoord } from './place'

describe('areaFromAddress', () => {
  it('reads a Nairobi address: state is the county, city_district the sub-county', () => {
    expect(areaFromAddress({ city_district: 'Westlands', city: 'Nairobi', state: 'Nairobi County', country: 'Kenya' }, 'x')).toEqual({ county: 'Nairobi', subCounty: 'Westlands', display: 'x' })
  })
  it('falls back to county for the sub-county upcountry and trims the suffix', () => {
    expect(areaFromAddress({ county: 'Kesses Sub-county', state: 'Uasin Gishu County' })).toEqual({ county: 'Uasin Gishu', subCounty: 'Kesses', display: null })
  })
  it('gives nulls when OpenStreetMap has no area', () => {
    expect(areaFromAddress(undefined)).toEqual({ county: null, subCounty: null, display: null })
  })
  it('rounds coordinates to six decimals', () => {
    expect(roundCoord(-1.29210049)).toBe(-1.2921)
  })
})
