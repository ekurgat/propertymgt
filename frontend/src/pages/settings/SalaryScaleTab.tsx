import { ActionIcon, Alert, Button, Group, Modal, SimpleGrid, Stack, Text, TextInput, Tooltip } from '@mantine/core'
import { useForm } from '@mantine/form'
import { IconPencil, IconPlus, IconTrash } from '@tabler/icons-react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { api } from '../../api/client'
import type { PayGrade, PayGradeIn } from '../../api/types'
import { usePermissions } from '../../auth/permissions'
import { toCents, toMoneyString } from '../../format'
import { notifyError, notifyOk } from '../../lib'
import { Dash, DataTable, EmptyState, Money, RowKey, SectionCard, TableSkeleton, type DataColumn } from '../../ui'
import { confirmAction } from '../../ui/confirm'
import { gradesKey, gradesQuery } from '../hr/hrQueries'

interface Values {
  name: string
  code: string
  min_basic: string
  max_basic: string
  /** Comma-separated amounts; blank means no steps. */
  steps: string
}

/** "35000, 40000" -> ['35000.00', '40000.00']; null when blank; undefined when an entry is not an amount. */
function parseSteps(text: string): string[] | null | undefined {
  const parts = text.split(',').map((s) => s.trim()).filter(Boolean)
  if (!parts.length) return null
  const out = parts.map((p) => toMoneyString(p))
  return out.every((m): m is string => m !== null) ? out : undefined
}

const sameSteps = (a: string[] | null, b: string[] | null) => (a === null || b === null ? a === b : a.length === b.length && a.every((v, i) => v === b[i]))

function GradeModal({ grade, nextOrder, onClose }: { grade?: PayGrade; nextOrder: number; onClose: () => void }) {
  const qc = useQueryClient()
  // Without payroll.view the API sends no figures: keep them out of the edit form rather than showing 0.
  const figures = !grade || grade.min_basic !== null
  const form = useForm<Values>({
    initialValues: {
      name: grade?.name ?? '',
      code: grade?.code ?? '',
      min_basic: grade?.min_basic ?? '',
      max_basic: grade?.max_basic ?? '',
      steps: grade?.steps?.join(', ') ?? '',
    },
    validate: {
      name: (v) => (v.trim() ? null : 'Name is required'),
      code: (v) => (v.trim() ? null : 'Code is required'),
      min_basic: (v) => (!figures || toMoneyString(v) ? null : 'Enter an amount like 20000 or 20000.50'),
      max_basic: (v, all) => {
        if (!figures) return null
        const max = toMoneyString(v)
        if (!max) return 'Enter an amount like 30000 or 30000.50'
        const min = toMoneyString(all.min_basic)
        return min && toCents(min) > toCents(max) ? 'The minimum cannot be more than the maximum' : null
      },
      steps: (v) => (!figures || parseSteps(v) !== undefined ? null : 'Enter amounts separated by commas'),
    },
  })
  const save = useMutation({
    mutationFn: (): Promise<PayGrade> => {
      const v = form.values
      if (!grade) {
        const body: PayGradeIn = {
          name: v.name.trim(),
          code: v.code.trim(),
          min_basic: toMoneyString(v.min_basic)!,
          max_basic: toMoneyString(v.max_basic)!,
          steps: parseSteps(v.steps) ?? null,
          sort_order: nextOrder,
        }
        return api<PayGrade>('/hr/grades', { method: 'POST', json: body })
      }
      // Only what changed: an unchanged figure is never re-sent.
      const patch: Partial<PayGradeIn> = {}
      if (v.name.trim() !== grade.name) patch.name = v.name.trim()
      if (v.code.trim() !== grade.code) patch.code = v.code.trim()
      if (figures) {
        const min = toMoneyString(v.min_basic)!
        const max = toMoneyString(v.max_basic)!
        if (min !== grade.min_basic) patch.min_basic = min
        if (max !== grade.max_basic) patch.max_basic = max
        const steps = parseSteps(v.steps) ?? null
        if (!sameSteps(steps, grade.steps)) patch.steps = steps
      }
      return api<PayGrade>(`/hr/grades/${grade.id}`, { method: 'PATCH', json: patch })
    },
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: gradesKey })
      notifyOk(grade ? 'Grade saved' : 'Grade added')
      onClose()
    },
    onError: notifyError,
  })
  const submit = form.onSubmit(() =>
    confirmAction({
      title: grade ? `Save changes to ${grade.name}?` : `Add the grade ${form.values.name.trim()}?`,
      confirm: grade ? 'Save grade' : 'Create grade',
      message: grade ? 'Existing pay history keeps the amounts it was set with.' : undefined,
      onConfirm: () => save.mutate(),
    }),
  )
  return (
    <Modal opened onClose={onClose} title={grade ? `Edit ${grade.name}` : 'Add grade'} size="lg">
      <form onSubmit={submit} noValidate>
        <Stack gap="md">
          <SimpleGrid cols={{ base: 1, sm: 2 }}>
            <TextInput label="Name" required data-autofocus {...form.getInputProps('name')} />
            <TextInput label="Code" required {...form.getInputProps('code')} />
            {figures && <TextInput label="Min basic" required inputMode="decimal" {...form.getInputProps('min_basic')} />}
            {figures && <TextInput label="Max basic" required inputMode="decimal" {...form.getInputProps('max_basic')} />}
          </SimpleGrid>
          {figures && <TextInput label="Steps" description="Optional pay points inside the range, separated by commas" inputMode="decimal" {...form.getInputProps('steps')} />}
          <Group justify="flex-end">
            <Button variant="default" onClick={onClose}>
              Cancel
            </Button>
            <Button type="submit" loading={save.isPending}>
              Save
            </Button>
          </Group>
        </Stack>
      </form>
    </Modal>
  )
}

/** The company's salary scale (pay grades): a tab on Company settings when HR & Payroll is on. */
export function SalaryScaleTab() {
  const { can } = usePermissions()
  const qc = useQueryClient()
  const canManage = can('hr.manage')
  const { data, isLoading, isError } = useQuery(gradesQuery())
  const [editing, setEditing] = useState<PayGrade | 'new' | null>(null)
  const remove = useMutation({
    mutationFn: (id: number) => api(`/hr/grades/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: gradesKey })
      notifyOk('Grade deleted')
    },
    onError: notifyError,
  })
  const nextOrder = Math.max(-1, ...(data ?? []).map((g) => g.sort_order)) + 1

  const columns: DataColumn<PayGrade>[] = [
    { key: 'code', label: 'Code', render: (g) => <RowKey>{g.code}</RowKey> },
    { key: 'name', label: 'Name', render: (g) => g.name },
    { key: 'min', label: 'Min basic', numeric: true, render: (g) => (g.min_basic === null ? <Dash /> : <Money value={g.min_basic} />) },
    { key: 'max', label: 'Max basic', numeric: true, render: (g) => (g.max_basic === null ? <Dash /> : <Money value={g.max_basic} />) },
    { key: 'steps', label: 'Steps', numeric: true, render: (g) => (g.steps === null ? <Dash /> : g.steps.length || <Dash />) },
    ...(canManage
      ? [
          {
            key: 'actions',
            label: 'Actions',
            hideLabel: true,
            render: (g: PayGrade) => (
              <Group gap={4} justify="flex-end" wrap="nowrap">
                <Tooltip label="Edit">
                  <ActionIcon variant="subtle" color="gray" aria-label={`Edit ${g.name}`} onClick={() => setEditing(g)}>
                    <IconPencil size={16} stroke={1.75} />
                  </ActionIcon>
                </Tooltip>
                <Tooltip label="Delete">
                  <ActionIcon
                    variant="subtle"
                    color="red"
                    aria-label={`Delete ${g.name}`}
                    loading={remove.isPending && remove.variables === g.id}
                    onClick={() =>
                      confirmAction({
                        title: `Delete the grade ${g.name}?`,
                        message: 'A grade used in pay history cannot be deleted.',
                        confirm: 'Delete grade',
                        danger: true,
                        onConfirm: () => remove.mutate(g.id),
                      })
                    }
                  >
                    <IconTrash size={16} stroke={1.75} />
                  </ActionIcon>
                </Tooltip>
              </Group>
            ),
          } satisfies DataColumn<PayGrade>,
        ]
      : []),
  ]

  return (
    <>
      <SectionCard
        flush
        title="Salary scale"
        description="Pay grades with a minimum and maximum basic, and optional steps. Choosing a grade on an employee's pay checks the amount against it."
        actions={
          canManage && (
            <Button size="xs" leftSection={<IconPlus size={14} stroke={2} />} onClick={() => setEditing('new')}>
              Add grade
            </Button>
          )
        }
      >
        {isLoading && <TableSkeleton cols={5} />}
        {isError && (
          <Alert color="red" variant="light" m="md">
            Could not load the salary scale.
          </Alert>
        )}
        {data && data.length === 0 && <EmptyState title="No grades yet" description="Add grades if you pay on a salary scale. They are optional." />}
        {data && data.length > 0 && <DataTable caption="Salary scale" minWidth={560} rows={data} rowKey={(g) => g.id} columns={columns} />}
        {data && data.length > 0 && data[0].min_basic === null && (
          <Text size="xs" c="dimmed" px="md" py="xs">
            Salary figures need the payroll view permission.
          </Text>
        )}
      </SectionCard>
      {editing && <GradeModal key={editing === 'new' ? 'new' : editing.id} grade={editing === 'new' ? undefined : editing} nextOrder={nextOrder} onClose={() => setEditing(null)} />}
    </>
  )
}
