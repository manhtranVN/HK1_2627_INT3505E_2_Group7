# Phân tích API design patterns và đánh đổi kỹ thuật (Tuần 14)

Các API design patterns đã triển khai trong codebase **MNP (Movie Navigator Promax)** và những đánh đổi kỹ thuật cập nhật ở Tuần 14 (sau khi hoàn thiện backend Flask 4 lớp, frontend React + Vite, Nginx reverse proxy và Docker Compose). Xem thêm kiến trúc tổng thể tại [`docs/design/architecture.md`](./architecture.md) và đánh đổi Tuần 12 tại [`docs/design/tech-tradeoffs.md`](./tech-tradeoffs.md).

## 1. Bốn API design patterns đã triển khai

### Pattern 1: Idempotent `PUT` và ràng buộc unique (`201 Created` và `200 OK`)

* **Vấn đề:** Trên ứng dụng web, thao tác lưu phim yêu thích, cập nhật tiến độ xem định kỳ, chấm điểm sao hoặc lưu danh sách thể loại dễ bị gửi lặp khi người dùng bấm nhầm, mất mạng rồi retry hoặc component chạy lại effect. Nếu dùng `POST` không kiểm soát, bảng quan hệ sẽ phát sinh bản ghi trùng hoặc lỗi 500 `IntegrityError`.
* **Cách triển khai:**
  * Định nghĩa khóa chính ghép ở tầng DB và xử lý `PUT` trong `backend/app/api/me.py` cùng `MeService`:
    * `PUT /api/v1/me/favorites/{movieId}` (`put_my_favorite`): gọi `MeService.put_favorite(g.current_user_id, movie_uuid)` trả về `(favorite, created)`. Lần tạo mới đầu tiên trả **`201 Created`** kèm header `Location: /api/v1/me/favorites/{movieId}`; các lần gọi lặp trả **`200 OK`** với trạng thái cũ, giữ nguyên `createdAt` và không tạo dòng mới. Frontend (`MovieDetailPage.tsx`) hiển thị rõ mã `201` hay `200` và có nút `Verify idempotent PUT` để kiểm chứng trực tiếp.
    * `PUT /api/v1/me/ratings/{movieId}` (`put_my_rating`): upsert điểm đánh giá từ `1.0` đến `5.0` (bước `0.5`, kiểm tra bằng `Decimal` trong `validate_rating_payload`).
    * `PUT /api/v1/me/watch-progress/{movieId}` (`put_my_watch_progress`): upsert tiến độ xem (`positionSeconds >= 0`, `completed: boolean`).
    * `PUT /api/v1/me/preferences/genres` (`put_my_genre_preferences`): thay thế toàn bộ tập `genreIds` (tối đa 20 thể loại) trong một transaction nguyên tử; gửi mảng giữ nguyên thứ tự sẽ không ghi thừa, gửi `[]` để xóa sạch sở thích.
  * `DELETE /api/v1/me/favorites/{movieId}` (`delete_my_favorite`): trả **`204 No Content`** kể cả khi bản ghi đã bị xóa trước đó hoặc phim không tồn tại (khi UUID hợp lệ), bảo đảm idempotent ở chiều xóa.

### Pattern 2: Danh tính từ JWT `sub` (chống IDOR), chặn trường dư (`additionalProperties: false`) và ẩn tài nguyên chưa công khai (`404` masking)

* **Vấn đề:** Việc client tự truyền `userId` trong body hoặc query dễ gây lỗ hổng IDOR (xem hoặc sửa dữ liệu người khác). Ngoài ra, trả `403 Forbidden` cho phim có `status: hidden` sẽ vô tình tiết lộ sự tồn tại của phim chưa công khai.
* **Cách triển khai:**
  * **Chống IDOR:** Toàn bộ route `/api/v1/me/*` đọc định danh từ `g.current_user_id` do decorator `@jwt_required` giải mã từ claim `sub` của JWT. Trong `backend/app/schemas/me_schema.py` (`_check_additional_properties`), nếu client gửi `userId` hoặc `user_id` trong JSON body của `PUT /me/ratings/*`, `PUT /me/watch-progress/*` hay `PUT /me/preferences/genres`, validator từ chối ngay với lỗi **`422 Unprocessable Entity`**.
  * **Ẩn tài nguyên chưa công khai:** Trong `movies.py` (`GET /api/v1/movies`, `GET /api/v1/movies/{movieId}`) và toàn bộ `/me/*` cùng `/movies/{id}/similar`, nếu caller có vai trò `Guest` hoặc `user` truy cập phim có `is_published == False` (`hidden`), hệ thống coi như không tồn tại và trả **`404 Not Found`**. Trên `GET /api/v1/movies`, `MovieService.list_movies` áp dụng `allow_hidden = caller_role == "admin" and query["include_hidden"]` nên người dùng thường luôn chỉ nhận phim `published`. Các thao tác quản trị gắn `@admin_required` (`POST /movies`, `PATCH /movies/{id}`, `DELETE /movies/{id}`, `POST /genres`) trả **`403 Forbidden`** khi tài khoản `user` gọi tới.

### Pattern 3: Chuẩn lỗi hợp nhất RFC 7807 (`application/problem+json`) và tách DTO serializer

* **Vấn đề:** Khi tích hợp frontend React, nếu mỗi loại lỗi (JSON hỏng, UUID sai định dạng, thiếu token, sai quyền, lỗi validate nhiều trường, lỗi hệ thống) trả một cấu trúc JSON khác nhau thì tầng client phải xử lý rời rạc và dễ lộ chi tiết ORM nội bộ.
* **Cách triển khai:**
  * `backend/app/errors/handlers.py` (`build_problem_response` và `register_error_handlers`) bắt toàn bộ `ProblemDetailsError`, `HTTPException` và `Exception` phát sinh để trả đúng MIME `application/problem+json` gồm `type`, `title`, `status`, `detail`, `instance`, `traceId` (UUID v4), `errorCode` và mảng `errors[]` (`{field, message}`).
  * Frontend (`frontend/src/api/http.ts` -> `ApiProblemError` và `ProblemBanner.tsx`) đọc một định dạng chung để hiển thị mã trạng thái, `errorCode`, `traceId` và danh sách từng trường lỗi trên trang đăng nhập, chi tiết phim và quản trị.
  * Tầng schema (`auth_schema.py`, `movie_schema.py`, `genre_schema.py`, `me_schema.py`) tách biệt ORM model khỏi JSON response: `serialize_user_profile` không trả `password_hash`, `serialize_movie_detail` chỉ trả `streamUrl` đã resolve (`MEDIA_BASE_URL`) chứ không lộ `video_path` cục bộ.

### Pattern 4: Chuỗi fallback AI 3 tầng và streaming HTTP Byte-Range (`206 Partial Content`)

* **Vấn đề:** Người dùng mới chưa có lịch sử xem hoặc đánh giá sẽ gặp cold-start nếu chỉ dùng lọc cộng tác. Đồng thời, phát video MP4 qua `200 OK` thông thường không cho phép trình duyệt tua nhanh.
* **Cách triển khai:**
  * `backend/app/services/recommendation_service.py` (`MODEL_VERSION = "1.0.0"`):
    * `get_personal_recommendations`: dùng `TfidfVectorizer(ngram_range=(1, 2))` và `cosine_similarity` tính tại runtime trên dữ liệu phim đã xuất bản (trọng số tương tác từ `rating`, `favorite`, `watch_progress`) theo thứ tự **`content_based` -> `genre_fallback` -> `popular_fallback`**, luôn gắn kèm `strategy`, `modelVersion`, `score` và `reason` giải thích bằng tiếng Việt.
    * `get_similar_movies`: kết hợp độ tương đồng nội dung TF-IDF (`content_based`) với phương án dự phòng theo thể loại chung (`genre_fallback`).
  * `backend/app/api/media.py` và `frontend/nginx.conf`: Nginx chuyển tiếp header `Range` và `If-Range` kèm `proxy_buffering off;` về Flask để trả về **`206 Partial Content`**, `Accept-Ranges: bytes` và `Content-Range: bytes start-end/total`. Trang chi tiết phim có nút `Verify HTTP 206` gửi `Range: bytes=0-1023` để kiểm chứng trực tiếp phản hồi `206`.

## 2. Thay đổi và đánh đổi kỹ thuật so với thiết kế Tuần 12

| Hạng mục | Thiết kế Tuần 12 | Triển khai thực tế đến Tuần 14 | Lý do và đánh đổi |
| --- | --- | --- | --- |
| Kiến trúc triển khai | Cân nhắc tách AI Engine thành service riêng nếu cần | **Modular Monolith 4 lớp** trong Flask (`api -> schemas -> services -> models`) + Docker Nginx frontend riêng | Tránh độ trễ mạng và chi phí đồng bộ DB giữa 2 backend trong phạm vi MVP; biên `RecommendationService` đã tách sạch nên vẫn tách service sau này được. |
| Huấn luyện và suy luận AI | Dự kiến build và lưu artifact vector offline định kỳ | **Runtime `TfidfVectorizer`** tính trực tiếp trên danh mục `published` | Danh mục MVP quy mô nhỏ (vài chục đến vài trăm phim), tính runtime mất vài mili-giây, không cần pipeline retrain khi admin thêm hoặc sửa phim ở `/admin`. Khi danh mục tăng lên hàng chục nghìn phim sẽ cần cache ma trận hoặc chuyển sang embedding index (`pgvector`). |
| Phân phối video media | Cân nhắc HLS hoặc chuyển mã nhiều độ phân giải | **Phục vụ MP4 trực tiếp qua HTTP `206 Partial Content`** (`/media/*`) với 3 tệp mẫu | Bỏ qua được bước dựng pipeline `ffmpeg`, vẫn chứng minh được cơ chế tua đoạn (seeking) chuẩn HTTP; MVP chỉ phục vụ 1 độ phân giải gốc. |
| Gửi JWT ở frontend trên route công khai | Đính kèm Bearer token lên mọi request nếu có trong `localStorage` | Tách request công khai (`/movies` khi `!includeHidden`, `/genres`, `/similar`) **không gửi JWT**, đồng thời tự xóa token cũ và retry không token khi gặp `401` | Khắc phục lỗi khi đổi `JWT_SECRET_KEY` giữa môi trường SQLite cục bộ và Docker PostgreSQL làm trình duyệt giữ token cũ bị `401` ở trang chủ. |
| Xóa danh mục phim | `DELETE` xóa bản ghi | **Soft Delete** (`status: hidden`) + nút **Restore** (`PATCH status: published`) ở `/admin` | Bảo toàn lịch sử đánh giá, yêu thích, tiến độ xem và hỗ trợ thao tác ẩn/khôi phục phim ngay trên Admin UI mà không hỏng khóa ngoại. |

## 3. Hỏi đáp kỹ thuật

1. **Vì sao không lưu tệp `.mp4` dưới dạng BLOB trong PostgreSQL?**
   Lưu video vào cột nhị phân làm phình kích thước bản sao lưu (`pg_dump`), chiếm bộ nhớ buffer của PostgreSQL và buộc code Python phải tự đọc từng dải byte thay vì tận dụng cơ chế `Range` chuẩn của HTTP server/Flask static file.
2. **Nếu admin vừa tạo phim mới ở `/admin`, hệ thống gợi ý TF-IDF có gợi ý được ngay không?**
   Có, vì `RecommendationService` dựng ma trận TF-IDF trực tiếp từ các phim `published` trong DB tại thời điểm truy vấn thay vì chờ batch job offline.
3. **Nếu trình duyệt gửi `PATCH /me/favorites/{id}` hoặc chèn thêm `userId` vào `PUT /me/ratings/{id}` thì sao?**
   Các yêu cầu này bị chặn ở tầng HTTP hoặc schema (`405` hoặc `422` chuẩn RFC 7807 kèm `traceId`); định danh người dùng luôn lấy trực tiếp từ JWT `sub`.
