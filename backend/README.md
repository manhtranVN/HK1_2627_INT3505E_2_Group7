# MNP Backend (`/api/v1`) — Hướng dẫn tích hợp Tuần 13

Backend Flask tuân theo mô hình 4 lớp **API (`app/api`) -> Service (`app/services`) -> Repository (`app/repositories`) -> Schema/DTO (`app/schemas`)**, dùng chung 8 bảng ORM trong `app/models/` và xử lý lỗi RFC 7807 tại `app/errors/`.

## Endpoint cốt lõi đã triển khai (Mạnh - `feat/w13-backend-core`)

- `GET /api/v1/health` — Kiểm tra sống service + ping database thật (`SELECT 1`)
- `POST /api/v1/auth/register`, `POST /api/v1/auth/login`, `GET /api/v1/auth/me` — Bcrypt + JWT HS256 (`sub`, `role`)
- `GET /api/v1/genres`, `POST /api/v1/genres` — Danh mục & tạo thể loại (Admin)
- `GET /api/v1/movies`, `POST /api/v1/movies`, `GET/PATCH/DELETE /api/v1/movies/{movieId}` — Phân trang `PageMeta`, lọc `q/genre/year`, sắp xếp, che phim `hidden` (`404`), xóa mềm (`204`)
- `GET /docs`, `GET /openapi.yaml` — Swagger UI trỏ trực tiếp vào hợp đồng `openapi/openapi.yaml`

## Slot tích hợp cho thành viên khác

- **QPhong (`feat/w13-db-me-api`):** dùng `app.extensions.db`, 8 models sẵn trong `app/models/`, viết Alembic migrations + `scripts/seed.py`, tạo `me_bp` tại `app/api/me.py` và đăng ký vào `api_v1` trong `app/api/__init__.py`. Dùng `@jwt_required` + `g.current_user_id`.
- **TPhong (`feat/w13-docker-demo`):** dùng `wsgi:app` với PostgreSQL 15 qua `DATABASE_URL` từ `.env` (tham khảo `.env.example` ở thư mục gốc).
- **Nguyên (`feat/w13-ai-qa`):** tạo `recommendations_bp` và đăng ký vào `api_v1` trong `app/api/__init__.py`, dùng `app.extensions.db` và `app/schemas/movie_schema.serialize_movie_summary`.

## Chạy kiểm thử

```sh
python -m pytest -v tests/pytest
```
