# XLearn

LMS nội bộ có AI: trợ giảng RAG trong bài học và trợ lý soạn khóa học cho giảng viên.

| Thư mục | Nội dung |
| --- | --- |
| `frontend/` | Web App: React 19 + Vite + shadcn/ui + TanStack Router/Query (pnpm) |
| `backend/core` | `xlearn_core`: Core API (:8080) + Core Worker |
| `backend/ai` | `xlearn_ai`: AI Service (:8000) + Content Worker |
| `backend/shared` | `xlearn_shared`: mã dùng chung, không import hai app |
| `backend/db` | Migration Alembic (SQL viết tay), role và schema CSDL |

## Chạy local

Cần: Docker Desktop, [uv](https://docs.astral.sh/uv/), Node 22, pnpm; FFmpeg nếu muốn tải video lên.

### Cài đặt lần đầu

```bash
# Ở thư mục gốc: Postgres 16 + pgvector, Redis 7, SeaweedFS (S3: ảnh, slide, video, tệp đính kèm)
docker compose up -d --wait

# Trong backend/
cp .env.example .env
uv sync
uv run alembic -c db/alembic.ini upgrade head
uv run python -m xlearn_core.cli gen-keys                  # khóa RSA ký access token (.keys/)
uv run python -m xlearn_core.cli seed-dev                  # chỉ với database trống, xem "Dữ liệu và tài khoản"

# Trong frontend/
pnpm install
```

### Chạy hằng ngày

Mở Docker Desktop, chạy `docker compose up -d --wait` ở thư mục gốc, rồi mỗi lệnh dưới đây một terminal:

| Thư mục | Lệnh | Tiến trình | Khi nào cần |
| --- | --- | --- | --- |
| `backend/` | `uv run uvicorn xlearn_core.main:app --reload --port 8080` | Core API | Luôn cần |
| `frontend/` | `pnpm dev` | Web, http://localhost:5173 | Luôn cần |
| `backend/` | `uv run python -m xlearn_core.worker` | Core Worker | Tự nộp bài hết giờ, nhắc hạn học |
| `backend/` | `uv run python -m xlearn_ai.worker` | Content Worker | Xử lý video và slide tải lên |
| `backend/` | `uv run uvicorn xlearn_ai.main:app --reload --port 8000` | AI Service | Chưa cần: chưa có tính năng AI |

Sau khi `git pull`: chạy lại `uv sync` và `uv run alembic -c db/alembic.ini upgrade head` trong `backend/`,
`pnpm install` trong `frontend/`.

Tắt: `Ctrl+C` ở từng terminal, rồi `docker compose stop`. Không dùng `docker compose down -v`: `-v` xóa
toàn bộ dữ liệu.

### Dữ liệu và tài khoản

Mật khẩu chung của mọi tài khoản dưới đây: `Hoc-tap-moi-ngay-2026`. Dùng cột ứng với dữ liệu đang có trong database:

| Vai trò | `seed-dev` | Bộ dữ liệu demo |
| --- | --- | --- |
| Admin | `admin@x.internal` | `admin@x.internal`, `tung.phan@x.internal` |
| Quản lý đào tạo | `instructor@x.internal` | `ha.nguyen@x.internal` |
| Người đào tạo | `instructor2@x.internal` | `tuan.ngo@x.internal` |
| Người đào tạo + Admin | `multi@x.internal` | |
| Người học | `learner@x.internal` | `hang.nguyen@x.internal` |
| Người học, phải đổi mật khẩu ở lần đăng nhập đầu | `newbie@x.internal` | |

- **`seed-dev`**: tạo tài khoản, phòng ban, danh mục, 14 khóa học và các kỳ thi mẫu; `learner@x.internal`
  (Phòng Kinh doanh Hà Nội) đã tham gia 6 khóa. Chạy lại không tạo trùng.
- **Bộ dữ liệu demo**: 104 tài khoản, 20 khóa học. Bộ này không nằm trong repo, chỉ có trong database đã
  được nạp sẵn. Đừng chạy `seed-dev` lên database đó, dữ liệu mẫu sẽ bị trộn vào.

Tạo user khác: `uv run python -m xlearn_core.cli create-user --email … --name … [--role ADMIN]`.

### Ghi chú

Tải video lên bài học cần Content Worker đang chạy và FFmpeg (`ffmpeg`, `ffprobe`) trong PATH, hoặc đặt
`XL_AI_FFMPEG_PATH`, `XL_AI_FFPROBE_PATH` trong `backend/.env`. Bài slide hiện chỉ nhận tệp PDF; Content Worker
vẫn biết chuyển PPTX bằng LibreOffice, nhưng API chưa nhận PPTX cho tới khi LibreOffice được đóng gói cùng worker.

Mở web từ máy khác (demo trong LAN): đặt `XL_CORE_S3_PUBLIC_URL=http://<IP máy chạy>:8333` trong
`backend/.env` để trình duyệt tải được ảnh slide.

Nếu cổng 8080 đã bị chiếm, chạy Core API ở cổng khác, đặt `XL_DEV_CORE_URL=http://localhost:<cổng>` trong
`frontend/.env.local` rồi chạy lại `pnpm dev`. Web gọi API qua `/api/v1`, Vite proxy tới Core API.

Trên Windows, psycopg async không chạy với event loop mặc định (Proactor).
`--reload` tự dùng Selector; nếu chạy không có `--reload` thì thêm
`--loop asyncio:SelectorEventLoop`.

## Hợp đồng API

`backend/openapi/` (OpenAPI 3.1) là nguồn sự thật. Sửa YAML trước, rồi trong `frontend/`
chạy `pnpm gen:api` để bundle và sinh `src/lib/api-client/schema.generated.ts`.
Test `core/tests/test_openapi_routes.py` báo route FastAPI thiếu hoặc thừa so với đặc tả.

## Kiểm tra

```bash
# backend/
uv run pytest            # test CSDL tự bỏ qua nếu Postgres chưa chạy
uv run ruff check . && uv run ruff format --check .
uv run mypy shared/src core/src ai/src
uv run lint-imports      # ranh giới module (10.6)

# frontend/
pnpm lint
pnpm test                # Vitest + Testing Library (src/**/*.test.ts(x))
pnpm build               # sinh routeTree, tsc, vite build
pnpm exec playwright install chromium   # lần đầu
XL_E2E_BASE_URL=http://localhost:5173 pnpm e2e   # Playwright (e2e/): cần app đang chạy với seed-dev
```

## Production (Docker Compose)

Bốn tiến trình backend (Core API, Core Worker, AI Service, Content Worker) chạy từ hai image
(`infra/docker/api.Dockerfile`, `ai.Dockerfile`); web là NGINX phục vụ file Vite và chuyển
`/api/v1` tới Core API (`infra/docker/web.Dockerfile`, `nginx.conf`). Dịch vụ `migrate` chạy
Alembic và tạo bucket trước khi các app khởi động. Stack dev (`docker-compose.yml`) không bị đụng.

```bash
cp infra/env.prod.example .env.prod      # sửa mọi giá trị
mkdir -p infra/secrets                   # khóa JWT (gitignored)
(cd backend && uv run python -m xlearn_core.cli gen-keys) && cp backend/.keys/*.pem infra/secrets/
docker compose -f docker-compose.prod.yml --env-file .env.prod up -d --build
# Admin đầu tiên (hỏi mật khẩu ban đầu)
docker compose -f docker-compose.prod.yml --env-file .env.prod run --rm -it core-api \
  python -m xlearn_core.cli create-user --email admin@x.internal --name "Quản trị" --role ADMIN
```

TLS do proxy của công ty đặt trước cổng web đảm nhận (hoặc thêm `listen 443 ssl` vào
`nginx.conf`). `XL_S3_PUBLIC_URL` phải là địa chỉ trình duyệt tới được: link tải và tải lên
video đều là URL ký sẵn trỏ thẳng vào object storage.
