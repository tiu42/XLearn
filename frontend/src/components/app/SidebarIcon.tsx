import bell from '@/assets/sidebar/bell.svg'
import book from '@/assets/sidebar/book.svg'
import building from '@/assets/sidebar/building.svg'
import certificate from '@/assets/sidebar/certificate.svg'
import collapse from '@/assets/sidebar/collapse.svg'
import document from '@/assets/sidebar/document.svg'
import exam from '@/assets/sidebar/exam.svg'
import expand from '@/assets/sidebar/expand.svg'
import flag from '@/assets/sidebar/flag.svg'
import home from '@/assets/sidebar/home.svg'
import library from '@/assets/sidebar/library.svg'
import myCourses from '@/assets/sidebar/my-courses.svg'
import report from '@/assets/sidebar/report.svg'
import settings from '@/assets/sidebar/settings.svg'
import sparkle from '@/assets/sidebar/sparkle.svg'
import user from '@/assets/sidebar/user.svg'
import users from '@/assets/sidebar/users.svg'

/** Figma exports, cropped to the drawing; `y` is for the ones not centred in the 18 px box. */
const ICONS = {
  bell: { src: bell, y: 0.6 },
  book: { src: book, y: 2.1 },
  building: { src: building },
  certificate: { src: certificate, y: 1.35 },
  // Exported at 24 px.
  collapse: { src: collapse, size: 14.85 },
  document: { src: document },
  exam: { src: exam },
  expand: { src: expand, size: 14.85 },
  flag: { src: flag },
  home: { src: home },
  library: { src: library },
  myCourses: { src: myCourses },
  report: { src: report },
  settings: { src: settings },
  sparkle: { src: sparkle },
  user: { src: user },
  users: { src: users },
} satisfies Record<string, { src: string; y?: number; size?: number }>

export type SidebarIconName = keyof typeof ICONS

/** The SVG is a mask, so the icon takes the text colour of the item around it. */
export function SidebarIcon({ name }: { name: SidebarIconName }) {
  const icon: { src: string; y?: number; size?: number } = ICONS[name]
  return (
    <span
      aria-hidden
      className="size-[18px] shrink-0 bg-current"
      style={{
        maskImage: `url("${icon.src}")`,
        maskRepeat: 'no-repeat',
        maskPosition: `center ${icon.y === undefined ? 'center' : `${icon.y}px`}`,
        maskSize: icon.size ? `${icon.size}px` : 'auto',
      }}
    />
  )
}
