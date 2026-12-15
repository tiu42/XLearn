import type { ReactNode } from 'react'

type PageHeaderProps = {
  title: string
  description?: ReactNode
}

export function PageHeader({ title, description }: PageHeaderProps) {
  return (
    <header className="mb-6">
      <h1 className="text-[28px] leading-9 font-semibold tracking-[-0.56px]">{title}</h1>
      {description ? <p className="mt-1 text-[15px] leading-[22.5px] text-text-secondary">{description}</p> : null}
    </header>
  )
}
