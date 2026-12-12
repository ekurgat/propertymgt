/**
 * Place lookups against OpenStreetMap's Nominatim service, used by the property map picker.
 * Only the picked coordinates or the typed search text are sent. Nominatim is called on an explicit
 * click or search (never as-you-type), which keeps within its one-request-a-second policy; the
 * as-you-type suggestions come from Esri's suggest service further down.
 */
const NOMINATIM = 'https://nominatim.openstreetmap.org'

export interface LatLng {
  lat: number
  lng: number
}

export interface PlaceArea {
  county: string | null
  subCounty: string | null
  /** The full address line OpenStreetMap gives for the point. */
  display: string | null
}

/** A place offered while searching. Typed suggestions carry a `magicKey` and get their point when chosen. */
export interface PlaceHit {
  label: string
  lat?: number
  lng?: number
  magicKey?: string
}

/** Nairobi: where the map opens before a pin is set. */
export const DEFAULT_CENTRE: LatLng = { lat: -1.2864, lng: 36.8172 }

type Address = Record<string, string | undefined>

/**
 * Kenya in OpenStreetMap: the county is the `state` ("Nairobi County"); the sub-county comes back
 * as `city_district` in the cities and as `county` or `state_district` elsewhere.
 */
export function areaFromAddress(address: Address | undefined, display?: string): PlaceArea {
  const a = address ?? {}
  const county = (a.state ?? a.region ?? '').replace(/\s+County$/i, '').trim()
  const subCounty = (a.city_district ?? a.county ?? a.state_district ?? a.municipality ?? '').replace(/\s+Sub-?county$/i, '').trim()
  return { county: county || null, subCounty: subCounty || null, display: display ?? null }
}

async function getJson<T>(url: string, signal?: AbortSignal): Promise<T> {
  const res = await fetch(url, { signal, headers: { Accept: 'application/json' } })
  if (!res.ok) throw new Error(`Place lookup failed (${res.status})`)
  return (await res.json()) as T
}

/** County and sub-county for a point on the map. */
export async function reverseGeocode(point: LatLng, signal?: AbortSignal): Promise<PlaceArea> {
  const q = new URLSearchParams({ format: 'jsonv2', lat: point.lat.toFixed(6), lon: point.lng.toFixed(6), zoom: '16', addressdetails: '1', 'accept-language': 'en' })
  const data = await getJson<{ address?: Address; display_name?: string }>(`${NOMINATIM}/reverse?${q}`, signal)
  return areaFromAddress(data.address, data.display_name)
}

/** Places in Kenya matching the search text, best first. */
export async function searchPlaces(text: string, signal?: AbortSignal): Promise<PlaceHit[]> {
  const q = new URLSearchParams({ format: 'jsonv2', q: text.trim(), countrycodes: 'ke', limit: '5', 'accept-language': 'en' })
  const data = await getJson<{ lat: string; lon: string; display_name: string }[]>(`${NOMINATIM}/search?${q}`, signal)
  return data.map((d) => ({ lat: Number(d.lat), lng: Number(d.lon), label: d.display_name })).filter((d) => Number.isFinite(d.lat) && Number.isFinite(d.lng)) satisfies PlaceHit[]
}

const ESRI_GEOCODE = 'https://geocode.arcgis.com/arcgis/rest/services/World/GeocodeServer'

/**
 * Suggestions in Kenya for what has been typed so far, nearest `near` first. This is Esri's
 * suggest service, which is built for type-ahead (Nominatim's usage policy forbids it).
 */
export async function suggestPlaces(text: string, near: LatLng = DEFAULT_CENTRE, signal?: AbortSignal): Promise<PlaceHit[]> {
  const q = new URLSearchParams({ f: 'json', text: text.trim(), countryCode: 'KEN', maxSuggestions: '10', location: `${near.lng},${near.lat}` })
  const data = await getJson<{ suggestions?: { text: string; magicKey: string }[] }>(`${ESRI_GEOCODE}/suggest?${q}`, signal)
  return (data.suggestions ?? []).map((s) => ({ label: s.text.replace(/, KEN$/, ', Kenya'), magicKey: s.magicKey }))
}

/** The point for a chosen suggestion, or null when it cannot be placed. */
export async function resolvePlace(hit: PlaceHit, signal?: AbortSignal): Promise<LatLng | null> {
  if (hit.lat != null && hit.lng != null) return { lat: roundCoord(hit.lat), lng: roundCoord(hit.lng) }
  if (!hit.magicKey) return null
  const q = new URLSearchParams({ f: 'json', singleLine: hit.label, magicKey: hit.magicKey, countryCode: 'KEN', maxLocations: '1' })
  const data = await getJson<{ candidates?: { location: { x: number; y: number } }[] }>(`${ESRI_GEOCODE}/findAddressCandidates?${q}`, signal)
  const at = data.candidates?.[0]?.location
  return at && Number.isFinite(at.x) && Number.isFinite(at.y) ? { lat: roundCoord(at.y), lng: roundCoord(at.x) } : null
}

/** Six decimals (about 10 cm): what the API stores. */
export const roundCoord = (n: number) => Math.round(n * 1e6) / 1e6
