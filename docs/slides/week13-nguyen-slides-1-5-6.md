# Nội dung Slide Tuần 13 — Phần của Nguyên (Slide 1, Slide 5, Slide 6)

> Tài liệu chuẩn bị để ghép vào bộ slide 6 trang Tuần 13 (TPhong điều phối).

---

## Slide 1 — Tiếp thu góp ý Tuần 12 & Mục tiêu Tuần 13

- **Tiếp thu từ Design Review Tuần 12:**
  - Đồng bộ tên chiến lược dự phòng `popular_fallback` xuyên suốt OpenAPI v1.0.0, tài liệu kiến trúc và code triển khai.
  - Khắc phục lỗi đường dẫn `/api/v1` trên Swagger UI bằng cách nối thẳng Swagger UI vào Flask backend thật.
  - Chuyển từ dữ liệu mock tĩnh sang kiểm chứng thực tế bằng PostgreSQL 15 + Alembic migration + seed idempotent.
- **Mục tiêu Tuần 13 đã đạt:**
  - Hoàn thiện kiến trúc Flask 4 lớp, 8 bảng DB, JWT/RBAC, RFC 7807 và **21/21 API operations** (vượt mục tiêu tối thiểu 15/21).
  - Chứng minh luồng End-to-End thật: Đăng ký/Đăng nhập → Khám phá phim → Lưu sở thích/Yêu thích/Đánh giá → Nhận gợi ý AI.

---

## Slide 5 — AI Recommendations Baseline & Kết quả Kiểm thử QA

- **AI Recommendations nối DB thật (2 endpoints):**
  - Vector hóa metadata phim (`title + description + genres + director + cast`) bằng **TF-IDF (unigram + bigram) + Cosine Similarity** (`scikit-learn`).
  - `GET /api/v1/me/recommendations`: 3 tầng xử lý cold-start tuần tự `content_based` (`modelVersion: "1.0.0"`) → `genre_fallback` (`null`) → `popular_fallback` (`null`), loại phim đã tương tác và phim `hidden`.
  - `GET /api/v1/movies/{movieId}/similar`: công khai, `content_based` → `genre_fallback`, trả `404` nếu phim nguồn `hidden`/không tồn tại.
- **Kết quả Kiểm thử tự động (`docs/evidence/w13-ai-qa-pytest-report.txt`):**
  - **Pytest:** **27/27 test cases PASSED** (8.63s) — phủ Auth, Catalog, Alembic/Seed, `/me/*`, AI Recommendations, E2E Happy Path, ma trận lỗi RFC 7807 (`400/401/403/404/409/422`) và chống IDOR 2 người dùng.
  - **Postman / Newman (`tests/postman/`):** Collection 23 requests sẵn sàng chạy tự động với backend + PostgreSQL thật.

---

## Slide 6 — Kế hoạch Tuần 14 & Lộ trình AI Alternate Ending

- **Hợp nhất & Ổn định (`main`):**
  - Merge toàn bộ 4 nhánh Tuần 13, chạy Newman regression trên Docker PostgreSQL 15 mới sạch.
- **Tích hợp Frontend (React Web & Admin UI):**
  - Nối React vào toàn bộ API thật (`/api/v1/*`) và trình phát video HTTP 206.
- **Lộ trình AI Alternate Ending (Mở rộng Tuần 14):**
  - Thiết kế API sinh cái kết thay thế theo metadata phim + lựa chọn hướng rẽ của người xem.
  - Bổ sung giới hạn rate-limit/timeout, kiểm soát nội dung đầu ra và cache kết quả để tối ưu chi phí/độ trễ.
- **QA liên tục:** Duy trì bộ pytest + Newman làm cổng kiểm tra trước mỗi PR.
