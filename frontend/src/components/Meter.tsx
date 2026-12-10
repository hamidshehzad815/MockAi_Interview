import { BAND_LABEL } from '../format'
import type { Band } from '../types'

const ORDER: Band[] = ['weak', 'needs_work', 'solid', 'strong', 'excellent']

/** Five steps, filled up to the band: readable at a glance, next to the number. */
export function Meter({ band }: { band: Band }) {
  const filled = ORDER.indexOf(band) + 1
  return (
    <span className={`meter band-${band}`} role="img" aria-label={`${BAND_LABEL[band]}, ${filled} of 5`}>
      {ORDER.map((b, i) => (
        <i key={b} className={i < filled ? 'on' : ''} />
      ))}
    </span>
  )
}
