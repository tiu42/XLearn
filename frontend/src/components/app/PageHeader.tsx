import type { ReactNode } from 'react'

type PageHeaderProps = {
  title: string
  /** Right after the title, e.g. its status. */
  tag?: ReactNode
  description?: ReactNode
}

export function PageHeader({ title, tag, description }: PageHeaderProps) {
  return (
    <header className="mb-6">
      <div className="text-[28px] leading-9">
        <h1 className="inline font-semibold tracking-[-0.56px] wrap-anywhere">{title}</h1>
        {tag ? <span className="ml-3 inline-flex align-middle">{tag}</span> : null}
      </div>
      {description ? <p className="mt-1 text-[15px] leading-[22.5px] text-text-secondary">{description}</p> : null}
    </header>
  )
}
