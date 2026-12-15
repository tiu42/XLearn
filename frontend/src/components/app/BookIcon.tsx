import type { SVGProps } from 'react'

/** Figma Icon/Book (58:68); lucide has no match. Same path, coloured by currentColor. */
export function BookIcon(props: SVGProps<SVGSVGElement>) {
  return (
    <svg
      viewBox="0 0 15 15"
      fill="none"
      stroke="currentColor"
      strokeWidth={1.125}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden
      {...props}
    >
      <path d="M2.5 3.4375C2.5 3.18886 2.59877 2.9504 2.77459 2.77459C2.9504 2.59877 3.18886 2.5 3.4375 2.5H6.875V11.875H3.4375C3.18886 11.875 2.9504 11.9738 2.77459 12.1496C2.59877 12.3254 2.5 12.5639 2.5 12.8125V3.4375ZM12.5 3.4375C12.5 3.18886 12.4012 2.9504 12.2254 2.77459C12.0496 2.59877 11.8111 2.5 11.5625 2.5H8.125V11.875H11.5625C11.8111 11.875 12.0496 11.9738 12.2254 12.1496C12.4012 12.3254 12.5 12.5639 12.5 12.8125V3.4375Z" />
    </svg>
  )
}
