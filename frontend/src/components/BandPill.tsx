import { BAND_LABEL } from '../format'
import type { Band } from '../types'

export function BandPill({ band }: { band: Band }) {
  return <span className={`band band-${band}`}>{BAND_LABEL[band]}</span>
}
