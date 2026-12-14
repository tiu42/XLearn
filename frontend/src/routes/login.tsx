import { createFileRoute } from '@tanstack/react-router'

// Placeholder: the login form (UC-01) is built in step 2.
export const Route = createFileRoute('/login')({
  component: LoginPage,
})

function LoginPage() {
  return (
    <div className="flex min-h-svh items-center justify-center">
      <p className="text-muted-foreground">Trang đăng nhập (UC-01) — sẽ làm ở bước 2.</p>
    </div>
  )
}
