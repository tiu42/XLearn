import * as React from "react"
import { cva, type VariantProps } from "class-variance-authority"
import { cn } from "cn"
import { XIcon } from "lucide-react"

const alertVariants = cva(
  "group/alert relative grid w-full gap-0.5 rounded-lg border px-2.5 py-2 text-left text-sm has-data-[slot=alert-action]:relative has-data-[slot=alert-action]:pr-18 has-[>svg]:grid-cols-[auto_1fr] has-[>svg]:gap-x-2 *:[svg]:row-span-2 *:[svg]:translate-y-0.5 *:[svg]:text-current *:[svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default: "bg-card text-card-foreground",
        destructive:
          "bg-card text-destructive *:data-[slot=alert-description]:text-destructive/90 *:[svg]:text-current",
        // Figma login errors (363:20358): orange border and tint, secondary text.
        warning:
          "rounded-[10px] border-warning bg-warning-subtle px-3.5 py-3 text-text-secondary *:[svg]:text-warning *:data-[slot=alert-description]:text-text-secondary",
        success:
          "rounded-[10px] border-success/30 bg-success-subtle px-3.5 py-3 text-text-secondary *:[svg]:text-success *:data-[slot=alert-description]:text-text-secondary",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
)

/** The notices closed since the page was loaded, by dismissKey. */
const dismissed = new Set<string>()

type AlertProps = React.ComponentProps<"div"> &
  VariantProps<typeof alertVariants> & {
    /** Shows a close button; closed until the notice is drawn anew. */
    dismissible?: boolean
    /** Closable too, and stays closed on the other pages until the browser reloads. */
    dismissKey?: string
    /** Closable too, for the one who holds the message to drop it. */
    onDismiss?: () => void
  }

function Alert({
  className,
  variant,
  dismissible = false,
  dismissKey,
  onDismiss,
  children,
  ...props
}: AlertProps) {
  const [closed, setClosed] = React.useState(false)
  const closable = dismissible || dismissKey !== undefined || onDismiss !== undefined
  if (dismissKey === undefined ? closed : dismissed.has(dismissKey)) return null
  return (
    <div
      data-slot="alert"
      role="alert"
      className={cn(alertVariants({ variant }), closable && "pr-12", className)}
      {...props}
    >
      {children}
      {closable ? (
        <button
          type="button"
          aria-label="Đóng thông báo"
          className="absolute top-1.5 right-1.5 flex size-8 items-center justify-center rounded-lg text-muted-foreground outline-none hover:bg-foreground/5 hover:text-foreground focus-visible:ring-3 focus-visible:ring-ring/50"
          onClick={() => {
            if (onDismiss) return onDismiss()
            if (dismissKey !== undefined) dismissed.add(dismissKey)
            setClosed(true)
          }}
        >
          <XIcon aria-hidden className="size-4" />
        </button>
      ) : null}
    </div>
  )
}

function AlertTitle({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="alert-title"
      className={cn(
        "font-medium group-has-[>svg]/alert:col-start-2 [&_a]:underline [&_a]:underline-offset-3 [&_a]:hover:text-foreground",
        className
      )}
      {...props}
    />
  )
}

function AlertDescription({
  className,
  ...props
}: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="alert-description"
      className={cn(
        "text-sm text-balance text-muted-foreground md:text-pretty [&_a]:underline [&_a]:underline-offset-3 [&_a]:hover:text-foreground [&_p:not(:last-child)]:mb-4",
        className
      )}
      {...props}
    />
  )
}

function AlertAction({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      data-slot="alert-action"
      className={cn("absolute top-2 right-2", className)}
      {...props}
    />
  )
}

export { Alert, AlertTitle, AlertDescription, AlertAction }
