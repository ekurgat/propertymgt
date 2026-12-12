import 'leaflet/dist/leaflet.css'
import L from 'leaflet'
import { useEffect, useState } from 'react'
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from 'react-leaflet'
import { DEFAULT_CENTRE, roundCoord, type LatLng } from './place'

// A drawn pin in the brand colour: no image assets, so it survives bundling.
const PIN = L.divIcon({
  className: 'tenms-map-pin',
  html: '<svg viewBox="0 0 24 32" width="28" height="37" aria-hidden="true"><path d="M12 31C12 31 23 19.6 23 12A11 11 0 0 0 1 12C1 19.6 12 31 12 31Z"/><circle cx="12" cy="12" r="4.2"/></svg>',
  iconSize: [28, 37],
  iconAnchor: [14, 36],
})

const ESRI = 'https://server.arcgisonline.com/ArcGIS/rest/services'
const VIEWS = [
  { key: 'satellite', label: 'Satellite' },
  { key: 'map', label: 'Map' },
] as const
type View = (typeof VIEWS)[number]['key']

function Follow({ value }: { value: LatLng | null }) {
  const map = useMap()
  useEffect(() => {
    if (value) map.flyTo([value.lat, value.lng], Math.max(map.getZoom(), 16), { duration: 0.6 })
  }, [map, value])
  return null
}

function Picker({ onPick }: { onPick: (point: LatLng) => void }) {
  useMapEvents({ click: (e) => onPick({ lat: roundCoord(e.latlng.lat), lng: roundCoord(e.latlng.lng) }) })
  return null
}

export interface PropertyMapProps {
  /** The pin, or null before one is set. */
  value: LatLng | null
  /** Called with the clicked point. Omit for a read-only map. */
  onPick?: (point: LatLng) => void
  height?: number
  label: string
}

/** An OpenStreetMap map with one pin: click to place it (when `onPick` is given), or just to show it. */
export default function PropertyMap({ value, onPick, height = 260, label }: PropertyMapProps) {
  const centre = value ?? DEFAULT_CENTRE
  const [view, setView] = useState<View>('satellite')
  return (
    <div className="tenms-map" style={{ height }} data-pickable={onPick ? '' : undefined} role="group" aria-label={label}>
      <MapContainer center={[centre.lat, centre.lng]} zoom={value ? 16 : 11} scrollWheelZoom={Boolean(onPick)} style={{ height: '100%', width: '100%' }}>
        {view === 'map' ? (
          <TileLayer key="map" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" maxZoom={19} attribution='&copy; <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors' />
        ) : (
          <>
            {/* Aerial imagery, with road and place names drawn over it. */}
            <TileLayer key="imagery" url={`${ESRI}/World_Imagery/MapServer/tile/{z}/{y}/{x}`} maxZoom={19} maxNativeZoom={18} attribution="Imagery &copy; Esri, Maxar, Earthstar Geographics" />
            <TileLayer key="roads" url={`${ESRI}/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}`} maxZoom={19} maxNativeZoom={18} />
            <TileLayer key="names" url={`${ESRI}/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}`} maxZoom={19} maxNativeZoom={18} />
          </>
        )}
        {value && <Marker position={[value.lat, value.lng]} icon={PIN} interactive={false} />}
        <Follow value={value} />
        {onPick && <Picker onPick={onPick} />}
      </MapContainer>
      <div className="tenms-map-views" role="group" aria-label="Map view">
        {VIEWS.map((v) => (
          <button key={v.key} type="button" aria-pressed={view === v.key} onClick={() => setView(v.key)}>
            {v.label}
          </button>
        ))}
      </div>
    </div>
  )
}
