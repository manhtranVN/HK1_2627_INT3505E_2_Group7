# Phân tích API Design Patterns & Đánh đổi Kỹ thuật (Tuần 14)

Tài liệu này tổng hợp các mẫu thiết kế API (API design patterns) thực tế đã triển khai trong codebase **MNP — Movie Navigator Promax** và các quyết định đánh đổi kỹ thuật cập nhật ở giai đoạn Tuần 14 (sau khi hoàn thiện đầy đủ Backend Flask 4 lớp, Frontend React + Vite, Nginx Reverse Proxy và Docker Compose). Xem thêm tài liệu kiến trúc tổng thể tại [`docs/design/architecture.md`](./architecture.md) và bảng đánh đổi Tuần 12 tại [`docs/design/tech-tradeoffs.md`](./tech-tradeoffs.md).

---

## 1. Bốn API Design Patterns đã triển khai thực tế

### Pattern 1: Idempotent `PUT` & Khóa duy nhất (`201 Created` vs `200 OK`)

* **Vấn đề:** Trên ứng dụng web, thao tác bấm lưu phim yêu thích, cập nhật tiến độ xem mỗi vài giây, chấm điểm sao, hoặc lưu danh sách thể loại có thể bị gửi lặp do người dùng bấm nhầm, mất mạng rồi retry, hoặc component gọi lại effect. Nếu dùng `POST` không kiểm soát, bảng quan hệ sẽ phát sinh bản ghi trùng lặp hoặc lỗi 500 `IntegrityError`.
* **Cách triển khai trong codebase:**
  * Định nghĩa khóa duy nhất ở tầng DB và xử lý `PUT` trong `backend/app/api/me.py` + `MeService`:
    * `PUT /api/v1/me/favorites/{movieId}` (`put_my_favorite`): Gọi `MeService.put_favorite(g.current_user_id, movie_uuid)` trả về `(favorite, created)`. Lần đầu tạo mới trả **`201 Created`** kèm header `Location: /api/v1/me/favorites/{movieId}`; các lần gọi lặp lại trả **`200 OK`** với đúng trạng thái cũ, không đổi `createdAt` và không sinh dòng mới. Frontend (`MovieDetailPage.tsx`) hiển thị rõ mã `201` hay `200` và cung cấp nút `Verify idempotent PUT` để kiểm chứng trực tiếp.
    * `PUT /api/v1/me/ratings/{movieId}` (`put_my_rating`): Upsert điểm đánh giá từ `1.0` đến `5.0` (bước `0.5`, kiểm tra bằng `Decimal` trong `validate_rating_payload`).
    * `PUT /api/v1/me/watch-progress/{movieId}` (`put_my_watch_progress`): Upsert tiến độ xem (`positionSeconds >= 0`, `completed: boolean`).
    * `PUT /api/v1/me/preferences/genres` (`put_my_genre_preferences`): Thay thế toàn bộ tập `genreIds` (tối đa 20 thể loại) trong một giao dịch nguyên tử; gửi mảng trùng thứ tự là no-op, gửi `[]` để xóa sạch sở thích.
  * `DELETE /api/v1/me/favorites/{movieId}` (`delete_my_favorite`): Trả **`204 No Content`** bất kể bản ghi đã bị xóa trước đó hoặc phim không tồn tại (khi UUID hợp lệ), bảo đảm idempotent hoàn toàn ở chiều xóa.

### Pattern 2: Danh tính từ JWT `sub` (Anti-IDOR), Chặn trường dư (`additionalProperties: false`) & Che giấu tài nguyên ẩn (`404` Masking)

* **Vấn đề:** Client tự truyền `userId` trong body/query dễ dẫn tới lỗ hổng IDOR (xem/sửa dữ liệu người khác). Ngoài ra, trả `403 Forbidden` cho phim có `status: hidden` vô tình tiết lộ sự tồn tại của phim chưa công khai.
* **Cách triển khai trong codebase:**
  * **Anti-IDOR:** Toàn bộ route `/api/v1/me/*` đọc định danh từ `g.current_user_id` do decorator `@jwt_required` giải mã từ claim `sub` của JWT. Trong `backend/app/schemas/me_schema.py` (`_check_additional_properties`), nếu client cố tình gửi `userId` hoặc `user_id` trong JSON body của `PUT /me/ratings/*`, `PUT /me/watch-progress/*` hoặc `PUT /me/preferences/genres`, validator từ chối ngay với lỗi **`422 Unprocessable Entity`**.
  * **Hidden Resource Masking:** Trong `movies.py` (`GET /api/v1/movies`, `GET /api/v1/movies/{movieId}`) và toàn bộ `/me/*` + `/movies/{id}/similar`, nếu caller có vai trò `Guest` hoặc `user` truy cập phim có `is_published == False` (`hidden`), hệ thống coi như không tồn tại và trả **`404 Not Found`**; trên `GET /api/v1/movies`, `MovieService.list_movies` áp dụng `allow_hidden = caller_role == "admin" and query["include_hidden"]` nên người dùng thường luôn chỉ nhận phim `published`. Các thao tác quản trị có `@admin_required` (`POST /movies`, `PATCH /movies/{id}`, `DELETE /movies/{id}`, `POST /genres`) sẽ trả **`403 Forbidden`** khi tài khoản `user` gọi tới.

### Pattern 3: Chuẩn lỗi hợp nhất RFC 7807 (`application/problem+json`) & Tách biệt DTO Serializer

* **Vấn đề:** Khi tích hợp Frontend React, mỗi loại lỗi (JSON hỏng, UUID sai định dạng, thiếu token, sai quyền, lỗi validate nhiều trường, lỗi hệ thống) nếu trả cấu trúc JSON khác nhau sẽ làm tầng client xử lý rời rạc và dễ rò rỉ chi tiết nội bộ ORM.
* **Cách triển khai trong codebase:**
  * `backend/app/errors/handlers.py` (`build_problem_response` và `register_error_handlers`) bắt toàn bộ `ProblemDetailsError`, `HTTPException`, và `Exception` không lường trước để trả đúng MIME `application/problem+json` gồm `type`, `title`, `status`, `detail`, `instance`, `traceId` (UUID v4), `errorCode`, và mảng `errors[]` (`{field, message}`).
  * Frontend (`frontend/src/api/http.ts` -> `ApiProblemError` và `ProblemBanner.tsx`) đọc một chuẩn duy nhất để hiển thị mã trạng thái, `errorCode`, `traceId` và danh sách từng trường lỗi trên cả trang đăng nhập, chi tiết phim và quản trị.
  * Tầng schema (`auth_schema.py`, `movie_schema.py`, `genre_schema.py`, `me_schema.py`) tách hoàn toàn ORM model khỏi JSON response: `serialize_user_profile` không bao giờ trả `password_hash`, `serialize_movie_detail` chỉ trả `streamUrl` đã resolve (`MEDIA_BASE_URL`) chứ không lộ `video_path` cục bộ.

### Pattern 4: Chuỗi AI Fallback 3 tầng & Streaming trực tiếp HTTP Byte-Range (`206 Partial Content`)

* **Vấn đề:** Người dùng mới chưa có lịch sử xem/đánh giá sẽ gặp cold-start nếu chỉ chạy lọc cộng tác. Đồng thời, phát video MP4 qua `200 OK` thông thường không tua nhanh được trên trình duyệt.
* **Cách triển khai trong codebase:**
  * `backend/app/services/recommendation_service.py` (`MODEL_VERSION = "1.0.0"`):
    * `get_personal_recommendations`: Dùng `TfidfVectorizer(ngram_range=(1, 2))` và `cosine_similarity` tính tại runtime trên dữ liệu phim đã xuất bản (trọng số tương tác từ `rating`, `favorite`, `watch_progress`) theo thứ tự **`content_based` -> `genre_fallback` -> `popular_fallback`**, luôn gắn kèm `strategy`, `modelVersion`, `score` và `reason` giải thích bằng tiếng Việt.
    * `get_similar_movies`: Kết hợp độ tương đồng nội dung TF-IDF (`content_based`) với fallback theo thể loại chung (`genre_fallback`).
  * `backend/app/api/media.py` & `frontend/nginx.conf`: Nginx chuyển tiếp header `Range` và `If-Range` kèm `proxy_buffering off;` về Flask để trả về **`206 Partial Content`**, `Accept-Ranges: bytes` và `Content-Range: bytes start-end/total`. Trang chi tiết phim có nút `Verify HTTP 206` gửi `Range: bytes=0-1023` để kiểm chứng trực tiếp phản hồi `206`.

---

## 2. Thay đổi & Đánh đổi Kỹ thuật so với Thiết kế Tuần 12

| Hạng mục | Thiết kế / Giả định Tuần 12 | Thực tế triển khai đến Tuần 14 | Lý do & Đánh đổi chấp nhận |
| :--- | :--- | :--- | :--- |
| **Kiến trúc triển khai** | Cân nhắc tách AI Engine thành service riêng nếu cần | **Modular Monolith 4 lớp** trong Flask (`api -> schemas -> services -> models`) + Docker Nginx Frontend riêng | Tránh độ trễ mạng và chi phí đồng bộ DB giữa 2 backend trong phạm vi MVP; biên `RecommendationService` đã tách sạch nên vẫn tách service sau này được. |
| **Huấn luyện & Suy luận AI** | Dự kiến build/lưu artifact vector offline định kỳ | **Runtime `TfidfVectorizer`** tính trực tiếp trên danh mục `published` | Danh mục MVP quy mô nhỏ (vài chục đến vài trăm phim), tính runtime mất vài mili-giây, không cần pipeline retrain khi admin thêm/sửa phim ở `/admin`. Đánh đổi: khi danh mục lên hàng chục nghìn phim cần cache ma trận hoặc chuyển sang embedding index (`pgvector`). |
| **Phân phối Video Media** | Cân nhắc HLS / chuyển mã nhiều độ phân giải | **Phục vụ MP4 trực tiếp qua HTTP `206 Partial Content`** (`/media/*`) với 3 tệp mẫu | Giảm thời gian dựng pipeline `ffmpeg`, chứng minh được streaming ngẫu nhiên (seeking) chuẩn HTTP; chỉ phục vụ 1 độ phân giải gốc trong MVP. |
| **Xử lý JWT ở Frontend trên route công khai** | Đính kèm Bearer token lên mọi request nếu có trong `localStorage` | Tách request công khai (`/movies` khi `!includeHidden`, `/genres`, `/similar`) **không gửi JWT**, đồng thời tự xóa token cũ & retry không token khi gặp `401` | Khắc phục lỗi thực tế khi đổi `JWT_SECRET_KEY` giữa môi trường local SQLite và Docker PostgreSQL khiến trình duyệt còn lưu token cũ bị `401` ở trang chủ. |
| **Xóa danh mục phim** | DELETE xóa bản ghi | **Soft Delete** (`status: hidden`) + nút **Restore** (`PATCH status: published`) ở `/admin` | Bảo toàn lịch sử đánh giá, yêu thích, tiến độ xem và giúp demo quy trình ẩn/khôi phục phim ngay trên Admin UI mà không hỏng khóa ngoại. |

---

## 3. Hỏi đáp nhanh khi Bảo vệ Kỹ thuật

1. **Vì sao không lưu file `.mp4` dưới dạng BLOB trong PostgreSQL?**  
   Lưu video vào cột nhị phân làm phình kích thước bản sao lưu (`pg_dump`), chiếm bộ nhớ buffer của PostgreSQL và buộc code Python phải tự đọc từng dải byte thay vì tận dụng cơ chế `Range` chuẩn của HTTP server/Flask static file.
2. **Nếu admin vừa tạo phim mới ở `/admin`, hệ thống gợi ý TF-IDF có gợi ý được ngay không?**  
   Có, vì `RecommendationService` dựng ma trận TF-IDF trực tiếp từ các phim `published` trong DB ở thời điểm truy vấn thay vì chờ batch job offline.
3. **Nếu trình duyệt gửi `PATCH /me/favorites/{id}` hoặc gửi thêm `userId` vào `PUT /me/ratings/{id}` thì sao?**  
   Đều bị chặn ở tầng HTTP/Schema (`405` hoặc `422` chuẩn RFC 7807 kèm `traceId`), danh tính luôn khóa chặt theo JWT `sub`.
