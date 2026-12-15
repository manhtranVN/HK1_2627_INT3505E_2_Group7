# Nội dung slide tuần 13: Slide 1, Slide 5 và Slide 6

> Tài liệu chuẩn bị cho bộ slide 6 trang tuần 13.

## Slide 1: Tiếp thu góp ý tuần 12 và mục tiêu tuần 13

- **Tiếp thu từ Design Review tuần 12:**
  - Đồng bộ tên chiến lược dự phòng `popular_fallback` xuyên suốt OpenAPI v1.0.0, tài liệu kiến trúc và code triển khai.
  - Khắc phục lỗi đường dẫn `/api/v1` trên Swagger UI bằng cách nối thẳng Swagger UI vào Flask backend thật.
  - Chuyển từ dữ liệu mock tĩnh sang kiểm chứng thực tế bằng PostgreSQL 15, Alembic migration và seed idempotent.
- **Mục tiêu tuần 13 đã đạt:**
  - Hoàn thiện kiến trúc Flask 4 lớp, 8 bảng DB, JWT/RBAC, RFC 7807 và 21/21 API operations (vượt mục tiêu tối thiểu 15/21).
  - Chứng minh luồng End-to-End thật: đăng ký/đăng nhập -> khám phá phim -> lưu sở thích, yêu thích, đánh giá -> nhận gợi ý AI.

## Slide 5: AI Recommendations baseline và kết quả kiểm thử QA

- **AI Recommendations nối DB thật (2 endpoints):**
  - Vector hóa metadata phim (`title + description + genres + director + cast`) bằng TF-IDF (unigram + bigram) và Cosine Similarity (`scikit-learn`).
  - `GET /api/v1/me/recommendations`: 3 tầng xử lý cold-start tuần tự `content_based` (`modelVersion: "1.0.0"`) -> `genre_fallback` (`null`) -> `popular_fallback` (`null`), loại bỏ phim đã tương tác và phim `hidden`.
  - `GET /api/v1/movies/{movieId}/similar`: endpoint công khai, chạy `content_based` -> `genre_fallback`, trả `404` nếu phim nguồn `hidden` hoặc không tồn tại.
- **Kết quả kiểm thử tự động (`docs/evidence/w13-ai-qa-pytest-report.txt`):**
  - **Pytest:** 27/27 test cases PASSED (8,63s), phủ Auth, Catalog, Alembic/Seed, `/me/*`, AI Recommendations, luồng E2E cơ bản, ma trận lỗi RFC 7807 (`400/401/403/404/409/422`) và chống IDOR giữa 2 người dùng.
  - **Postman / Newman (`tests/postman/`):** Collection 23 requests sẵn sàng chạy tự động với backend và PostgreSQL thật.

## Slide 6: Kế hoạch tuần 14 và lộ trình AI Alternate Ending

- **Merge và ổn định (`main`):**
  - Merge toàn bộ 4 nhánh tuần 13, chạy Newman regression trên Docker PostgreSQL 15 mới sạch.
- **Tích hợp frontend (React Web và Admin UI):**
  - Nối React vào toàn bộ API thật (`/api/v1/*`) và trình phát video HTTP 206.
- **Lộ trình AI Alternate Ending (mở rộng tuần 14):**
  - Thiết kế API sinh cái kết thay thế theo metadata phim và lựa chọn hướng rẽ của người xem.
  - Bổ sung giới hạn rate limit/timeout, kiểm soát nội dung đầu ra và cache kết quả để tối ưu chi phí, độ trễ.
- **QA liên tục:** Duy trì bộ `pytest` và Newman làm cổng kiểm tra trước mỗi PR.
