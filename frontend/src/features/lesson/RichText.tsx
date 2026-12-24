import { createContext, Fragment, useContext, type ReactNode } from 'react'

import { cn } from '@/lib/utils'

/** ProseMirror (Tiptap) JSON, as stored in content.lesson_revisions.body. */
type Mark = { type: string; attrs?: Record<string, unknown> }
type RichNode = {
  type: string
  attrs?: Record<string, unknown>
  content?: RichNode[]
  text?: string
  marks?: Mark[]
}

/**
 * The body of a text lesson (Figma 318:18369). Builds React elements, never raw HTML, so a
 * body cannot bring scripts along; a node it does not know shows its content only.
 * Each top-level block gets `data-block`, which the reading position counts.
 */
export function RichText({
  body,
  images = {},
}: {
  body: Record<string, unknown>
  /** Signed address per image, by mediaId (`imageUrls` of the lesson). */
  images?: Record<string, string>
}) {
  const blocks = (body as unknown as RichNode).content ?? []
  return (
    <Images.Provider value={images}>
      {blocks.map((node, i) => {
        const id = typeof node.attrs?.id === 'string' ? node.attrs.id : undefined
        return (
          <div key={id ?? i} id={id} data-block className="scroll-mt-[15px]">
            <Block node={node} />
          </div>
        )
      })}
    </Images.Provider>
  )
}

const Images = createContext<Record<string, string>>({})

/** An image of the text; one whose address is missing shows its description. */
function Picture({ node }: { node: RichNode }) {
  const images = useContext(Images)
  const { mediaId, alt, width, height } = node.attrs ?? {}
  const src = typeof mediaId === 'string' ? images[mediaId] : undefined
  const description = typeof alt === 'string' ? alt : ''
  if (!src) {
    return description ? (
      <p className="rounded-xl border border-dashed px-4 py-6 text-center text-[13px] text-muted-foreground">
        [Ảnh: {description}]
      </p>
    ) : null
  }
  return (
    <figure className="flex justify-center">
      <img
        className="h-auto max-w-full rounded-xl border"
        src={src}
        alt={description}
        loading="lazy"
        width={typeof width === 'number' ? width : undefined}
        height={typeof height === 'number' ? height : undefined}
      />
    </figure>
  )
}

function Children({ of }: { of: RichNode }) {
  return of.content?.map((child, i) => <Block key={i} node={child} />)
}

function Block({ node }: { node: RichNode }): ReactNode {
  const children = <Children of={node} />
  switch (node.type) {
    case 'text':
      return <Text node={node} />
    case 'image':
      return <Picture node={node} />
    case 'hardBreak':
      return <br />
    case 'paragraph':
      return <p className="text-base leading-[27px] text-text-secondary">{children}</p>
    case 'heading':
      // The page title is the h1.
      return node.attrs?.level === 3 ? (
        <h3 className="text-[17px] leading-6 font-semibold">{children}</h3>
      ) : (
        <h2 className="text-xl leading-7 font-semibold">{children}</h2>
      )
    case 'bulletList':
      return (
        <ul className="flex list-disc flex-col gap-2.5 pl-5 marker:text-primary">{children}</ul>
      )
    case 'orderedList':
      return (
        <ol
          start={typeof node.attrs?.start === 'number' ? node.attrs.start : undefined}
          className="flex list-decimal flex-col gap-2.5 pl-6 marker:font-semibold"
        >
          {children}
        </ol>
      )
    case 'listItem':
      return <li className="space-y-2.5 pl-1">{children}</li>
    case 'blockquote':
      return <blockquote className="space-y-2.5 border-l-[3px] pl-4">{children}</blockquote>
    case 'horizontalRule':
      return <hr />
    case 'codeBlock':
      return (
        <pre
          tabIndex={0}
          className="overflow-x-auto rounded-xl bg-subtle px-[18px] py-4 font-mono text-sm leading-6"
        >
          <code>{children}</code>
        </pre>
      )
    case 'callout':
      return <Callout node={node} />
    case 'table':
      return (
        <div tabIndex={0} className="overflow-x-auto rounded-xl border">
          <table className="w-full border-collapse text-left [&_p]:text-sm [&_p]:leading-[21px] [&_tr+tr]:border-t">
            <tbody>{children}</tbody>
          </table>
        </div>
      )
    case 'tableRow':
      return <tr>{children}</tr>
    case 'tableHeader':
    case 'tableCell':
      return <Cell node={node} />
    default:
      return children
  }
}

function Callout({ node }: { node: RichNode }) {
  const example = node.attrs?.variant === 'example'
  return (
    <div
      className={cn(
        'flex flex-col gap-2.5 rounded-xl px-[18px] py-4 [&_p]:text-sm [&_p]:leading-[21px]',
        example ? 'border bg-panel' : 'bg-warning-subtle',
      )}
    >
      <span
        className={cn(
          'text-[11px] leading-[14px] font-semibold uppercase',
          example ? 'text-muted-foreground' : 'text-warning',
        )}
      >
        {example ? 'Ví dụ' : 'Lưu ý'}
      </span>
      <Children of={node} />
    </div>
  )
}

function Cell({ node }: { node: RichNode }) {
  const Tag = node.type === 'tableHeader' ? 'th' : 'td'
  const span = (name: string) => {
    const value = node.attrs?.[name]
    return typeof value === 'number' && value > 1 ? value : undefined
  }
  return (
    <Tag
      colSpan={span('colspan')}
      rowSpan={span('rowspan')}
      className={cn(
        'min-w-32 px-4 py-2.5 align-top not-first:border-l',
        Tag === 'th' && 'bg-panel [&_p]:font-semibold [&_p]:text-foreground',
      )}
    >
      <Children of={node} />
    </Tag>
  )
}

/** Only web and mail addresses: never javascript: or data:. */
function safeHref(value: unknown): string | null {
  if (typeof value !== 'string') return null
  try {
    return ['http:', 'https:', 'mailto:'].includes(new URL(value).protocol) ? value : null
  } catch {
    return null
  }
}

function Text({ node }: { node: RichNode }) {
  return (node.marks ?? []).reduce<ReactNode>((inner, mark) => {
    switch (mark.type) {
      case 'bold':
        return <strong className="font-semibold text-foreground">{inner}</strong>
      case 'italic':
        return <em>{inner}</em>
      case 'underline':
        return <u>{inner}</u>
      case 'strike':
        return <s>{inner}</s>
      case 'code':
        return (
          <code className="rounded-md bg-subtle px-1.5 py-0.5 font-mono text-[0.9em] text-foreground">
            {inner}
          </code>
        )
      case 'link': {
        const href = safeHref(mark.attrs?.href)
        if (!href) return inner
        return (
          <a
            href={href}
            target="_blank"
            rel="noopener noreferrer"
            className="rounded-sm font-medium text-primary underline underline-offset-2 outline-none hover:text-primary-700 focus-visible:ring-3 focus-visible:ring-ring/50"
          >
            {inner}
          </a>
        )
      }
      default:
        return inner
    }
  }, <Fragment>{node.text}</Fragment>)
}
