import { z } from 'zod'

/**
 * Optional search param that is dropped when it does not parse: a bad or old link still
 * opens the page, without that filter.
 */
export function optionalParam<T>(schema: z.ZodType<T>) {
  return (value: unknown): T | undefined => {
    const result = schema.safeParse(value)
    return result.success ? result.data : undefined
  }
}

/** Free text. The router reads ?q=2026 as a number, so numbers are turned back to text. */
export const textParam = optionalParam(
  z
    .union([z.string(), z.number().transform(String), z.boolean().transform(String)])
    .pipe(z.string().trim().min(1).max(100)),
)

export const viewParam = optionalParam(z.enum(['list']))
