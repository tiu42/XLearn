import { useQuery } from '@tanstack/react-query'

import { EmptyState } from '@/components/app/EmptyState'
import { PageHeader } from '@/components/app/PageHeader'
import { CourseResults } from '@/components/app/course/CourseResults'
import { formatDuration, LEVEL_LABEL, type CourseLevel } from '@/components/app/course/format'
import {
  FilterButton,
  FilterGroup,
  SearchBox,
  Toolbar,
  ViewSwitch,
} from '@/components/app/course/Toolbar'
import { PAGE_SIZE } from '@/components/app/course/view'
import { Button } from '@/components/ui/button'
import { useCursorPager } from '@/lib/use-cursor-pager'

import { catalogQuery, categoriesQuery } from './api'
import { toCatalogItem } from './items'
import { DURATIONS, type CatalogSearch } from './search'

const LEVELS = (Object.keys(LEVEL_LABEL) as CourseLevel[]).map((value) => ({
  value,
  label: LEVEL_LABEL[value],
}))
const DURATION_OPTIONS = DURATIONS.map((value) => ({
  value,
  label: `Tối đa ${formatDuration(value)}`,
}))

type CatalogPageProps = {
  search: CatalogSearch
  onSearchChange: (patch: Partial<CatalogSearch>) => void
}

/** SCR-L04 Danh mục khóa học (UC-02 step 2). Figma 318:15963, 318:16581, 363:21217. */
export function CatalogPage({ search, onSearchChange }: CatalogPageProps) {
  const view = search.view ?? 'grid'
  const pager = useCursorPager(JSON.stringify(search))

  const categories = useQuery(categoriesQuery)
  const category = categories.data?.find((c) => c.slug === search.category)
  // Only the top level can be chosen; it stays chosen when the link points to one of its sub-categories.
  const rootId = category?.parentId ?? category?.id
  const roots = categories.data?.filter((c) => !c.parentId) ?? []

  const query = useQuery({
    ...catalogQuery({
      q: search.q,
      categoryId: category?.id,
      level: search.level,
      maxMinutes: search.maxMinutes,
      limit: PAGE_SIZE,
      cursor: pager.cursor,
    }),
    // The URL has the slug, the API wants the id: wait for the categories.
    enabled: !search.category || !categories.isPending,
  })

  const filtered = Boolean(search.q || category || search.level || search.maxMinutes)
  const clear = () =>
    onSearchChange({
      q: undefined,
      category: undefined,
      level: undefined,
      maxMinutes: undefined,
    })

  return (
    <>
      <PageHeader
        title="Danh mục khóa học"
        description="Khám phá khóa học và đăng ký chỉ với một bước."
      />
      <Toolbar
        left={
          <SearchBox
            value={search.q ?? ''}
            placeholder="Tìm khóa học…"
            onChange={(q) => onSearchChange({ q: q || undefined })}
          />
        }
      >
        <FilterButton
          activeCount={[category, search.level, search.maxMinutes].filter(Boolean).length}
          onClear={() =>
            onSearchChange({ category: undefined, level: undefined, maxMinutes: undefined })
          }
        >
          <FilterGroup
            label="Danh mục"
            options={roots.map((c) => ({ value: c.slug, label: c.name }))}
            value={roots.find((c) => c.id === rootId)?.slug}
            onChange={(slug) => onSearchChange({ category: slug })}
          />
          <FilterGroup
            label="Cấp độ"
            options={LEVELS}
            value={search.level}
            onChange={(level) => onSearchChange({ level })}
          />
          <FilterGroup
            label="Thời lượng"
            options={DURATION_OPTIONS}
            value={search.maxMinutes}
            onChange={(maxMinutes) => onSearchChange({ maxMinutes })}
          />
        </FilterButton>
        <ViewSwitch
          view={view}
          onChange={(v) => onSearchChange({ view: v === 'list' ? 'list' : undefined })}
        />
      </Toolbar>
      <CourseResults
        view={view}
        pager={pager}
        query={query}
        items={query.data?.items.map(toCatalogItem)}
        totalCount={query.data?.totalCount ?? 0}
        nextCursor={query.data?.page.nextCursor}
        empty={
          filtered ? (
            <EmptyState
              title="Không tìm thấy khóa học phù hợp"
              description="Thử từ khóa khác hoặc bỏ bớt bộ lọc danh mục, cấp độ, thời lượng."
              action={
                <Button variant="outline" size="m" className="bg-surface" onClick={clear}>
                  Xóa bộ lọc
                </Button>
              }
            />
          ) : (
            <EmptyState
              title="Chưa có khóa học nào dành cho phòng ban của bạn"
              description="Khi có khóa mở tự đăng ký cho phòng ban của bạn, khóa sẽ hiện ở đây."
            />
          )
        }
      />
    </>
  )
}
