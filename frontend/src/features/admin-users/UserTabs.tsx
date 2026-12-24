import type { ReactNode } from 'react'
import { Link } from '@tanstack/react-router'

import { PAGE_TAB, PageTabs } from '@/components/app/PageTabs'

/** "Thêm từng người" · "Nhập từ Excel" (Figma 353:20295), with the page's buttons beside. */
export function UserTabs({ actions }: { actions?: ReactNode }) {
  return (
    <PageTabs label="Cách thêm người dùng" actions={actions}>
      <Link to="/admin/users/new" className={PAGE_TAB}>
        Thêm từng người
      </Link>
      <Link to="/admin/users/import" className={PAGE_TAB}>
        Nhập từ Excel
      </Link>
    </PageTabs>
  )
}
