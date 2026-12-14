import { describe, expect, it } from 'vitest'
import { resolution, resolutionBy, resolvedWithin } from './resolution'

const r = (status: string, days_open: number, category = 'water') => ({ status, days_open, category }) as never as { status: 'open'; days_open: number; category: string }

describe('complaint resolution analytics', () => {
  it('summarises a group: rate, average, median and the longest wait', () => {
    expect(resolution('all', [r('resolved', 1), r('closed', 4), r('resolved', 10), r('open', 7), r('in_progress', 2)])).toEqual({
      key: 'all', reported: 5, resolved: 3, open: 2, rate: 60, avgDays: 5, medianDays: 4, longestOpen: 7,
    })
    expect(resolution('even', [r('resolved', 1), r('resolved', 2)]).medianDays).toBe(1.5)
  })

  it('has no averages when nothing is resolved, and no wait when nothing is open', () => {
    expect(resolution('x', [r('open', 3)])).toMatchObject({ rate: 0, avgDays: null, medianDays: null, longestOpen: 3 })
    expect(resolution('x', [r('closed', 3)])).toMatchObject({ rate: 100, longestOpen: null })
    expect(resolution('x', [])).toMatchObject({ reported: 0, rate: null })
  })

  it('groups, most reported first', () => {
    const rows = [r('open', 1, 'noise'), r('resolved', 2, 'water'), r('open', 5, 'water'), r('closed', 1, 'internet')]
    expect(resolutionBy(rows, (x) => x.category).map((g) => [g.key, g.reported, g.rate])).toEqual([['water', 2, 50], ['internet', 1, 100], ['noise', 1, 0]])
  })

  it('counts those resolved within a number of days', () => {
    expect(resolvedWithin([r('resolved', 0), r('closed', 2), r('resolved', 3), r('open', 1)], 2)).toBe(2)
  })
})
