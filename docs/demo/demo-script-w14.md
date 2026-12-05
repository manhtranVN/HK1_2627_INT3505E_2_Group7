# Kịch bản Demo Chính và Demo Dự phòng — Tuần 14

> **Mục tiêu:** Trình diễn hoàn chỉnh hệ thống MNP full-stack chạy lặp lại được trên Docker Compose với PostgreSQL 15 thật, chứng minh 21/21 operations, HTTP Byte-Range `206`, API Design Patterns và có sẵn phương án dự phòng offline.

---

## 1. Chuẩn bị và Khôi phục dữ liệu mẫu trước buổi Demo

Từ thư mục gốc của repository, thực hiện reset sạch database và khởi động lại toàn bộ dịch vụ để đảm bảo dữ liệu mẫu chuẩn xác:

```sh
cp -n .env.example .env 2>/dev/null || true
docker compose down -v
docker compose up -d --build
docker compose ps
```

Xác nhận các địa chỉ phục vụ trước khi trình diễn:

* Frontend React Web & Admin UI: `http://localhost:3000`
* Swagger UI tích hợp Flask backend thật: `http://localhost:5000/docs`
* Swagger UI container độc lập: `http://localhost:8080`
* API Base URL: `http://localhost:5000/api/v1`

Tài khoản mẫu được `backend/scripts/seed.py` nạp tự động:

* Tài khoản quản trị: `admin@mnp.local` / `AdminDemo123!`
* Tài khoản người dùng 1: `minh.nguyen@example.com` / `UserDemo123!`
* Tài khoản người dùng 2: `lan.tran@example.com` / `UserDemo123!`

---

## 2. Kịch bản Demo chính trực tiếp trên Full-Stack

### Phần A: Use case End-to-End trên React Web và Admin UI

1. Mở trình duyệt tại `http://localhost:3000` ở chế độ khách chưa đăng nhập.
2. Thực hiện lọc thể loại `animation`, tìm kiếm từ khóa `Sintel` và mở trang chi tiết phim `Sintel`.
3. Kiểm tra phát video trên trình phát và xác nhận HTTP Byte-Range `206 Partial Content`:

```sh
curl -i -H "Range: bytes=0-1023" http://localhost:5000/media/sintel-sample.mp4
```

4. Chuyển sang `/register` tạo tài khoản mới hoặc đăng nhập bằng `minh.nguyen@example.com` / `UserDemo123!`.
5. Vào trang `/recommendations` quan sát chiến lược gợi ý thay đổi từ `popular_fallback` sang `genre_fallback` khi chọn sở thích thể loại, và chuyển sang `content_based` sau khi đánh giá hoặc yêu thích phim.
6. Trên trang chi tiết phim `Sintel`, lưu tiến độ xem, bấm yêu thích 2 lần để chứng minh idempotency trả mã `201` rồi `200` giữ nguyên `createdAt`, và chấm điểm `5.0`.
7. Đăng nhập tài khoản quản trị `admin@mnp.local` / `AdminDemo123!`, mở `/admin` để tạo mới hoặc chuyển trạng thái một phim sang `hidden`.
8. Quay lại giao diện hoặc gọi API bằng tài khoản user thường để xác nhận phim bị ẩn trả mã `404`.

### Phần B: Chứng minh API Design Patterns và Xử lý lỗi RFC 7807

1. Kiểm tra `401 Unauthorized` khi gọi endpoint cá nhân không có JWT token:

```sh
curl -i http://localhost:5000/api/v1/auth/me
```

2. Kiểm tra `403 Forbidden` khi user thường truy cập API quản trị `POST /api/v1/movies` hoặc vào trang `/admin`.
3. Kiểm tra `422 Unprocessable Entity` khi gửi đánh giá `score: 4.7` không chia hết cho `0.5`:

```sh
curl -i -X PUT "http://localhost:5000/api/v1/me/ratings/30000000-0000-4000-8000-000000000001" \
  -H "Authorization: Bearer <USER_TOKEN>" \
  -H "Content-Type: application/json" \
  -d '{"score": 4.7}'
```

4. Đối chiếu trường `traceId` trong JSON `application/problem+json` trả về với log có cấu trúc của container backend:

```sh
docker compose logs --tail=50 backend
```

### Phần C: Chạy Automated Tests tại chỗ và thử trực tiếp trên Swagger UI

1. Chạy toàn bộ bộ kiểm thử `pytest`:

```sh
docker compose run --rm --no-deps -v "$PWD/tests:/app/tests:ro" backend python -m pytest -v /app/tests/pytest
```

2. Chạy bộ kiểm thử Postman / Newman 23 requests đối với Docker PostgreSQL 15 thật:

```sh
npx --yes newman run tests/postman/mnp-week13-qa.postman_collection.json \
  -e tests/postman/mnp-local.postman_environment.json \
  --reporters cli
```

3. Mở `http://localhost:5000/docs` để thử nghiệm trực tiếp bất kỳ endpoint nào giảng viên chỉ định.

---

## 3. Phương án Demo dự phòng Offline

Sử dụng phương án này ngay lập tức nếu máy trình chiếu gặp sự cố Docker Daemon hoặc mất kết nối mạng tải image.

### Bước 1: Chạy Backend Flask bằng SQLite cục bộ

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL="sqlite:///mnp_offline.db"
export MEDIA_BASE_URL="http://localhost:5000/media"
alembic upgrade head
python scripts/seed.py
python run.py
```

Flask sẽ mở Swagger UI tại `http://localhost:5000/docs` và phục vụ đầy đủ 21 operations cùng streaming `/media/sintel-sample.mp4` mà không cần PostgreSQL hay Docker.

### Bước 2: Chạy Frontend React cục bộ qua Vite

Mở cửa sổ terminal thứ hai tại thư mục gốc repository:

```sh
cd frontend
npm install
npm run dev
```

Nếu môi trường đã build sẵn bản tĩnh, có thể chạy `npm run preview` để phục vụ giao diện ổn định và trỏ các yêu cầu `/api` và `/media` về `http://localhost:5000`.

### Bước 3: Đối chiếu bằng chứng kiểm thử đã lưu sẵn

Trong trường hợp xấu nhất không thể chạy trực tiếp dịch vụ, mở các tệp bằng chứng thực thi thật trong `docs/evidence/`:

* `docs/evidence/w13-integrated-pytest-report.txt`: Kết quả chạy 33/33 `pytest` pass trên toàn bộ hệ thống.
* `docs/evidence/w13-docker-demo-check.txt`: Kết quả kiểm tra Docker, PostgreSQL 15, HTTP `206` và bộ lỗi RFC 7807.
* `docs/evidence/w14-pytest-coverage-report.txt` và `docs/evidence/w14-newman-postgres-report.txt`: Báo cáo coverage và regression Tuần 14 sau khi hợp nhất đầy đủ.
