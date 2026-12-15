# Changelog

Ghi nhận các thay đổi của dự án MNP, Movie Navigator Promax, từ Tuần 11 đến Tuần 15.

## v1.0.0: Tuần 15, bảo đảm chất lượng và bảo vệ giai đoạn 2

### Tính năng chờ chốt sau Bước 2

* Nhánh `feat/w15-security-rate-limit` của QPhong: rate limit HTTP 429 theo IP cho `/api/v1/auth/login` và `/auth/register` kèm `Retry-After` và `X-RateLimit-*`, header bảo mật `nosniff` và `DENY`, rà soát CORS, bộ test `tests/pytest/test_security_w15.py` và báo cáo `docs/security/w15-security-review.md`.
* Nhánh `feat/w15-perf-test-report` của Nguyên: kịch bản load test `tests/perf/load_test.py` ở các mức 1, 10, 25 và 50 concurrent users, bộ nhớ đệm In-Memory Versioned TF-IDF Cache tự hủy khi dữ liệu thay đổi, cùng báo cáo `docs/evidence/w15-performance-evidence.md` và `docs/evidence/w15-test-report.md`.
* Nhánh `feat/w15-lifecycle-dx-v2` của Mạnh: header RFC 8594 gồm `Deprecation`, `Sunset` và `Link` trên `GET /api/v1/movies`, endpoint `GET /api/v2/movies`, script `tests/demo/consumer_v1_vs_v2.py`, tài liệu `docs/lifecycle/api-lifecycle-and-migration.md` và `docs/api/developer-experience-guide.md`.
* Nhánh `feat/w15-release-report-slides` của TPhong: tổng hợp `CHANGELOG.md` từ Tuần 11 đến Tuần 15, soạn kịch bản demo bảo vệ tại [`docs/demo/demo-script-w15.md`](docs/demo/demo-script-w15.md) và báo cáo cuối kỳ tại [`docs/progress-week15.md`](docs/progress-week15.md). Phần cập nhật đường dẫn trong [`README.md`](README.md), nghiệm thu Docker Compose sạch, chạy Newman trên PostgreSQL 15 và gắn tag `v1.0.0` thực hiện ở Bước 3.

## v0.14.0: Tuần 14, hoàn thiện MVP full-stack, 2026-12-09

### Tính năng mới

* Ứng dụng React 19, Vite và TypeScript trong `frontend/`, hợp nhất từ nhánh `feat/w14-frontend-mvp` tại commit `4c8376b` của Mạnh. Giao diện kết nối trực tiếp 21 trên 21 operations `/api/v1` và `/media/*` cho các trang khám phá, chi tiết phim kèm trình phát HTTP 206, đăng nhập, đăng ký, gợi ý AI, thư viện cá nhân và Admin Studio có kiểm tra quyền 403.
* Đóng gói `frontend/Dockerfile` dùng Node 22 và Nginx 1.27, cấu hình `frontend/nginx.conf` proxy `/api/` và `/media/` giữ nguyên header `Range`, và thêm service `frontend` cổng 3000 vào `docker-compose.yml`.
* Phân tích 4 API design patterns và các đánh đổi thiết kế so với Tuần 12 trong `docs/design/api-patterns-and-tradeoffs.md`.
* Middleware JSON structured logging trong `backend/app/logging_middleware.py`, hợp nhất từ nhánh `feat/w14-backend-hardening-tests` tại commit `dc4db5e` của QPhong. Middleware ghi `method`, `path`, `status`, `duration_ms` và `traceId` khớp với response RFC 7807, đồng thời che mật khẩu, JWT và header `Authorization`.
* Bổ sung hai bộ kiểm thử `tests/pytest/test_logging_and_edge_cases.py` và `tests/pytest/test_unit_services_and_validators.py`.

### Sửa lỗi và cải tiến

* Sửa lỗi ký tự xuống dòng CRLF trong `backend/entrypoint.sh` khi build Docker trên Windows bằng `.gitattributes` và lệnh `sed` trong `backend/Dockerfile`, theo các commit `ac959da` và `5eb19ef`.
* Tham số hóa `SWAGGER_PORT` trong `.env.example` và `docker-compose.yml` để tránh xung đột cổng 8080, theo commit `ac959da`.
* Tách các request công khai trên Frontend để không gửi JWT cũ từ `localStorage` tại các commit `492a038` và `b7547a3`, đồng thời sửa assertion schema `GenrePreferences` trong Postman collection tại commit `5eb19ef`.
* Bổ sung mã lỗi RFC 7807 `415 Unsupported Media Type`, kiểm tra hostname trong `is_valid_uri` và chuẩn hóa `parse_int_query` chặn dấu gạch dưới tại commit `2fdcb84`.
* Đồng bộ làm tròn 4 chữ số thập phân trước khi tie-break theo `movie.id` trong `RecommendationService` tại commit `0d4d4a9`, kèm 10 unit test đánh giá AI và đo độ trễ tại commit `3141b30`.
* Cập nhật `README.md` và kịch bản demo chính cùng phương án dự phòng trong `docs/demo/demo-script-w14.md`, theo các commit `ac959da` và `bcc0928`.

### Kiểm thử và nghiệm thu

* Đạt 95 trên 95 test `pytest` với 99% statement coverage, gồm 1.775 trên 1.801 câu lệnh, lưu trong `docs/evidence/w14-pytest-coverage-report.txt`.
* Đạt 23 trên 23 request Postman và Newman với 40 assertions trong `docs/evidence/w14-newman-postgres-report.txt`, và 0 lỗi khi chạy `npx @redocly/cli lint`.
* Nghiệm thu full-stack 4 container Docker gồm `db`, `backend`, `frontend` và `swagger-ui` trong `docs/evidence/w14-docker-demo-check.txt` tại commit `cd66f22`.

## v0.13.0: Tuần 13, implementation review trên Flask và PostgreSQL 15, 2026-12-01

### Tính năng mới

* Khung Flask 4 lớp và các API lõi từ nhánh `feat/w13-backend-core` tại commit `92e4648` của Mạnh: phân lớp `api`, `services`, `repositories`, `schemas`, `security`, `errors`, 8 ORM models, xử lý lỗi RFC 7807, JWT với Bcrypt và RBAC, 11 operations System, Auth và Catalog CRUD, cùng `openapi/openapi.yaml` bản 1.0.0 với 21 operations.
* Alembic migration 8 bảng, script `backend/scripts/seed.py` idempotent cho 3 tài khoản, 8 thể loại và 12 phim gồm 2 phim `hidden`, cùng 8 endpoint `/me/*` chống IDOR từ nhánh `feat/w13-db-me-api` của QPhong, từ commit `5c06030` đến `cb93619`.
* Cấu hình `docker-compose.yml` gồm `db` PostgreSQL 15, `backend` Flask với Gunicorn và `swagger-ui`, endpoint phát video HTTP 206 Partial Content trong `backend/app/api/media.py` kèm 3 video mẫu trong `static/videos/`, và kịch bản `docs/demo/demo-script-w13.md` từ nhánh `feat/w13-docker-demo` của TPhong tại commit `ac93913`.
* Hai API gợi ý `GET /me/recommendations` và `GET /movies/{movieId}/similar` dùng TF-IDF và cosine similarity qua `scikit-learn` với 3 chiến lược `content_based`, `genre_fallback` và `popular_fallback`, cùng bộ kiểm thử `pytest` và Postman collection 23 requests từ nhánh `feat/w13-ai-qa` của Nguyên, từ commit `b329301` đến `c535234`.

### Sửa lỗi và đồng bộ

* Thống nhất tên chiến lược `popular_fallback` giữa đặc tả OpenAPI, tài liệu kiến trúc và service.
* Chuyển Swagger UI trỏ về backend Flask thật tại `/api/v1` thay vì Prism mock.
* Căn chỉnh `TestingConfig.MEDIA_BASE_URL` khớp với endpoint `/media` và tổng hợp báo cáo `docs/evidence/w13-integrated-pytest-report.txt` với 33 trên 33 `pytest` đạt chuẩn tại commit `3f95fb5`.

## v0.12.0: Tuần 12, design review và hợp đồng OpenAPI, 2026-11-25

### Tính năng mới

* Chốt bài toán, phạm vi MVP và luồng người dùng mới trong `docs/project-brief.md`, kèm đặc tả 2 endpoint gợi ý AI trong `openapi/openapi.yaml` từ nhánh `feat/brief-ai-plan` tại commit `bc6ff7e` của Nguyên.
* Bàn giao ERD 8 bảng trong `docs/design/erd.svg`, tài liệu tách Resource Model khỏi DB Schema tại `docs/design/resource-vs-db.md` và đặc tả 8 thao tác `/me/*` từ nhánh `feat/data-model-me-api` tại commit `cdd1031` của QPhong.
* Sơ đồ kiến trúc Modular Monolith và phân tầng nội bộ trong `docs/design/architecture.md`, phân tích đánh đổi kỹ thuật trong `docs/design/tech-tradeoffs.md`, cấu hình Prism Mock Server và Swagger UI trong `mock/`, cùng các phản hồi JSON mẫu trong `docs/demo/responses/` từ nhánh `feat/arch-mock-demo` tại commit `4d35eb6` của TPhong.
* Đặc tả Auth và Catalog trong `openapi/openapi.yaml` từ nhánh `feat/openapi-core` tại commit `df61fb6` của Mạnh, đạt 0 lỗi khi kiểm tra bằng Redocly CLI.

## v0.11.0: Tuần 11, khởi tạo đề tài và quy ước nền tảng, 2026-11

### Khởi tạo

* Chốt đề tài MNP, Movie Navigator Promax, và chuyển các bài tập thực hành giai đoạn đầu vào thư mục `old_exercise/`.
* Thống nhất quy ước thiết kế API trong `docs/api/api-conventions.md` và mô tả v0.1 của `openapi/openapi.yaml`: URI versioning `/api/v1`, định danh UUID v4 do server cấp, phân trang `PageMeta`, xác thực JWT Bearer và chuẩn lỗi RFC 7807.
