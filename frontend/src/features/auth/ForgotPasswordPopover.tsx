import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'

/** Figma "Popover · Quên mật khẩu" (363:20541). UC-01 6b: no self-service reset. */
export function ForgotPasswordPopover() {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          className="text-sm leading-[21px] font-semibold text-primary-700 hover:underline focus-visible:underline focus-visible:outline-none"
        >
          Quên mật khẩu?
        </button>
      </PopoverTrigger>
      <PopoverContent
        align="end"
        className="flex w-[300px] flex-col gap-2 rounded-xl border-border px-4 py-3.5 shadow-[0px_8px_24px_0px_#00000026]"
      >
        <p className="text-sm leading-[21px] font-semibold">Quên mật khẩu?</p>
        <p className="text-[13px] leading-5 text-text-secondary">
          XLearn không tự cấp lại mật khẩu. Liên hệ quản trị viên để được cấp mật khẩu mới.
        </p>
      </PopoverContent>
    </Popover>
  )
}
