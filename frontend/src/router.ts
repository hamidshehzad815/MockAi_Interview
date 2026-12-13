// A tiny hash router: #/, #/practice, #/progress, #/history, #/settings, #/interview/<id>,
// #/report/<id>, #/drill/<id>.
// Hash URLs work from the Python server without any server-side routing.
import { useEffect, useState } from 'react'

export type Route =
  | { page: 'setup' }
  | { page: 'practice' }
  | { page: 'progress' }
  | { page: 'history' }
  | { page: 'settings' }
  | { page: 'interview'; id: string }
  | { page: 'report'; id: string }
  | { page: 'drill'; id: string }

const ID = '([0-9a-f]{12})'

export function parseRoute(hash: string): Route {
  const path = hash.replace(/^#/, '') || '/'
  let match = path.match(new RegExp(`^/interview/${ID}$`))
  if (match) return { page: 'interview', id: match[1] }
  match = path.match(new RegExp(`^/report/${ID}$`))
  if (match) return { page: 'report', id: match[1] }
  match = path.match(new RegExp(`^/drill/${ID}$`))
  if (match) return { page: 'drill', id: match[1] }
  if (path === '/practice') return { page: 'practice' }
  if (path === '/progress') return { page: 'progress' }
  if (path === '/history') return { page: 'history' }
  if (path === '/settings') return { page: 'settings' }
  return { page: 'setup' }
}

export function href(route: Route): string {
  switch (route.page) {
    case 'setup':
      return '#/'
    case 'practice':
      return '#/practice'
    case 'progress':
      return '#/progress'
    case 'history':
      return '#/history'
    case 'settings':
      return '#/settings'
    case 'interview':
      return `#/interview/${route.id}`
    case 'report':
      return `#/report/${route.id}`
    case 'drill':
      return `#/drill/${route.id}`
  }
}

export function navigate(route: Route): void {
  window.location.hash = href(route)
}

export function useRoute(): Route {
  const [route, setRoute] = useState(() => parseRoute(window.location.hash))
  useEffect(() => {
    const onChange = () => {
      setRoute(parseRoute(window.location.hash))
      window.scrollTo(0, 0)
    }
    window.addEventListener('hashchange', onChange)
    return () => window.removeEventListener('hashchange', onChange)
  }, [])
  return route
}
