import { describe, expect, it } from 'vitest'
import { ApiError, errorMessage } from './api'
import {
  answerCount,
  clock,
  duration,
  expectedQuestions,
  redactionSummary,
  scoreBand,
  scoreChange,
  sectionLabel,
  signed,
  skillScore,
  splitList,
  tryCount,
} from './format'
import { href, parseRoute } from './router'

describe('format', () => {
  it('formats durations and the timer', () => {
    expect(duration(42.4)).toBe('42 s')
    expect(duration(125)).toBe('2 min 5 s')
    expect(duration(3725)).toBe('1 h 2 min')
    expect(clock(7)).toBe('0:07')
    expect(clock(754.9)).toBe('12:34')
  })

  it('summarises what was removed from a document', () => {
    expect(redactionSummary({})).toBe('No personal details found')
    expect(redactionSummary({ email: 1, phone: 0 })).toBe('Removed 1 email address')
    expect(redactionSummary({ name: 1, email: 2, link: 3 })).toBe(
      'Removed 1 name, 2 email addresses and 3 links',
    )
  })

  it('shows skill numbers with one decimal', () => {
    expect(skillScore(3)).toBe('3.0 / 5')
    expect(skillScore(3.6)).toBe('3.6 / 5')
    expect(answerCount(1)).toBe('1 answer')
    expect(answerCount(3)).toBe('3 answers')
  })

  it('describes drill scores', () => {
    expect([1, 2, 3, 4, 5].map(scoreBand)).toEqual([
      'weak',
      'needs_work',
      'solid',
      'strong',
      'excellent',
    ])
    expect(scoreChange(null, [3])).toBe('Your first try')
    expect(scoreChange(1, [4])).toBe('Up from 1 in the interview')
    expect(scoreChange(1, [4, 2])).toBe('Down from 4 on your last try')
    expect(scoreChange(null, [3, 3])).toBe('Same as on your last try')
    expect([1, 2].map(tryCount)).toEqual(['1 try', '2 tries'])
  })

  it('shows changes with their sign', () => {
    expect(signed(12)).toBe('+12')
    expect(signed(-0.5, 1)).toBe('−0.5')
    expect(signed(0.8, 1)).toBe('+0.8')
    expect(signed(3.6 - 3.6, 1)).toBe('±0.0')
  })

  it('splits comma lists without blanks or repeats', () => {
    expect(splitList('Python, fastapi , ,python\nSQL')).toEqual(['Python', 'fastapi', 'SQL'])
  })
})

describe('router', () => {
  it('parses and builds routes', () => {
    expect(parseRoute('')).toEqual({ page: 'setup' })
    expect(parseRoute('#/history')).toEqual({ page: 'history' })
    expect(parseRoute('#/settings')).toEqual({ page: 'settings' })
    expect(parseRoute('#/practice')).toEqual({ page: 'practice' })
    expect(parseRoute('#/progress')).toEqual({ page: 'progress' })
    expect(parseRoute('#/drill/0123456789ab')).toEqual({ page: 'drill', id: '0123456789ab' })
    expect(parseRoute('#/interview/0123456789ab')).toEqual({ page: 'interview', id: '0123456789ab' })
    expect(parseRoute('#/report/0123456789ab')).toEqual({ page: 'report', id: '0123456789ab' })
    expect(parseRoute('#/report/../../x')).toEqual({ page: 'setup' })
    expect(href({ page: 'report', id: 'abc' })).toBe('#/report/abc')
  })
})

describe('api errors', () => {
  it('uses the server message when there is one', () => {
    expect(errorMessage(409, { detail: 'The interview has already ended' })).toBe(
      'The interview has already ended',
    )
    expect(errorMessage(422, { detail: [{ loc: ['body', 'topic'], msg: 'too long' }] })).toBe(
      'topic: too long',
    )
    expect(errorMessage(413, null)).toBe('The file is too large.')
    expect(errorMessage(500, 'x')).toBe('Something went wrong (error 500).')
  })

  it('knows which errors are worth retrying', () => {
    expect(new ApiError(503, 'busy').retryable).toBe(true)
    expect(new ApiError(0, 'offline').retryable).toBe(true)
    expect(new ApiError(409, 'wrong step').retryable).toBe(false)
  })
})

describe('interview size', () => {
  it('estimates the number of questions', () => {
    expect(expectedQuestions('Backend developer', false)).toBe(7)
    expect(expectedQuestions('Backend developer', true)).toBe(8)
    expect(expectedQuestions('General behavioral', true)).toBe(6)
    expect(sectionLabel('core skills')).toBe('Core skills')
  })
})
