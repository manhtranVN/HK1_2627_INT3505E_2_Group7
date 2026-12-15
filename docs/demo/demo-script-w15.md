# Kịch bản demo bảo vệ Tuần 15

Buổi bảo vệ diễn ra trong 10 phút cho dự án MNP, Movie Navigator Promax. Nội dung tập trung vào bằng chứng kiểm thử tự động, đo hiệu năng trước và sau tối ưu, kiểm chứng bảo mật live và thay đổi hợp đồng API từ v1 sang v2, không trình diễn lại luồng UI cơ bản của Tuần 14.

Các lệnh và chỉ số chờ từ Bước 2 sẽ được chốt ngay sau khi 3 nhánh Tuần 15 của nhóm hợp nhất vào `main`.

## Chuẩn bị môi trường trước giờ bảo vệ

Từ thư mục gốc trên nhánh `main`, khởi động sạch toàn bộ 4 container trên Docker PostgreSQL 15:

```sh
cp -n .env.example .env 2>/dev/null || true
docker compose down -v
docker compose up -d --build
docker compose ps
```

Các dịch vụ và tài khoản mẫu sẵn có sau khi `seed.py` chạy xong:

* Frontend React Web và Admin UI tại `http://localhost:3000`
* Backend API phục vụ `/api/v1`, `/api/v2` và `/media/*` tại `http://localhost:5000`
* Swagger UI tích hợp Flask tại `http://localhost:5000/docs`
* Tài khoản mẫu: `admin@mnp.local` / `AdminDemo123!`, `minh.nguyen@example.com` / `UserDemo123!`, `lan.tran@example.com` / `UserDemo123!`

## Phần 1: Luồng nghiệp vụ ngắn

Phần này chạy khoảng 1.5 phút để chứng minh toàn bộ stack đang hoạt động với PostgreSQL 15.

1. Mở `http://localhost:3000`, lọc và mở chi tiết phim `Sintel`.
2. Xác nhận stream video hoạt động với `206 Partial Content`:

```sh
curl -i -H "Range: bytes=0-1023" http://localhost:5000/media/sintel-sample.mp4
```

3. Đăng nhập nhanh bằng `minh.nguyen@example.com` và mở `/recommendations` để xem danh sách gợi ý TF-IDF trả về kèm `strategy`, `score` và `reason`.

## Phần 2: Chạy automated tests tại chỗ

Phần này chạy khoảng 2 phút, bao gồm cả bộ kiểm thử bảo mật mới ở Tuần 15.

1. Chạy toàn bộ `pytest` kèm đo coverage trong Docker:

```sh
docker compose run --rm --no-deps -v "$PWD/tests:/app/tests:ro" backend \
  python -m pytest -v --cov=app --cov-report=term-missing /app/tests/pytest
```

2. Chạy riêng bộ kiểm thử bảo mật Tuần 15:

```sh
docker compose run --rm --no-deps -v "$PWD/tests:/app/tests:ro" backend \
  python -m pytest -v /app/tests/pytest/test_security_w15.py
```

3. Chạy Postman và Newman 23 requests trực tiếp vào Docker PostgreSQL 15:

```sh
npx --yes newman run tests/postman/mnp-week13-qa.postman_collection.json \
  -e tests/postman/mnp-local.postman_environment.json \
  --reporters cli
```

4. Mở đối chiếu bảng tổng hợp trong `docs/evidence/w15-test-report.md` sau khi Bước 2 hợp nhất xong.

## Phần 3: Đo hiệu năng trước và sau tối ưu

Phần này trình bày khoảng 2 phút, tập trung vào kịch bản tải lặp lại được và xử lý bottleneck trong `RecommendationService` bằng In-Memory Versioned TF-IDF Cache.

1. Giới thiệu workload mix trong `tests/perf/load_test.py` ở các mức 1, 10, 25 và 50 concurrent users trong 30 giây, gồm `GET /movies`, `/similar`, `/me/recommendations`, `PUT watch-progress` và `GET /media/*` HTTP 206.
2. Chạy một lượt đo tải trực tiếp bằng lệnh dưới đây, cập nhật lại cờ tham số nếu `load_test.py` thay đổi sau Bước 2:

```sh
python3 tests/perf/load_test.py --users 25 --duration 30
```

3. Mở bảng so sánh trước và sau tối ưu gồm p50, p95, throughput RPS và error rate trong `docs/evidence/w15-performance-evidence.md`, đồng thời giải thích cơ chế tự làm mới cache version khi Admin thêm, sửa hoặc xóa phim và thể loại.

## Phần 4: Kiểm chứng bảo mật trực tiếp

Phần này thực hiện khoảng 2.5 phút để kích hoạt trực tiếp các cơ chế bảo vệ của backend và kiểm tra log.

1. Gửi liên tiếp các request tới `/api/v1/auth/login` hoặc `/auth/register` vượt ngưỡng cấu hình trong `.env` để kích hoạt HTTP 429, cập nhật số lần lặp theo ngưỡng thật sau Bước 2:

```sh
for i in $(seq 1 12); do
  curl -s -o /dev/null -w "req $i -> HTTP %{http_code}\n" \
    -X POST http://localhost:5000/api/v1/auth/login \
    -H "Content-Type: application/json" \
    -d '{"email":"minh.nguyen@example.com","password":"wrong-password"}'
done
```

2. Gửi thêm một request với cờ `-i` để kiểm tra header `Retry-After`, `X-RateLimit-*`, body RFC 7807 mã 429 cùng các header bảo mật `X-Content-Type-Options: nosniff` và `X-Frame-Options: DENY`.
3. Kiểm chứng Anti-IDOR, RBAC và path traversal: token giả hoặc hết hạn trả 401, user thường gọi `POST /api/v1/movies` hoặc vào `/admin` trả 403, truy cập phim `hidden` hoặc đường dẫn `/media/..` trả 404.
4. Xem log backend để đối chiếu `traceId` và xác nhận mật khẩu, JWT cùng header `Authorization` đã bị che:

```sh
docker compose logs --tail=30 backend
```

## Phần 5: Thay đổi hợp đồng API từ v1 sang v2

Phần này thực hiện khoảng 2 phút để minh họa quản lý vòng đời API khi triển khai breaking change có kiểm soát.

1. Gọi `GET /api/v1/movies` để xác nhận API cũ vẫn hoạt động và trả kèm các header vòng đời theo chuẩn RFC 8594 gồm `Deprecation: true`, `Sunset` và `Link` với `rel="successor-version"`:

```sh
curl -i "http://localhost:5000/api/v1/movies?page=1&limit=2"
```

2. Gọi `GET /api/v2/movies` để chỉ ra thay đổi cấu trúc payload gồm object `playback` và cursor pagination:

```sh
curl -i "http://localhost:5000/api/v2/movies?limit=2"
```

3. Chạy script minh họa consumer cũ gặp lỗi nếu không nâng cấp theo hợp đồng v2, cập nhật tham số nếu cần sau Bước 2:

```sh
python3 tests/demo/consumer_v1_vs_v2.py
```

## Phương án dự phòng offline

Nếu máy trình chiếu gặp sự cố Docker Daemon hoặc mất mạng trong lúc demo trực tiếp:

1. Khởi chạy Flask backend bằng SQLite cục bộ với `DATABASE_URL="sqlite:///mnp_offline.db"` và Frontend Vite bằng `npm run dev` theo hướng dẫn trong [`README.md`](../../README.md).
2. Sử dụng các báo cáo thực đo đã lưu sẵn để đối chiếu với giảng viên gồm `docs/security/w15-security-review.md`, `docs/evidence/w15-performance-evidence.md`, `docs/evidence/w15-test-report.md` và [`docs/evidence/w14-docker-demo-check.txt`](../evidence/w14-docker-demo-check.txt).
