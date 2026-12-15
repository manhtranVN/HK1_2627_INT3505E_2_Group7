# Kịch bản demo bảo vệ Tuần 15

Buổi bảo vệ diễn ra trong 10 phút cho dự án MNP (Movie Navigator Promax) trên bản phát hành `v1.0.0`. Nội dung tập trung vào bằng chứng kiểm thử tự động, đo hiệu năng trước và sau tối ưu, kiểm chứng bảo mật live và thay đổi hợp đồng API từ v1 sang v2, không trình diễn lại luồng UI cơ bản của Tuần 14.

## Chuẩn bị môi trường trước giờ bảo vệ

Từ thư mục gốc trên nhánh `main` tại tag `v1.0.0`, khởi động sạch toàn bộ 4 container trên Docker PostgreSQL 15:

```sh
cp -n .env.example .env 2>/dev/null || true
docker compose down -v
docker compose up -d --build
docker compose ps
```

Các dịch vụ và tài khoản mẫu sẵn có sau khi `seed.py` chạy xong:

- Frontend React Web và Admin UI tại `http://localhost:3000`
- Backend API phục vụ `/api/v1`, `/api/v2` và `/media/*` tại `http://localhost:5000`
- Swagger UI tích hợp Flask tại `http://localhost:5000/docs`
- Tài khoản mẫu: `admin@mnp.local` / `AdminDemo123!`, `minh.nguyen@example.com` / `UserDemo123!`, `lan.tran@example.com` / `UserDemo123!`

## Phần 1: Luồng nghiệp vụ ngắn

Phần này chạy khoảng 1,5 phút để chứng minh toàn bộ stack đang hoạt động với PostgreSQL 15.

1. Mở `http://localhost:3000`, lọc và mở chi tiết phim `Sintel`.
2. Xác nhận stream video hoạt động với `206 Partial Content`:

```sh
curl -i -H "Range: bytes=0-1023" http://localhost:5000/media/sintel-sample.mp4
```

3. Đăng nhập nhanh bằng `minh.nguyen@example.com` và mở `/recommendations` để xem danh sách gợi ý TF-IDF trả về kèm `strategy`, `score` và `reason`.

## Phần 2: Chạy automated tests tại chỗ

Phần này chạy khoảng 2 phút, kiểm chứng toàn bộ 115 ca kiểm thử `pytest` gồm chức năng, tích hợp, bảo mật, TF-IDF cache và vòng đời v2.

1. Chạy toàn bộ `pytest` kèm đo coverage trong Docker:

```sh
docker compose run --rm --no-deps -v "$PWD/tests:/app/tests:ro" backend \
  python -m pytest -v --cov=app --cov-report=term-missing /app/tests/pytest
```

2. Chạy riêng bộ kiểm thử bảo mật Tuần 15 gồm 11 kịch bản:

```sh
docker compose run --rm --no-deps -v "$PWD/tests:/app/tests:ro" backend \
  python -m pytest -v /app/tests/pytest/test_security_w15.py
```

3. Chạy Postman và Newman 23 requests với 40 assertions trực tiếp vào Docker PostgreSQL 15:

```sh
npx --yes newman run tests/postman/mnp-week13-qa.postman_collection.json \
  -e tests/postman/mnp-local.postman_environment.json \
  --reporters cli
```

4. Đối chiếu bảng tổng hợp 4 tầng kiểm thử cùng phần đánh giá các hạng mục chưa kiểm thử trong [`docs/evidence/w15-test-report.md`](../evidence/w15-test-report.md).

## Phần 3: Đo hiệu năng trước và sau tối ưu

Phần này trình bày khoảng 2 phút, chứng minh điểm nghẽn khi `RecommendationService` tái fit `TfidfVectorizer` trên từng request và hiệu quả của In-Memory Versioned TF-IDF Cache.

1. Giới thiệu kịch bản tải tái hiện được trong `tests/perf/load_test.py` ở các mức 1, 10, 25 và 50 concurrent users trong 30 giây theo workload mix 6 nhóm gồm `catalog_list` 25%, `catalog_detail` 20%, `similar_movies` 20%, `personal_recommendations` 15%, `watch_progress` 10% và `media_range_206` 10%.
2. Chạy một lượt đo nhanh trực tiếp vào Docker backend:

```sh
python3 tests/perf/load_test.py --base-url http://localhost:5000 --users 10 --duration 15 --warmup 2 --label live-demo
```

3. Mở [`docs/evidence/w15-performance-evidence.md`](../evidence/w15-performance-evidence.md) để đối chiếu bảng Before vs After trên 100 phim với 19.851 request đạt 0,00% lỗi: tại 10 VUs, thông lượng tăng 75,1% từ 74,30 lên 130,09 RPS và p95 nhóm AI giảm 77,8% từ 387,74 xuống 86,09 ms; tại 50 VUs, thông lượng tăng 76,4% từ 67,53 lên 119,10 RPS và p95 nhóm AI giảm 49,1% từ 1.592,51 xuống 810,74 ms.
4. Giải thích cơ chế tự hủy cache 3 lớp khi Admin thêm, sửa hoặc xóa phim và thể loại, kèm chữ ký DB đa worker và TTL 300 giây.

## Phần 4: Kiểm chứng bảo mật trực tiếp

Phần này thực hiện khoảng 2,5 phút để kích hoạt trực tiếp giới hạn tần suất mặc định 10 request mỗi 60 giây trên `/api/v1/auth/login`, kiểm tra header bảo mật và truy vết log.

1. Gửi 25 request liên tiếp tới `/api/v1/auth/login` để kích hoạt mã 429 trên cả 2 worker Gunicorn do bộ đếm lưu in-memory 10 request mỗi worker:

```sh
for i in $(seq 1 25); do
  curl -s -o /dev/null -w "req $i -> HTTP %{http_code}\n" \
    -X POST http://localhost:5000/api/v1/auth/login \
    -H "Content-Type: application/json" \
    -d '{"email":"minh.nguyen@example.com","password":"wrong-password"}'
done
```

2. Gửi thêm một request với cờ `-i` để kiểm tra `Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`, body RFC 7807 mã 429 với `errorCode: RATE_LIMIT_EXCEEDED`, cùng các header bảo mật `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY` và `Cache-Control: no-store`.
3. Kiểm chứng Anti-IDOR, RBAC và path traversal: token giả hoặc hết hạn trả `401`, user thường gọi `POST /api/v1/movies` hoặc vào `/admin` trả `403`, truy cập phim `hidden` hoặc đường dẫn `/media/..` trả `404`.
4. Xem log backend để đối chiếu `traceId` và xác nhận mật khẩu, JWT cùng header `Authorization` đã bị che:

```sh
docker compose logs --tail=30 backend
```

## Phần 5: Thay đổi hợp đồng API từ v1 sang v2

Phần này thực hiện khoảng 2 phút để minh họa quản lý vòng đời API khi triển khai breaking change có kiểm soát.

1. Gọi `GET /api/v1/movies` để xác nhận API cũ vẫn hoạt động và trả kèm 3 header chuẩn RFC 8594 gồm `Deprecation: true`, `Sunset` và `Link` với `rel="successor-version"`:

```sh
curl -i "http://localhost:5000/api/v1/movies?page=1&limit=2"
```

2. Gọi `GET /api/v2/movies` để chỉ ra thay đổi cấu trúc payload gồm phân trang cursor `pagination`, object `rating` và object `playback`:

```sh
curl -i "http://localhost:5000/api/v2/movies?limit=2"
```

3. Chạy script minh họa trực tiếp vào server đang chạy để thấy consumer v1 gặp `KeyError: 'streamUrl'` khi trỏ sang v2, còn consumer đã nâng cấp chạy thông suốt:

```sh
python3 tests/demo/consumer_v1_vs_v2.py http://localhost:5000
```

## Phương án dự phòng offline

Nếu máy trình chiếu gặp sự cố Docker Daemon hoặc mất mạng trong lúc demo trực tiếp:

1. Khởi chạy Flask backend bằng SQLite cục bộ với `DATABASE_URL="sqlite:///mnp_offline.db"` và Frontend Vite bằng `npm run dev` theo hướng dẫn trong [`README.md`](../../README.md), hoặc chạy `python3 tests/demo/consumer_v1_vs_v2.py` không cần tham số để chạy bằng Flask test client nội bộ.
2. Sử dụng các báo cáo thực đo đã lưu sẵn để đối chiếu với giảng viên gồm [`docs/security/w15-security-review.md`](../security/w15-security-review.md), [`docs/evidence/w15-performance-evidence.md`](../evidence/w15-performance-evidence.md), [`docs/evidence/w15-test-report.md`](../evidence/w15-test-report.md) và [`docs/evidence/w14-docker-demo-check.txt`](../evidence/w14-docker-demo-check.txt).
