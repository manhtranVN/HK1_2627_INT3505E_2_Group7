# Báo cáo tiến độ Tuần 13 (Implementation Review)

**Movie Navigator Promax (MNP) · INT3505E · Nhóm 7**  
**Mốc báo cáo:** 30/11/2026 · **Tổng hợp:** Nguyên

Mục tiêu Tuần 13 là chuyển hóa hợp đồng OpenAPI 3.0.3 (`openapi/openapi.yaml`, 21 operations) thành backend Flask 4 lớp chạy thật kết nối PostgreSQL 15, chứng minh luồng End-to-End có dữ liệu thực, không dùng mock JSON, không lộ secrets và đạt tối thiểu 15/21 endpoints (~70% MVP).

## 1. Tiếp thu góp ý Tuần 12

- **Thống nhất thuật ngữ fallback:** Đồng bộ tên chiến lược `popular_fallback` giữa `openapi/openapi.yaml`, tài liệu kiến trúc (`docs/design/architecture.md`) và tầng service thật.
- **Sửa lỗi đường dẫn Swagger/mock:** Chuyển Swagger UI trỏ trực tiếp vào backend Flask thật (`/api/v1`) thay vì Prism mock trả `404`.
- **Chứng minh bằng hệ thống thật:** Toàn bộ luồng Auth, Catalog, `/me/*`, AI Recommendations và lỗi RFC 7807 (`400/401/403/404/409/422`) đều thực thi trên Flask + SQLAlchemy + Alembic/PostgreSQL, có log kiểm thử tự động lưu trong `docs/evidence/`.

## 2. Việc đã làm và bằng chứng theo thành viên

| Thành viên | Nhánh Git | Kết quả Tuần 13 | Bằng chứng |
| --- | --- | --- | --- |
| **Mạnh** | `feat/w13-backend-core` | Dựng khung Flask 4 lớp (`api/services/repositories/schemas/security/errors`), Global RFC 7807 handler, JWT/Bcrypt/RBAC, 8 ORM models, 11 ops System/Auth/Catalog CRUD và nâng cấp `openapi.yaml` v1.0.0. | Commit `92e4648`, [w13-core-pytest-report.txt](evidence/w13-core-pytest-report.txt) (11/11 passed). |
| **QPhong** | `feat/w13-db-me-api` | Hoàn thiện Alembic migration 8 bảng/10 FK/CHECK/Indexes, script `backend/scripts/seed.py` idempotent (3 users, 8 genres, 12 movies gồm 2 phim ẩn) và đủ 8 ops `/me/*` (PUT idempotent, chống IDOR). | Commits `5c06030`, `30708ca`, `d9c9075`, `cb93619`, [w13-qphong-pytest-report.txt](evidence/w13-qphong-pytest-report.txt) (20/20 passed). |
| **TPhong** | `feat/w13-docker-demo` | Dựng `docker-compose.yml` (PostgreSQL 15 + Flask + Swagger UI), `Dockerfile`, `entrypoint.sh`, `.env.example`; cài đặt stream video HTTP 206 (`api/media.py` + 3 video mẫu); sửa docs Tuần 12 và kịch bản demo. | Commits `9bcb267`, `ccccd9a`, `1f6de4b`, `3ea8b0f`, `docs/demo/demo-script-w13.md`, `docs/evidence/w13-docker-demo-check.txt`. |
| **Nguyên** | `feat/w13-ai-qa` | Triển khai 2 API AI Recommendations (`GET /me/recommendations`, `GET /movies/{movieId}/similar`) dùng TF-IDF + cosine similarity (`scikit-learn`) nối DB thật với đủ 3 chiến lược (`content_based` → `genre_fallback` → `popular_fallback`); viết bộ `pytest` mở rộng (AI, E2E, negative 4xx, IDOR) và Postman Collection 23 requests. | `backend/app/{api,services,repositories,schemas}/recommendation*`, `tests/pytest/test_recommendations.py`, `tests/pytest/test_e2e_and_security.py`, `tests/postman/`, [w13-ai-qa-pytest-report.txt](evidence/w13-ai-qa-pytest-report.txt) (27/27 passed). |

**Tổng độ phủ API:** 21/21 operations theo OpenAPI v1.0.0 + endpoint media HTTP 206 đã có code triển khai trên 4 nhánh (vượt mốc tối thiểu 15/21).

## 3. Việc chưa xong & vấn đề cần hỗ trợ

- **Tích hợp lên `main`:** 4 nhánh Tuần 13 hiện nằm riêng; cả nhóm cần mở PR và merge lần lượt (`w13-backend-core` → `w13-docker-demo` → `w13-db-me-api` → `w13-ai-qa`) vào `main` và giải quyết xung đột nhỏ tại `backend/app/api/__init__.py` và `backend/requirements.txt`.
- **Chạy Newman trên Docker PostgreSQL 15 mới sạch:** Sau khi merge lên `main`, cần chạy `docker compose up -d` trên máy có Docker để chạy full `newman run tests/postman/mnp-week13-qa.postman_collection.json -e tests/postman/mnp-local.postman_environment.json` và bổ sung log Newman vào `docs/evidence/`.
- **GitHub Issues & Slide chung:** Rà soát đóng các issue đã hoàn thành và ghép nội dung Slide 1, 5, 6 vào deck 6 slide do TPhong điều phối trước buổi tổng duyệt Demo.

## 4. Kế hoạch Tuần 14

| Phụ trách | Đầu việc trọng tâm Tuần 14 |
| --- | --- |
| **Mạnh** | Ổn định backend trên `main`, tinh chỉnh hiệu năng truy vấn Catalog/Auth, hỗ trợ tích hợp React Web + Admin UI. |
| **QPhong** | Tinh chỉnh schema/index nếu có phản hồi Implementation Review, bổ sung test tích hợp `/me/*` với Frontend. |
| **TPhong** | Hoàn thiện Docker Compose full-stack (PostgreSQL + Flask + React), tối ưu phát video HTTP 206 và chuẩn bị Demo cuối kỳ. |
| **Nguyên** | Đánh giá chất lượng gợi ý TF-IDF trên tập dữ liệu mở rộng, triển khai lộ trình **AI Alternate Ending** (thiết kế prompt/endpoint sinh cái kết thay thế theo ngữ cảnh phim, kiểm soát an toàn & thời gian phản hồi) và duy trì regression QA (pytest + Newman). |
