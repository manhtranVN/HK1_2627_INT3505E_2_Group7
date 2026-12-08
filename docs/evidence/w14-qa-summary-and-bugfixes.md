# Tổng hợp Kiểm thử (QA), Đánh giá AI & Danh sách Lỗi đã sửa — Tuần 14

**Dự án:** MNP — Movie Navigator Promax · **Nhóm 7 (INT3505E)**  
**Nhánh tổng hợp:** `feat/w14-ai-qa-report` (trên nền `main@a75b4e2` đã tích hợp đủ 3 nhánh Tuần 14)  
**Phụ trách QA & Báo cáo:** Nguyên · **Ngày cập nhật:** 08/12/2026

---

## 1. Tổng hợp kết quả Automated Tests & Coverage

| Nhóm kiểm thử | Bộ test / Công cụ | Tổng số | Pass | Fail | Bằng chứng |
| :--- | :--- | :---: | :---: | :---: | :--- |
| **Unit Tests — Core Services, Security & Validators** | `tests/pytest/test_unit_services_and_validators.py` | 19 | 19 | 0 | [w14-pytest-coverage-report.txt](w14-pytest-coverage-report.txt) |
| **Unit Tests — AI `RecommendationService`** | `tests/pytest/test_unit_recommendation_service.py` | 10 | 10 | 0 | [w14-pytest-coverage-report.txt](w14-pytest-coverage-report.txt) |
| **Integration — Auth, Genres, Movies, Health/Docs** | `test_auth.py`, `test_genres.py`, `test_movies.py`, `test_health_and_docs.py` | 11 | 11 | 0 | [w14-pytest-coverage-report.txt](w14-pytest-coverage-report.txt) |
| **Integration — `/me/*`, AI HTTP, Media HTTP 206** | `test_me.py`, `test_recommendations.py`, `test_media.py` | 16 | 16 | 0 | [w14-pytest-coverage-report.txt](w14-pytest-coverage-report.txt) |
| **Integration — DB Migration (Alembic + PG DDL) & Seed** | `test_db_migration_and_seed.py` | 3 | 3 | 0 | [w14-pytest-coverage-report.txt](w14-pytest-coverage-report.txt) |
| **Integration — Logging, `traceId` & Edge Cases** | `test_logging_and_edge_cases.py` | 33 | 33 | 0 | [w14-pytest-coverage-report.txt](w14-pytest-coverage-report.txt) |
| **E2E, Negative RFC 7807 & Anti-IDOR Isolation** | `test_e2e_and_security.py` | 3 | 3 | 0 | [w14-pytest-coverage-report.txt](w14-pytest-coverage-report.txt) |
| **Tổng `pytest` (Unit + Integration + E2E)** | `pytest -v --cov=app --cov-report=term-missing` | **95** | **95** | **0** | **100% pass (21.56s)** |
| **HTTP API Regression (Postman / Newman)** | `tests/postman/mnp-week13-qa.postman_collection.json` | **23** *(40 assertions)* | **23** *(40/40)* | **0** | [w14-newman-postgres-report.txt](w14-newman-postgres-report.txt) |
| **OpenAPI 3.0.3 Contract Lint** | `npx @redocly/cli lint openapi/openapi.yaml` | 21 ops | 0 lỗi | 0 | Validated in 173ms (4 dev warnings) |

> **Tổng cộng:** **118 test cases tự động** (95 `pytest` + 23 Newman HTTP requests / 40 assertions) đạt **100% pass (0 fail)**.  
> **Lưu ý môi trường Newman Tuần 14:** Máy chạy regression Tuần 14 chưa cài Docker Desktop nên Newman được chạy trên backend Flask thật sau khi merge đầy đủ Tuần 14 (`alembic upgrade head` + `seed.py` qua chế độ dự phòng SQLite trong `docs/demo/demo-script-w14.md`, đạt 23/23 requests, 40/40 assertions, thời gian trung bình `39ms`). Bằng chứng chạy trực tiếp trên Docker PostgreSQL 15 được lưu tại [w13-newman-postgres-report.txt](w13-newman-postgres-report.txt) (23/23 pass) và DDL PostgreSQL 15 được xác minh qua `test_alembic_generates_postgresql_ddl_offline`. Trước buổi demo chính thức cần chạy lại 1 lệnh Newman trên máy cài Docker PostgreSQL 15.

### Chỉ số Code Coverage (`backend/app/`)

* **Tổng độ phủ câu lệnh (Statement Coverage):** **99%** (`1,775 / 1,801` statements, chỉ còn `26` dòng chưa chạy chủ yếu là nhánh lỗi hạ tầng DB/runtime trong `health.py`, `media.py`, `logging_middleware.py`).
* **Cải thiện ở nhánh `feat/w14-ai-qa-report`:**
  * `backend/app/services/recommendation_service.py`: tăng từ **88%** (`20` dòng miss) lên **100%** (`160 / 160` statements, `0` miss).
  * Toàn hệ thống: tăng từ **97%** (`85` tests) lên **99%** (`95` tests).

---

## 2. Đánh giá mô-đun AI (`RecommendationService`)

Bộ unit test `tests/pytest/test_unit_recommendation_service.py` (10 tests) kiểm chứng trực tiếp các tiêu chí kỹ thuật của mô-đun gợi ý:

1. **Thứ hạng TF-IDF + Cosine Similarity:** Phim trùng từ khóa mô tả, thể loại, đạo diễn và diễn viên được xếp hạng cao hơn phim chỉ trùng đội ngũ; phim không có token chung (`sim <= 0`) bị loại bỏ. Trong gợi ý cá nhân, hồ sơ trọng số (`favorite +1.5`, `rating >= 3.5 -> +1.25..+2.0`, `watch completed +0.8` / `partial +0.4`) ưu tiên đúng cụm phim người dùng tương tác mạnh.
2. **Tie-breaker ổn định theo `movie.id`:** Các ứng viên có cùng điểm sau làm tròn 4 chữ số thập phân luôn sắp xếp tăng dần theo `str(movie.id)` bất kể thứ tự chèn DB.
3. **Lọc phim `hidden` & loại trừ trùng lặp:** Phim `is_published = False` bị loại khỏi mọi chiến lược và trả `404` khi gọi `/similar`; phim nguồn bị loại ở `/similar`; mọi phim đã yêu thích/đánh giá (kể cả điểm thấp `< 3.5`)/đã xem đều bị loại khỏi gợi ý cá nhân.
4. **Chuỗi chuyển tầng fallback 3 mức:** Kiểm chứng đầy đủ `popular_fallback` (cold-start) → `genre_fallback` (chọn thể loại ưa thích hoặc chỉ có đánh giá thấp) → `content_based` (`modelVersion = "1.0.0"` khi có tương tác tích cực), và fallback an toàn khi người dùng đã tương tác hết danh mục hoặc danh mục rỗng.
5. **Đo độ trễ suy luận thực tế (30 lần chạy liên tiếp trên mỗi kịch bản):**

| Quy mô danh mục | Hàm đánh giá | Chiến lược | Avg (ms) | p50 (ms) | p95 (ms) | Max (ms) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: |
| 12 phim mẫu (10 published, 2 hidden) | `get_personal_recommendations` | `content_based` | 6.30 | 6.21 | 8.52 | 14.88 |
| 12 phim mẫu (10 published, 2 hidden) | `get_similar_movies` | `content_based` | 6.01 | 6.03 | 8.40 | 10.01 |
| 52 phim mở rộng (50 published, 2 hidden) | `get_personal_recommendations` | `content_based` | 11.44 | 11.05 | 15.58 | 15.83 |
| 52 phim mở rộng (50 published, 2 hidden) | `get_similar_movies` | `content_based` | 10.79 | 10.77 | 14.38 | 14.43 |

Kết quả cho thấy TF-IDF chạy runtime đạt ~6–11 ms trung bình (p95 < 16 ms ở quy mô 50 phim), hoàn toàn phù hợp phạm vi MVP mà không cần pipeline retrain offline.

---

## 3. Danh sách lỗi thực tế đã phát hiện & đã sửa (Tuần 13 → Tuần 14)

| # | Lỗi phát hiện | Ảnh hưởng thực tế | Cách khắc phục | Commit / Người sửa |
| :---: | :--- | :--- | :--- | :--- |
| 1 | `TestingConfig.MEDIA_BASE_URL` lệch với endpoint `/media/*` | Sau khi merge nhánh HTTP 206 (`feat/w13-docker-demo`), test `test_movies.py` mong đợi `https://cdn.mnp.local/videos/...` nên fail tích hợp. | Đồng bộ `TestingConfig.MEDIA_BASE_URL = "http://localhost:5000/media"` và cập nhật assertion tương ứng. | `3f95fb5` (Mạnh) |
| 2 | Lỗi ký tự xuống dòng CRLF trong `backend/entrypoint.sh` trên Windows | Khi build Docker từ máy Windows, container `mnp-backend` không khởi chạy được script `entrypoint.sh`. | Thêm `.gitattributes` ép `eol=lf` cho `*.sh`, `*.py`, `Dockerfile`, `*.yml` và chạy `sed -i 's/\r$//' /app/backend/entrypoint.sh` trong `backend/Dockerfile`. | `ac959da` (TPhong), `5eb19ef` (Mạnh) |
| 3 | Sai schema assertion `GenrePreferences` trong Postman Collection | Request #23 (`GET /me/preferences/genres` của User B) kiểm tra `json().items.length` thay vì `genreIds` và `genres` theo OpenAPI. | Sửa script test kiểm tra đúng `d.genreIds` và `d.genres` đều là mảng rỗng `[]`. | `5eb19ef` (Mạnh) |
| 4 | Cổng Swagger UI gắn cứng `8080` trong `docker-compose.yml` | Dễ xung đột cổng khi máy demo đã có dịch vụ chạy trên `8080`. | Tham số hóa `${SWAGGER_PORT:-8080}:8080` trong `docker-compose.yml` và thêm `SWAGGER_PORT=8080` vào `.env.example`. | `ac959da` (TPhong) |
| 5 | Token JWT cũ trong `localStorage` gây `401` trên trang công khai ở Frontend | Khi đổi `JWT_SECRET_KEY` giữa SQLite local và Docker PostgreSQL, trình duyệt gửi token cũ lên `/movies`, `/genres`, `/similar` bị từ chối `401`. | Tách các request công khai không đính kèm `Authorization` (trừ `includeHidden=true`) và tự xóa token hỏng khi gặp `401`. | `492a038`, `b7547a3` (Mạnh) |
| 6 | Thiếu xử lý `415 Unsupported Media Type`, URI không có hostname và query số nguyên chứa `_` | Gửi `Content-Type` sai không trả RFC 7807 `415`; `http://:80/test` lọt `is_valid_uri()`; `limit=1_0` lọt `int()`. | Thêm `unsupported_media_type()` (`415`), kiểm tra `bool(parsed.hostname)` trong `is_valid_uri()`, thống nhất `parse_int_query()` chặn ký tự `_`. | `2fdcb84` (QPhong) |
| 7 | Lệch độ chính xác làm tròn tie-breaker giữa `RecommendationService` (`6` số lẻ) và serializer (`4` số lẻ) | Hai ứng viên có điểm thô như `0.50004` và `0.50001` cùng serialize thành `0.5000`, nhưng thứ tự có thể xếp `id` lớn trước `id` nhỏ, vi phạm tie-breaker trên JSON trả về. | Đồng bộ `_sort_scored_candidates()` kẹp `[0.0, 1.0]` và làm tròn `4` chữ số thập phân trước khi tie-break theo `str(movie.id)` tăng dần; thêm regression unit test. | `0d4d4a9`, `3141b30` (Nguyên) |
