import { confirmAction } from '../../ui/confirm'
import { Anchor, Button, Group, Modal, SimpleGrid, Skeleton, Stack, Text, Textarea, TextInput, UnstyledButton } from '@mantine/core'
import { useForm } from '@mantine/form'
import { IconMapPin, IconSearch } from '@tabler/icons-react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { lazy, Suspense, useEffect, useRef, useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../api/client'
import type { Property } from '../../api/types'
import { notifyError, notifyOk } from '../../lib'
import { resolvePlace, reverseGeocode, searchPlaces, suggestPlaces, type LatLng, type PlaceHit } from './place'

const PropertyMap = lazy(() => import('./PropertyMap'))

const BLANK = { name: '', location: '', county: '', sub_county: '', estate: '', notes: '' }

const TEXT_FIELDS = ['county', 'sub_county', 'estate', 'notes'] as const

interface Props {
  opened: boolean
  onClose: () => void
  /** The property to edit; omit to create one. */
  property?: Property | null
}

/** New property, or Edit property when `property` is given: the same fields either way. */
export function PropertyFormModal({ opened, onClose, property }: Props) {
  // Keep the last edited property through the closing animation, so the title does not flip.
  const [last, setLast] = useState(property)
  if (property && property !== last) setLast(property)
  const shown = property ?? (opened ? null : last)
  return (
    <Modal opened={opened} onClose={onClose} title={shown ? `Edit ${shown.name}` : 'New property'} size="lg">
      {/* Mounted per opening, so the form always starts from the property as it is now. */}
      <PropertyForm property={shown ?? null} onClose={onClose} />
    </Modal>
  )
}

function PropertyForm({ property, onClose }: { property: Property | null; onClose: () => void }) {
  const qc = useQueryClient()
  const navigate = useNavigate()
  const form = useForm({
    initialValues: property
      ? { name: property.name, location: property.location ?? '', county: property.county ?? '', sub_county: property.sub_county ?? '', estate: property.estate ?? '', notes: property.notes ?? '' }
      : BLANK,
    validate: { name: (v) => (v.trim() ? null : 'Name is required') },
  })
  const saved = property && property.latitude != null && property.longitude != null ? { lat: property.latitude, lng: property.longitude } : null
  const [pin, setPin] = useState<LatLng | null>(saved)
  // The map is optional: it loads only when asked for.
  const [mapOpen, setMapOpen] = useState(saved !== null)
  const [search, setSearch] = useState('')
  const [hits, setHits] = useState<PlaceHit[] | null>(null)
  const [busy, setBusy] = useState<'search' | 'area' | null>(null)
  const [mapNote, setMapNote] = useState<string | null>(null)
  // Only the latest lookup may write to the form.
  const lookup = useRef(0)

  const place = async (point: LatLng) => {
    setPin(point)
    setHits(null)
    setMapNote(null)
    setBusy('area')
    const mine = ++lookup.current
    try {
      const area = await reverseGeocode(point)
      if (mine !== lookup.current) return
      if (area.county) form.setFieldValue('county', area.county)
      if (area.subCounty) form.setFieldValue('sub_county', area.subCounty)
      if (!area.county && !area.subCounty) setMapNote('Pin set. OpenStreetMap has no county for this point: type it below.')
    } catch {
      if (mine === lookup.current) setMapNote('Pin set, but the county could not be looked up. Type it below.')
    } finally {
      if (mine === lookup.current) setBusy(null)
    }
  }
  // Suggestions as you type: a short pause after the last keystroke, and only the newest answer is shown.
  const typed = useRef(0)
  const suggest = async (text: string, explicit: boolean) => {
    const mine = ++typed.current
    if (explicit) setBusy('search')
    setMapNote(null)
    try {
      let found = await suggestPlaces(text, pin ?? undefined).catch(() => [] as PlaceHit[])
      // Enter or Search with nothing suggested: one fuller OpenStreetMap search.
      if (found.length === 0 && explicit) found = await searchPlaces(text)
      if (mine !== typed.current) return
      setHits(found)
      if (found.length === 0 && explicit) setMapNote('No place found. Try a nearby road or town, or click the map.')
    } catch {
      if (mine === typed.current && explicit) setMapNote('The map search is unavailable. Click the map to set the pin.')
    } finally {
      if (explicit) setBusy((b) => (b === 'search' ? null : b))
    }
  }
  const timer = useRef<ReturnType<typeof setTimeout> | undefined>(undefined)
  useEffect(() => () => clearTimeout(timer.current), [])
  const type = (value: string) => {
    setSearch(value)
    clearTimeout(timer.current)
    const text = value.trim()
    if (text.length < 3) {
      typed.current++
      setHits(null)
      return
    }
    timer.current = setTimeout(() => void suggest(text, false), 250)
  }
  const find = () => {
    clearTimeout(timer.current)
    if (search.trim()) void suggest(search.trim(), true)
  }
  const choose = async (hit: PlaceHit) => {
    typed.current++
    setHits(null)
    const point = await resolvePlace(hit).catch(() => null)
    if (point) void place(point)
    else setMapNote('That place could not be put on the map. Click the map to set the pin.')
  }

  const save = useMutation({
    mutationFn: (v: typeof BLANK) => {
      if (property) {
        // Edit sends every field: an emptied one is cleared, and no pin clears the coordinates.
        const json: Record<string, string | number | null> = { name: v.name.trim(), location: v.location.trim() || null, latitude: pin?.lat ?? null, longitude: pin?.lng ?? null }
        for (const k of TEXT_FIELDS) json[k] = v[k].trim() || null
        return api<Property>(`/properties/${property.id}`, { method: 'PATCH', json })
      }
      const json: Record<string, string | number> = { name: v.name.trim(), location: v.location.trim() }
      for (const k of TEXT_FIELDS) if (v[k].trim()) json[k] = v[k].trim()
      if (pin) {
        json.latitude = pin.lat
        json.longitude = pin.lng
      }
      return api<Property>('/properties', { method: 'POST', json })
    },
    onSuccess: (result) => {
      lookup.current++
      void qc.invalidateQueries({ queryKey: ['properties'] })
      if (property) {
        void qc.invalidateQueries({ queryKey: ['property', String(property.id)] })
        notifyOk('Property updated')
        onClose()
        return
      }
      notifyOk('Property created. Now add its units.')
      onClose()
      // Straight to the new property, where its units are added.
      if (result?.id) navigate(`/properties/${result.id}`)
    },
    onError: notifyError,
  })
  return (
      <form onSubmit={form.onSubmit((v) => confirmAction({ title: 'Save this property?', confirm: 'Save property', onConfirm: () => save.mutate(v) }))}>
        <Stack gap="md">
          <TextInput label="Name" required data-autofocus {...form.getInputProps('name')} />
          {!mapOpen && (
            <Group gap="sm" wrap="nowrap">
              <Button variant="default" leftSection={<IconMapPin size={16} stroke={1.75} />} onClick={() => setMapOpen(true)}>
                Pick on the map
              </Button>
              <Text size="xs" c="dimmed">
                Optional. A pin fills in the county and sub-county.
              </Text>
            </Group>
          )}
          {mapOpen && (
          <Stack gap={6}>
            <Group gap="xs" align="flex-end" wrap="nowrap">
              <TextInput
                style={{ flex: 1 }}
                label="Find on the map"
                description="Start typing for suggestions, or click the map to drop the pin. County and sub-county fill in from the pin."
                placeholder="Road, estate or town"
                value={search}
                onChange={(e) => type(e.currentTarget.value)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter') {
                    e.preventDefault()
                    find()
                  }
                }}
              />
              <Button variant="default" leftSection={<IconSearch size={16} stroke={1.75} />} loading={busy === 'search'} onClick={() => find()}>
                Search
              </Button>
            </Group>
            {hits && hits.length > 0 && (
              <Stack gap={2} className="tenms-map-hits" role="list" aria-label="Places found">
                {hits.map((h) => (
                  <UnstyledButton key={h.magicKey ?? `${h.lat},${h.lng}`} role="listitem" className="tenms-map-hit" onClick={() => void choose(h)}>
                    <IconMapPin size={15} stroke={1.75} aria-hidden />
                    <span>{h.label}</span>
                  </UnstyledButton>
                ))}
              </Stack>
            )}
            {(
              <Suspense fallback={<Skeleton height={260} radius="md" />}>
                <PropertyMap value={pin} onPick={(p) => void place(p)} label="Map: click to set the pin" />
              </Suspense>
            )}
            <Group justify="space-between" gap="sm" mih={22}>
              <Text size="xs" c="dimmed" aria-live="polite">
                {busy === 'area' ? 'Looking up the county…' : (mapNote ?? (pin ? `Pin at ${pin.lat.toFixed(5)}, ${pin.lng.toFixed(5)}` : 'No pin set. Click the map to drop one.'))}
              </Text>
              {pin && (
                <Anchor component="button" type="button" size="xs" onClick={() => { lookup.current++; setPin(null); setMapNote(null); setBusy(null) }}>
                  Remove pin
                </Anchor>
              )}
              {!pin && (
                <Anchor component="button" type="button" size="xs" onClick={() => { setMapOpen(false); setHits(null); setMapNote(null) }}>
                  Hide map
                </Anchor>
              )}
            </Group>
          </Stack>
          )}
          <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="md">
            <TextInput label="County" maxLength={80} {...form.getInputProps('county')} />
            <TextInput label="Sub-county" maxLength={80} {...form.getInputProps('sub_county')} />
          </SimpleGrid>
          <SimpleGrid cols={{ base: 1, xs: 2 }} spacing="md">
            <TextInput label="Estate" placeholder="If any" maxLength={120} {...form.getInputProps('estate')} />
            <TextInput label="Location" placeholder="Road or area" {...form.getInputProps('location')} />
          </SimpleGrid>
          <Textarea label="Place description" placeholder="Directions, landmarks, gate or caretaker details" rows={3} maxLength={2000} {...form.getInputProps('notes')} />
          <Group justify="flex-end" gap="sm" mt="xs">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              {property ? 'Save changes' : 'Create'}
            </Button>
          </Group>
        </Stack>
      </form>
  )
}
