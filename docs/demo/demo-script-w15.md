# Kịch bản demo bảo vệ Tuần 15 (Final Defense)

Buổi bảo vệ kéo dài 10 phút trên nhánh `main` (mốc phát hành `v1.0.0`, tích hợp Docker PostgreSQL 15, media thật và AI Ending Studio). Trọng tâm buổi demo là chứng minh chất lượng API qua kiểm thử tự động, hiệu năng trước và sau tối ưu, bảo mật trực tiếp và chuyển đổi vòng đời API từ v1 sang v2.

## Chuẩn bị trước giờ bảo vệ (2 phút)

Mở PowerShell tại thư mục gốc của repo và khởi động sạch 6 container (`postgres`, `backend`, `frontend`, `swagger-ui`, `prometheus`, `grafana`) cùng container Locust (`:8089`):

```powershell
if (!(Test-Path ".env")) { Copy-Item ".env.example" ".env" }
docker compose down -v
docker compose up -d --build --wait
docker rm -f mnp-locust 2>$null
docker run -d --name mnp-locust --restart unless-stopped --network hk1_2627_int3505e_2_group7_mnp-net -p 8089:8089 -v "${PWD}/tests/perf:/mnt/locust:ro" locustio/locust -f /mnt/locust/locustfile.py --host http://backend:5000
docker compose ps
```

Mở sẵn 5 cửa sổ/tab trước khi bắt đầu trình bày (lưu ý dùng `127.0.0.1` cho lệnh CLI Python trên Windows để tránh timeout IPv6 Docker proxy):

1. Trình duyệt tab 1: `http://localhost:3000` (Frontend React + Admin UI).
2. Trình duyệt tab 2: `http://localhost:5000/docs` (Swagger UI phục vụ hợp đồng `openapi/openapi.yaml`).
3. Trình duyệt tab 3: `http://127.0.0.1:3001/d/mnp-api-overview/mnp-api-observability-golden-signals` (Grafana Golden Signals dashboard, auto-refresh 5 giây).
4. Trình duyệt tab 4: `http://127.0.0.1:8089` (Locust Web UI trỏ sẵn tới `http://backend:5000`).
5. Cửa sổ PowerShell tại thư mục gốc repo để chạy lệnh kiểm thử và curl trực tiếp.

Tài khoản mẫu có sẵn sau khi `seed.py` khởi tạo:

- Quản trị viên: `admin@mnp.local` / `AdminDemo123!`
- Người dùng chuẩn (có sẵn lịch sử yêu thích và tiến độ xem): `minh.nguyen@example.com` / `UserDemo123!`
- Người dùng phụ (kiểm thử cách ly dữ liệu cá nhân): `lan.tran@example.com` / `UserDemo123!`

---

## Chặng 1 (00:00 - 01:30): Luồng nghiệp vụ, media HTTP 206 và AI Ending Studio

Mục tiêu: chứng minh toàn bộ stack Web, Flask, PostgreSQL 15 và Media đang phục vụ dữ liệu thật.

1. Trên `http://localhost:3000`, cho giảng viên xem danh sách phim với 12 poster `.webp` thật từ Blender Studio, bấm vào phim **Sintel** và phát thử trích đoạn trên trình phát (bản đầy đủ `14:48`, `34 MB`).
2. Kiểm tra phản hồi stream byte-range từ backend:

```powershell
curl.exe -i -r 0-1023 http://localhost:5000/media/sintel-sample.mp4
```

   Kết quả cần chỉ ra: mã HTTP `206 Partial Content`, `Content-Range: bytes 0-1023/...` và `Accept-Ranges: bytes`.
3. Kéo xuống mục **AI tạo cái kết thay thế** trên trang chi tiết `Sintel`:
   - Chọn sắc thái **Có hậu**, bấm **AI tạo cái kết** để trình chiếu đoạn văn kết, 3 cảnh storyboard kèm ảnh minh họa 16:9, clip MP4 cái kết `/media/endings/sintel-2010-happy.mp4` và hộp **Prompt dựng video (Google Flow / Veo)**.
   - Chuyển sang sắc thái **Lật kèo** và bấm tạo lại để thấy clip + khung hình storyboard đổi theo đúng sắc thái mới và lưu lịch sử trong phiên xem.
4. Đăng nhập `minh.nguyen@example.com` / `UserDemo123!`, mở mục **Gợi ý cho bạn** (`/recommendations`) để chỉ ra danh sách gợi ý TF-IDF trả về `strategy: "content_based"`, điểm tương đồng `score` và giải thích `reason`.

---

## Chặng 2 (01:30 - 03:30): Kiểm thử tự động tại chỗ

Mục tiêu: xác nhận độ phủ của bộ kiểm thử tự động và phần phạm vi chưa kiểm thử.

1. Chạy toàn bộ test suite `pytest` kèm đo statement coverage trong container backend:

```powershell
docker compose run --rm --no-deps -v "${PWD}/tests:/app/tests:ro" backend `
  python -m pytest -v --cov=app --cov-report=term-missing /app/tests/pytest
```

   Hoặc chạy nhanh bộ kiểm thử bảo mật và AI vừa bổ sung:

```powershell
docker compose run --rm --no-deps -v "${PWD}/tests:/app/tests:ro" backend `
  python -m pytest -v /app/tests/pytest/test_security_w15.py /app/tests/pytest/test_ai_story_and_ending.py
```

2. Chạy bộ kiểm thử API E2E bằng Newman trực tiếp vào PostgreSQL 15:

```powershell
npx --yes newman run tests/postman/mnp-week13-qa.postman_collection.json `
  -e tests/postman/mnp-local.postman_environment.json `
  --reporters cli
```

   Kết quả mong đợi: `23` requests và `40/40` assertions đều đạt.
3. Mở [`docs/evidence/w15-test-report.md`](../evidence/w15-test-report.md) trên IDE để chỉ ra 4 tầng kiểm thử đã làm (`119/119` pytest với `98%` coverage trên `main`, `115/115` pytest `99%` coverage ở mốc tag `v1.0.0`, Newman `23/23`, Redocly `0` lỗi) và phần chưa kiểm thử (Playwright E2E trình duyệt tự động, DAST OWASP ZAP, tải quy mô `> 10.000` phim, chaos test ngắt DB giữa giao dịch).

---

## Chặng 3 (03:30 - 05:30): Hiệu năng, Locust tải trực tiếp và Grafana Monitoring

Mục tiêu: trình diễn đồ thị tải thật bằng Locust + Grafana, sau đó đối chiếu số liệu Before/After để giải thích điểm nghẽn GIL và hiệu quả của Versioned TF-IDF Cache.

1. Chia đôi màn hình: bên trái mở **Grafana** (`http://127.0.0.1:3001/d/mnp-api-overview/mnp-api-observability-golden-signals`), bên phải mở **Locust** (`http://127.0.0.1:8089`), nhập `25` users / ramp up `5`, bấm **Start**.
2. Chỉ ra biểu đồ Total Throughput (RPS), Latency `p50`/`p95` theo endpoint và `HTTP Responses by Status Code` (`200` + `206`) cập nhật trực tiếp trên Grafana (Prometheus scrape `http://backend:5000/metrics` mỗi 5 giây), rồi bấm **Stop** trên Locust.
3. Chạy nhanh một lượt `load_test.py` ở mức `10` VUs trong `10` giây để in bảng tổng hợp CLI (kèm dùng `127.0.0.1` trên Windows):

```powershell
C:\Python314\python.exe tests/perf/load_test.py --base-url http://127.0.0.1:5000 --users 10 --duration 10 --warmup 2 --label live-demo
```

4. Mở [`docs/evidence/w15-performance-evidence.md`](../evidence/w15-performance-evidence.md) hoặc slide biểu đồ để đối chiếu số liệu thực đo trên danh mục 100 phim (`19.851` request ở 4 mức `1`, `10`, `25`, `50` VUs, tỷ lệ lỗi `0,00%`):
   - Tại `10` VUs: thông lượng tăng từ `74,30` lên `130,09` RPS (`+75,1%`), độ trễ p95 nhóm AI giảm từ `387,74` xuống `86,09 ms` (`-77,8%`).
   - Tại `50` VUs: thông lượng tăng từ `67,53` lên `119,10` RPS (`+76,4%`), độ trễ p95 nhóm AI giảm từ `1.592,51` xuống `810,74 ms` (`-49,1%`).
5. Giải thích ngắn cơ chế cache 3 lớp trong `backend/app/services/recommendation_service.py`: `threading.RLock` single-flight tránh thundering herd, snapshot bất biến tách ORM, và tự hủy qua Admin CRUD + DB catalog signature đa worker + TTL `300s`.

---

## Chặng 4 (05:30 - 08:00): Kiểm chứng bảo mật trực tiếp

Mục tiêu: kích hoạt thực tế cơ chế chống brute-force `429`, chặn truy cập chéo (Anti-IDOR), kiểm soát quyền RBAC và che dữ liệu nhạy cảm trong log.

1. Gửi 25 request liên tiếp tới `/api/v1/auth/login` để kích hoạt HTTP `429` trên cả 2 worker Gunicorn (ngưỡng `10` request / `60` giây mỗi IP theo worker):

```powershell
1..25 | ForEach-Object {
  $code = curl.exe -s -o NUL -w "%{http_code}" -X POST http://127.0.0.1:5000/api/v1/auth/login `
    -H "Content-Type: application/json" `
    -d '{"email":"minh.nguyen@example.com","password":"wrong-password"}'
  "req $_ -> HTTP $code"
}
```

2. Gửi thêm 1 request kèm `-i` để đọc header `Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`, body RFC 7807 `RATE_LIMIT_EXCEEDED` và các header bảo mật (`X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Cache-Control: no-store`):

```powershell
curl.exe -i -X POST http://127.0.0.1:5000/api/v1/auth/login `
  -H "Content-Type: application/json" `
  -d '{"email":"minh.nguyen@example.com","password":"wrong-password"}'
```

3. Mở nhanh tab **Grafana** để chỉ ra ô **Rate Limited (HTTP 429)** (`sum(mnp_http_rate_limited_total)`) vừa nhảy số theo thời gian thực.
4. Kiểm chứng nhanh RBAC và path traversal:
   - Trên trình duyệt đang đăng nhập `minh.nguyen@example.com`, thử truy cập `http://localhost:3000/admin` hoặc gọi `POST /api/v1/movies` bằng token user để thấy mã `403 Forbidden`.
   - Thử truy cập path traversal `curl.exe -i "http://127.0.0.1:5000/media/../../openapi/openapi.yaml"` để xác nhận trả `404` nhờ `Path.resolve()`.
5. Xem log backend để đối chiếu `traceId` và xác nhận mật khẩu / `Authorization` header bị thay thành `[REDACTED]`:

```powershell
docker compose logs --tail=25 backend
```

---

## Chặng 5 (08:00 - 10:00): Quản lý vòng đời API và breaking change từ v1 sang v2

Mục tiêu: chứng minh cơ chế báo trước ngừng hỗ trợ theo RFC 8594 và ảnh hưởng thực tế của breaking change đối với consumer cũ.

1. Gọi endpoint cũ `/api/v1/movies` để kiểm tra 3 header chuẩn RFC 8594 (`Deprecation: true`, `Sunset`, `Link` với `rel="successor-version"`):

```powershell
curl.exe -i "http://localhost:5000/api/v1/movies?page=1&limit=2"
```

2. Gọi endpoint mới `/api/v2/movies` để chỉ ra cấu trúc mới gồm phân trang cursor `pagination`, object `rating` và object `playback`:

```powershell
curl.exe -i "http://localhost:5000/api/v2/movies?limit=2"
```

3. Chạy script minh họa consumer cũ vs consumer mới trực tiếp vào Docker server đang chạy:

```powershell
C:\Python314\python.exe tests/demo/consumer_v1_vs_v2.py http://127.0.0.1:5000
```

   Kết quả cần chỉ ra: consumer viết cho `v1` gặp `KeyError: 'streamUrl'` khi đọc payload `v2`, còn consumer đã chuyển sang đọc `playback.streamUrl` và `pagination.nextCursor` xử lý thông suốt.

---

## Trả lời nhanh các câu hỏi thường gặp khi bảo vệ

1. **Phần clip và ảnh cái kết AI có phải đang chạy demo offline không?**
   Có. Khi `.env` chưa cấu hình `GEMINI_API_KEY`, nội dung văn bản do `local-narrative-engine` sinh cục bộ; còn 4 key-frame storyboard 16:9 của `Sintel` và 6 clip MP4 `/media/endings/*.mp4` là tài sản demo dựng sẵn để phát ổn định qua HTTP `206` trong lúc bảo vệ mà không tốn 30 đến 90 giây chờ render video trực tuyến. Khi gắn `GEMINI_API_KEY` vào `.env`, kịch bản gọi `gemini-2.5-flash` thật; nếu xuất clip MP4 từ Google Flow theo `flowPrompt` rồi đặt đúng tên `<movie-slug>-<tone>.mp4` trong `static/videos/endings/`, backend tự động phục vụ clip đó mà không phải sửa mã nguồn.
2. **Vì sao nhóm chọn Modular Monolith thay vì tách ngay thành microservices?**
   Quy mô dữ liệu MVP gồm vài trăm phim và người dùng, việc tách container riêng cho Recommendation hoặc Catalog sẽ phát sinh chi phí mạng nội bộ, đồng bộ nhất quán giữa PostgreSQL và vector index. Kiến trúc hiện tại chia rõ 4 tầng (`api`, `services`, `repositories`, `models`), cô lập snapshot TF-IDF không giữ session ORM và thiết kế sẵn ranh giới để tách `Recommendation Service` khi tải vượt ngưỡng 1 máy chủ.
3. **Điểm hạn chế hiện tại của Rate Limit và TF-IDF Cache là gì?**
   Cả hai đều lưu trong RAM của từng worker Gunicorn (`2 workers x 4 threads`). Do đó ngưỡng rate limit login áp dụng độc lập theo từng worker (tối đa 20 lần sai trên 2 worker thay vì 10 lần tuyệt đối trên toàn cụm) và mỗi worker giữ 1 bản sao ma trận TF-IDF riêng. Hướng khắc phục ở giai đoạn production là chuyển bộ đếm rate limit và snapshot cache sang Redis dùng chung.
4. **Vì sao `v2` đổi sang cursor pagination và tránh làm gãy consumer như thế nào?**
   Phân trang offset của `v1` có nhược điểm trùng hoặc sót dòng khi danh mục có thêm/ẩn phim ở giữa lúc cuộn trang, đồng thời `OFFSET` lớn gây chậm trên SQL. `v2` gom metadata lồng vào `pagination`, `rating`, `playback`, đồng thời giữ nguyên `/api/v1/movies` chạy song song kèm header RFC 8594 (`Deprecation`, `Sunset`, `Link`) để consumer có lộ trình nâng cấp 6 tháng mà không bị ngắt kết nối đột ngột.
5. **Coverage đạt 98-99% nhưng hệ thống còn thiếu loại kiểm thử nào?**
   Bộ pytest chủ yếu kiểm tra API, schema, bảo mật mức đơn vị/tích hợp trên Flask test client và Postman/Newman kiểm thử E2E trên Docker PostgreSQL 15. Nhóm chưa triển khai kiểm thử giao diện tự động trên trình duyệt thật bằng Playwright, chưa quét lỗ hổng động (DAST) bằng OWASP ZAP và chưa thử tải ở quy mô trên 10.000 phim hoặc chaos test ngắt kết nối DB giữa giao dịch.

---

## Phương án dự phòng offline

Nếu máy trình chiếu không bật được Docker Desktop hoặc mạng chập chờn:

1. Chạy backend trực tiếp với SQLite cục bộ và chạy Vite dev server:
   - Terminal 1 (từ `backend`): `C:\Python314\python.exe run.py` (kèm `$env:DATABASE_URL = "sqlite:///mnp_offline.db"`).
   - Terminal 2 (từ `frontend`): `npm run dev`.
2. Chạy `C:\Python314\python.exe tests/demo/consumer_v1_vs_v2.py` (không truyền URL) để minh họa bằng Flask test client nội bộ.
3. Sử dụng ngay các tệp kết quả đã lưu sẵn trong `docs/evidence/` gồm [`w15-test-report.md`](../evidence/w15-test-report.md), [`w15-performance-evidence.md`](../evidence/w15-performance-evidence.md), [`w15-docker-release-check.txt`](../evidence/w15-docker-release-check.txt) và [`docs/security/w15-security-review.md`](../security/w15-security-review.md).
