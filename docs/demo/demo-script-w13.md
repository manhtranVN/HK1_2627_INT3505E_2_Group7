# Demo Backend và PostgreSQL thật — Tuần 13

> **Mục tiêu:** Trình diễn luồng nghiệp vụ đầu cuối chạy trực tiếp trên Docker Compose, Flask REST API, PostgreSQL 15 và Swagger UI thật, không dùng mock JSON dựng sẵn.

---

## 1. Khởi động hệ thống bằng một lệnh

Từ thư mục gốc của repository:

```sh
cp .env.example .env
docker compose up -d --build
docker compose ps
```

Mở giao diện Swagger UI trỏ vào backend thật tại:

* `http://localhost:5000/docs`
* Hoặc `http://localhost:8080`

Kiểm tra nhanh toàn bộ endpoint lõi đang hoạt động với PostgreSQL thật:

```sh
python3 backend/scripts/verify_w13_demo.py | tee docs/evidence/w13-docker-demo-check.txt
```

---

## 2. Kịch bản Demo bắt buộc theo từng bước

### Đầu tiên: Kiểm tra trạng thái sống và kết nối PostgreSQL thật

```sh
curl -i http://localhost:5000/api/v1/health
```

Kết quả mong đợi: mã `200 OK`, JSON chứa `"status": "ok"` và `"database": "ok"`.

### Bước 1: Tạo hoặc đăng nhập người dùng thật trong PostgreSQL để nhận JWT

Đăng ký tài khoản mới:

```sh
curl -i -X POST http://localhost:5000/api/v1/auth/register \
  -H "Content-Type: application/json" \
  -d '{"email":"demo.user@mnp.vn","password":"StrongPassword123!","displayName":"Demo User"}'
```

Hoặc đăng nhập nếu tài khoản đã tồn tại trong PostgreSQL:

```sh
curl -s -X POST http://localhost:5000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"demo.user@mnp.vn","password":"StrongPassword123!"}'
```

Lưu lại giá trị `accessToken` trong phản hồi để gán vào biến `TOKEN` hoặc dán vào nút **Authorize** trên Swagger UI.

### Bước 2: Đọc danh mục phim thật và phát video mẫu HTTP Byte-Range 206

Truy vấn danh mục phim theo thể loại `animation`:

```sh
curl -i "http://localhost:5000/api/v1/movies?genre=animation"
```

Lấy `id` của một bộ phim mẫu từ phản hồi để xem chi tiết và kiểm tra trường `streamUrl`:

```sh
curl -i "http://localhost:5000/api/v1/movies/<MOVIE_ID>"
```

Kiểm tra endpoint phát video mẫu hỗ trợ HTTP Byte-Range:

```sh
curl -i -H "Range: bytes=0-1023" http://localhost:5000/media/sintel-sample.mp4
```

Kết quả mong đợi: mã `206 Partial Content`, header `Content-Range: bytes 0-1023/...`, header `Accept-Ranges: bytes` và `Content-Length: 1024`.

### Bước 3: Ghi tương tác vào PostgreSQL thật và chứng minh Idempotency

Thêm phim vào danh sách yêu thích:

```sh
curl -i -X PUT "http://localhost:5000/api/v1/me/favorites/<MOVIE_ID>" \
  -H "Authorization: Bearer <TOKEN>"
```

Gọi lặp lại lệnh `PUT /api/v1/me/favorites/<MOVIE_ID>` lần thứ hai để chứng minh server trả `200 OK` và giữ nguyên một bản ghi duy nhất trong cơ sở dữ liệu.

Gửi đánh giá điểm cho phim:

```sh
curl -i -X PUT "http://localhost:5000/api/v1/me/ratings/<MOVIE_ID>" \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"score": 4.5}'
```

Kiểm tra lại danh sách yêu thích và chi tiết phim để xác nhận dữ liệu đã biến đổi trong PostgreSQL:

```sh
curl -i "http://localhost:5000/api/v1/me/favorites" \
  -H "Authorization: Bearer <TOKEN>"
curl -i "http://localhost:5000/api/v1/movies/<MOVIE_ID>"
```

### Bước 4: Lấy danh sách gợi ý cá nhân hóa từ dữ liệu thật

```sh
curl -i "http://localhost:5000/api/v1/me/recommendations?limit=5" \
  -H "Authorization: Bearer <TOKEN>"
```

### Bước 5: Trình diễn các ca lỗi chuẩn RFC 7807

1. Lỗi `401 Unauthorized` do thiếu JWT token:

```sh
curl -i http://localhost:5000/api/v1/auth/me
```

2. Lỗi `403 Forbidden` khi tài khoản `user` thường gọi API quản trị `POST /api/v1/movies`:

```sh
curl -i -X POST http://localhost:5000/api/v1/movies \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"title":"Blocked Movie","slug":"blocked-movie-2026","overview":"Test RBAC 403","releaseYear":2026,"durationMinutes":10,"posterUrl":"https://cdn.mnp.local/posters/test.jpg","director":"Tester","genreIds":[]}'
```

3. Lỗi `422 Unprocessable Entity` khi gửi `score=4.7` không chia hết cho `0.5`:

```sh
curl -i -X PUT "http://localhost:5000/api/v1/me/ratings/<MOVIE_ID>" \
  -H "Authorization: Bearer <TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"score": 4.7}'
```
