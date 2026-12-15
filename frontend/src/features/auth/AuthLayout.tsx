import type { ReactNode } from 'react'

import featureCheck from '@/assets/brand/feature-check.svg'
import logoIcon from '@/assets/brand/logo-icon.svg'

const FEATURES = [
  'Bài học ngắn, có AI hỗ trợ ngay trong bài',
  'Kỳ thi trực tuyến an toàn với Safe Exam Browser',
  'Chứng chỉ nội bộ được cấp tự động khi đạt',
]

/** Figma "[Learner] Đăng nhập" (318:15152): brand panel on the left, form on the right. */
export function AuthLayout({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-svh bg-background">
      <aside className="hidden w-[640px] shrink-0 flex-col justify-between bg-brand-subtle px-16 pt-14 pb-12 lg:flex">
        <div className="flex items-center gap-2.5">
          <img src={logoIcon} alt="" width={96} height={96} className="size-24" />
          <span className="text-2xl leading-[26px] font-semibold tracking-[1px]">LEARN</span>
        </div>

        <div className="flex flex-col gap-5">
          <p className="text-xs leading-4 font-semibold tracking-[0.48px] text-primary-700 uppercase">
            Hệ thống đào tạo nội bộ
          </p>
          <h1 className="w-[512px] text-[44px] leading-[56px] font-semibold tracking-[-0.88px]">
            Học mỗi ngày,
            <br />
            tiến bộ mỗi tuần.
          </h1>
          <p className="w-[480px] text-[15px] leading-6 text-text-secondary">
            Khóa học, kỳ thi và chứng chỉ của bạn – tất cả ở một nơi. Đăng nhập bằng tài khoản
            công ty để tiếp tục lộ trình học.
          </p>
          <ul className="flex flex-col gap-3 pt-3">
            {FEATURES.map((feature) => (
              <li key={feature} className="flex items-center gap-3 text-sm leading-[21px]">
                <span className="flex size-7 items-center justify-center rounded-[14px] bg-surface">
                  <img src={featureCheck} alt="" width={24} height={24} className="size-4" />
                </span>
                {feature}
              </li>
            ))}
          </ul>
        </div>

        <p className="text-[13px] leading-5 text-muted-foreground">
          © 2026 XLearn · Phiên bản dành cho doanh nghiệp
        </p>
      </aside>

      <main className="flex flex-1 items-center justify-center px-6 py-12">
        <div className="w-full max-w-[400px]">{children}</div>
      </main>
    </div>
  )
}
