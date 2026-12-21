import * as React from "react"
import { cn } from "cn"
import { CircleAlertIcon, XIcon } from "lucide-react"
import { Toast as ToastPrimitive } from "radix-ui"

/** A short notice at the bottom of the screen, gone after a while or with ✕. */
function Toast({
  title,
  children,
  className,
  ...props
}: Omit<React.ComponentProps<typeof ToastPrimitive.Root>, "title"> & { title: string }) {
  return (
    <ToastPrimitive.Provider label="Thông báo" swipeDirection="down" duration={7000}>
      <ToastPrimitive.Root
        data-slot="toast"
        className={cn(
          "flex items-start gap-3 rounded-xl border border-destructive/40 bg-surface py-3.5 pr-3 pl-4 shadow-[0_8px_32px_0_rgb(0_0_0/0.18)] data-[state=closed]:animate-out data-[state=closed]:fade-out-0 data-[state=open]:animate-in data-[state=open]:fade-in-0 data-[state=open]:slide-in-from-bottom-4 motion-reduce:animate-none",
          className
        )}
        {...props}
      >
        <CircleAlertIcon aria-hidden className="mt-0.5 size-[18px] shrink-0 text-destructive" />
        <div className="min-w-0 flex-1">
          <ToastPrimitive.Title className="text-sm leading-[21px] font-semibold">
            {title}
          </ToastPrimitive.Title>
          <ToastPrimitive.Description asChild>
            <div className="text-[13px] leading-5 text-text-secondary">{children}</div>
          </ToastPrimitive.Description>
        </div>
        <ToastPrimitive.Close
          aria-label="Đóng thông báo"
          className="rounded-md p-1 text-muted-foreground outline-none hover:bg-muted focus-visible:ring-3 focus-visible:ring-ring/50"
        >
          <XIcon className="size-4" />
        </ToastPrimitive.Close>
      </ToastPrimitive.Root>
      <ToastPrimitive.Viewport
        label="Thông báo ({hotkey})"
        className="fixed bottom-6 left-1/2 z-50 w-[440px] max-w-[calc(100%-2rem)] -translate-x-1/2 outline-none"
      />
    </ToastPrimitive.Provider>
  )
}

export { Toast }
