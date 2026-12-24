import * as React from "react"
import { cn } from "cn"
import { XIcon } from "lucide-react"
import { Dialog as DialogPrimitive } from "radix-ui"

import { ScrollArea } from "@/components/app/ScrollArea"

const Dialog = DialogPrimitive.Root

/** A form over the page (Figma "Hộp thoại", 339:16339): title, scrolling body, buttons. */
function DialogContent({
  className,
  title,
  children,
  ...props
}: Omit<React.ComponentProps<typeof DialogPrimitive.Content>, "title"> & { title: string }) {
  return (
    <DialogPrimitive.Portal>
      <DialogPrimitive.Overlay
        data-slot="dialog-overlay"
        className="fixed inset-0 z-50 bg-black/40 data-open:animate-in data-open:fade-in-0 data-closed:animate-out data-closed:fade-out-0"
      />
      <DialogPrimitive.Content
        data-slot="dialog-content"
        aria-describedby={undefined}
        className={cn(
          "fixed top-1/2 left-1/2 z-50 flex max-h-[calc(100dvh-2rem)] w-[560px] max-w-[calc(100%-2rem)] -translate-x-1/2 -translate-y-1/2 flex-col rounded-2xl border bg-surface shadow-[0_16px_48px_0_rgb(0_0_0/0.2)] outline-none data-open:animate-in data-open:fade-in-0 data-open:zoom-in-95 data-closed:animate-out data-closed:fade-out-0 data-closed:zoom-out-95 motion-reduce:animate-none",
          className
        )}
        {...props}
      >
        <DialogPrimitive.Title className="shrink-0 pt-6 pr-16 pb-4 pl-7 text-lg leading-[26px] font-semibold tracking-[-0.18px]">
          {title}
        </DialogPrimitive.Title>
        {children}
        {/* Last, so that the first field gets the focus when the dialog opens. */}
        <DialogPrimitive.Close className="absolute top-5 right-5 flex size-9 items-center justify-center rounded-lg text-muted-foreground outline-none hover:bg-subtle focus-visible:ring-3 focus-visible:ring-ring/50">
          <XIcon className="size-4" />
          <span className="sr-only">Đóng</span>
        </DialogPrimitive.Close>
      </DialogPrimitive.Content>
    </DialogPrimitive.Portal>
  )
}

/** Scrolls when the dialog is taller than the screen, with the thumb of the pages. */
function DialogBody({ className, children }: { className?: string; children: React.ReactNode }) {
  return (
    <ScrollArea
      className="min-h-0 flex-1"
      contentClassName={cn("flex min-h-full flex-col gap-4 px-7 pt-1 pb-1", className)}
    >
      {children}
    </ScrollArea>
  )
}

function DialogFooter({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="dialog-footer"
      className={cn("flex flex-wrap justify-end gap-3 px-7 pt-4 pb-6", className)}
      {...props}
    />
  )
}

const DialogClose = DialogPrimitive.Close

export { Dialog, DialogBody, DialogClose, DialogContent, DialogFooter }
