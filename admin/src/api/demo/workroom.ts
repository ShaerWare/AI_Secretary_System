import type { DemoRoute } from './types'

// Demo has no Telegram workroom bots: the "Projects" section in the chat sidebar stays hidden.
export const workroomRoutes: DemoRoute[] = [
  {
    method: 'GET',
    pattern: /^\/admin\/workroom\/my$/,
    handler: () => ({ workrooms: [], available: [] }),
  },
]
