import { TableKit } from '@tiptap/extension-table'
import { UniqueID } from '@tiptap/extension-unique-id'
import { mergeAttributes, Node, type Editor, type JSONContent } from '@tiptap/react'
import { StarterKit } from '@tiptap/starter-kit'

export type CalloutVariant = 'note' | 'example'

declare module '@tiptap/core' {
  interface Commands<ReturnType> {
    callout: {
      /** Wraps the blocks selected, changes the kind of the box around them, or takes it off. */
      toggleCallout: (variant: CalloutVariant) => ReturnType
    }
  }
}

/** The "Lưu ý" and "Ví dụ" boxes; styled in editor.css as RichText shows them. */
const Callout = Node.create({
  name: 'callout',
  group: 'block',
  content: '(paragraph | bulletList | orderedList)+',
  defining: true,
  addAttributes: () => ({
    variant: {
      default: 'note',
      parseHTML: (element) => element.getAttribute('data-callout'),
      renderHTML: ({ variant }) => ({ 'data-callout': String(variant) }),
    },
  }),
  parseHTML: () => [{ tag: 'div[data-callout]' }],
  renderHTML: ({ HTMLAttributes }) => ['div', mergeAttributes(HTMLAttributes), 0],
  addCommands() {
    return {
      toggleCallout:
        (variant) =>
        ({ editor, commands }) => {
          if (editor.isActive(this.name, { variant })) return commands.lift(this.name)
          return editor.isActive(this.name)
            ? commands.updateAttributes(this.name, { variant })
            : commands.wrapIn(this.name, { variant })
        },
    }
  },
})

/**
 * An image uploaded for the lesson. The body keeps its mediaId only (signed addresses expire);
 * `src` is filled from the lesson's `imageUrls` while editing and dropped by `bodyOf`. Images
 * pasted from elsewhere have no mediaId and are not taken.
 */
const LessonImage = Node.create({
  name: 'image',
  group: 'block',
  atom: true,
  draggable: true,
  selectable: true,
  addAttributes: () => ({
    mediaId: { default: null, parseHTML: (element) => element.getAttribute('data-media-id') },
    alt: { default: '' },
    width: { default: null },
    height: { default: null },
    src: { default: null },
  }),
  parseHTML: () => [{ tag: 'img[data-media-id]' }],
  renderHTML: ({ HTMLAttributes }) => {
    const { mediaId, ...rest } = HTMLAttributes
    return ['img', mergeAttributes(rest, { 'data-media-id': mediaId })]
  },
})

/** Only web and mail addresses, as the server and the learner's page. */
export function isAllowedLink(href: string): boolean {
  try {
    return ['http:', 'https:', 'mailto:'].includes(new URL(href).protocol)
  } catch {
    return false
  }
}

/** What rich_text.py takes, no more. */
export const extensions = [
  StarterKit.configure({
    heading: { levels: [2, 3] }, // the lesson's title is the h1
    link: {
      openOnClick: false,
      defaultProtocol: 'https',
      isAllowedUri: (url) => isAllowedLink(url) || isAllowedLink(`https://${url}`),
      shouldAutoLink: isAllowedLink,
    },
  }),
  TableKit.configure({ table: { resizable: false } }),
  Callout,
  LessonImage,
  // Reading positions point at the top-level blocks: they keep their id through edits.
  UniqueID.configure({
    types: [
      'paragraph',
      'heading',
      'bulletList',
      'orderedList',
      'blockquote',
      'horizontalRule',
      'codeBlock',
      'callout',
      'table',
      'image',
    ],
    generateID: () => crypto.randomUUID().replaceAll('-', '').slice(0, 12),
  }),
]

/** The body to save: without the empty lines the editor keeps at the end to type in. */
export function bodyOf(editor: Editor): JSONContent {
  const doc = editor.getJSON()
  const content = [...(doc.content ?? [])]
  while (content.at(-1)?.type === 'paragraph' && !content.at(-1)?.content?.length) content.pop()
  return { type: 'doc', content: content.map(withoutSrc) }
}

function withoutSrc(node: JSONContent): JSONContent {
  if (node.type === 'image' && node.attrs) {
    const attrs = { ...node.attrs }
    delete attrs.src // signed addresses expire
    return { ...node, attrs }
  }
  return node.content ? { ...node, content: node.content.map(withoutSrc) } : node
}

function withSrc(node: JSONContent, urls: Record<string, string>): JSONContent {
  if (node.type === 'image') {
    return { ...node, attrs: { ...node.attrs, src: urls[String(node.attrs?.mediaId)] ?? null } }
  }
  return node.content ? { ...node, content: node.content.map((n) => withSrc(n, urls)) } : node
}

/** For comparing bodies: ids say nothing about the text. */
export const fingerprint = (body: JSONContent) =>
  JSON.stringify(body, (key, value: unknown) => (key === 'id' ? undefined : value))

/** Undefined for no text at all, which the editor's document may not be. */
export function toEditorContent(
  body: Record<string, unknown> | null,
  imageUrls: Record<string, string> = {},
): JSONContent | undefined {
  const doc = body as JSONContent | null
  return doc?.content?.length ? withSrc(doc, imageUrls) : undefined
}
