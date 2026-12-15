# Báo cáo đánh giá bảo mật (security review) Tuần 15

Dự án: MNP (Movie Navigator Promax) · Môn: INT3505E (Nhóm 7)
Nhánh triển khai: `feat/w15-security-rate-limit` (trên nền `origin/main@cd66f22`)
Ngày cập nhật: 15/12/2026

## 1. Tổng quan và các hạng mục tăng cường bảo mật Tuần 15

Hệ thống MNP API (Flask Modular Monolith + PostgreSQL 15 + Nginx Reverse Proxy) áp dụng kiến trúc bảo mật nhiều lớp (defense-in-depth). Ở Tuần 15, nhóm phát triển bổ sung thêm các cơ chế phòng vệ phục vụ bảo vệ đồ án giai đoạn 2:

| Hạng mục Tuần 15 | Thành phần mã nguồn | Cơ chế bảo vệ và chuẩn tuân thủ |
| :--- | :--- | :--- |
| IP rate limiting (`429`) | `backend/app/security/rate_limit.py`, `backend/app/api/auth.py`, `backend/app/errors/exceptions.py` | Giới hạn tần suất cố định cửa sổ (fixed-window) theo `(client_ip, bucket)` cho `POST /api/v1/auth/login` và `POST /api/v1/auth/register` (cấu hình qua `.env`). Chặn sớm trước bước đọc body và băm Bcrypt; trả lỗi RFC 7807 HTTP `429` (`errorCode: RATE_LIMIT_EXCEEDED`) kèm `Retry-After`, `X-RateLimit-Limit`, `X-RateLimit-Remaining`, `X-RateLimit-Reset`. |
| Chống giả mạo IP qua header | `resolve_client_ip()` trong `backend/app/security/rate_limit.py` | Mặc định `TRUST_PROXY_HEADERS=false` luôn lấy `request.remote_addr`, ngăn kẻ tấn công xoay vòng `X-Forwarded-For` giả để vượt giới hạn tần suất; chỉ đọc `X-Forwarded-For` hoặc `X-Real-IP` khi bật tường minh sau Reverse Proxy tin cậy. |
| HTTP security headers | `backend/app/security/headers.py`, `backend/app/__init__.py` | Tự động gắn `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `X-Permitted-Cross-Domain-Policies: none` trên mọi response; gắn thêm `Cache-Control: no-store` cho nhánh `/api/v1/auth/*` để không cache response chứa JWT. |
| Rà soát và siết CORS production | `_resolve_cors_origins()` trong `backend/app/config.py`, `backend/app/__init__.py` | Hỗ trợ danh sách origin phân tách dấu phẩy; khi `APP_ENV=production` bắt buộc khai báo allowlist `http(s)://...` cụ thể (từ chối khởi động nếu để trống hoặc dùng wildcard `*`), khóa `supports_credentials=False`, giới hạn `methods`/`allow_headers` và chỉ expose các header hợp lệ (`X-Trace-Id`, `Location`, `Retry-After`, `X-RateLimit-*`). |
| Kiểm thử bảo mật tự động | `tests/pytest/test_security_w15.py` | Bổ sung 11 kịch bản kiểm thử chuyên sâu cho `429` + reset cửa sổ, giả mạo IP, security headers, CORS production, JWT giả/hết hạn/`alg=none`, chống leo quyền `role=admin`, anti-IDOR, `/admin` RBAC `403`, path traversal `/media/..` (`404`), đồng thời nâng test coverage của `health.py`, `media.py`, `logging_middleware.py` lên `100%`. |

### Tham số cấu hình bảo mật qua `.env`

| Biến môi trường | Mặc định (`.env.example`) | Ý nghĩa vận hành |
| :--- | :--- | :--- |
| `JWT_SECRET_KEY` | *(bắt buộc `>= 32` byte ở production)* | Khóa ký HS256 JWT; `_resolve_jwt_secret("production")` chặn khởi chạy nếu khóa yếu hoặc còn giá trị mẫu `replace-with-*`. |
| `JWT_EXPIRES_SECONDS` | `3600` | Thời hạn sống của JWT access token (tính bằng giây, kiểm tra số nguyên dương `>= 1`). |
| `CORS_ORIGINS` | `*` *(dev/test)* | Danh sách origin được phép gọi `/api/*`; ở `production` bắt buộc liệt kê tên miền cụ thể (ví dụ `https://app.mnp.vn,https://admin.mnp.vn`). |
| `RATE_LIMIT_ENABLED` | `true` | Bật hoặc tắt cơ chế giới hạn tần suất trên các endpoint xác thực. |
| `RATE_LIMIT_AUTH_MAX_REQUESTS` | `10` | Số request tối đa cho phép trên mỗi IP cho từng endpoint `/auth/login` và `/auth/register` trong một cửa sổ. |
| `RATE_LIMIT_AUTH_WINDOW_SECONDS` | `60` | Độ dài cửa sổ thời gian rate limit (giây). |
| `TRUST_PROXY_HEADERS` | `false` | Chỉ bật `true` khi cổng Flask `5000` được đặt phía sau Reverse Proxy nội bộ (Nginx/Ingress) đã lọc header `X-Forwarded-For`. |

## 2. Đánh giá chi tiết theo 4 lớp bảo mật

### Lớp 1: Xác thực và chống tấn công từ điển / brute-force (authentication)

1. Bảo vệ mật khẩu bằng Bcrypt và kiểm soát giới hạn 72-byte:
   - Mật khẩu không được lưu dạng rõ và không xuất hiện trong DTO (`serialize_user_profile` chỉ trích xuất `id`, `email`, `displayName`, `role`, `createdAt`).
   - `backend/app/security/passwords.py` dùng `bcrypt.hashpw(..., bcrypt.gensalt())` và `bcrypt.checkpw(...)` (xử lý an toàn cả trường hợp hash hỏng để không làm sập server `500`).
   - `validate_register_payload` và `validate_login_payload` kiểm tra độ dài theo byte UTF-8 (`<= 72` byte, đăng ký yêu cầu `>= 8` ký tự), tránh lỗi cắt cụt mật khẩu dài quá 72 byte của thuật toán Bcrypt.
2. Chống dò tìm tài khoản (anti-user enumeration):
   - `AuthService.login` trả về cùng một thông điệp lỗi `401 UNAUTHORIZED` (*"Email hoặc mật khẩu không chính xác."*) cho cả ba trường hợp: email không tồn tại, tài khoản bị vô hiệu hóa (`status != "active"`), hoặc sai mật khẩu.
3. Ký và xác thực JWT (`backend/app/security/jwt_utils.py`, `decorators.py`):
   - Cố định thuật toán `algorithms=["HS256"]` khi giải mã, chặn tấn công hạ cấp `alg: "none"` hoặc hoán đổi khóa bất đối xứng.
   - Mọi token mang đầy đủ `sub` (UUID v4), `role`, `iat`, `exp`, `jti` (UUID v4 cấp riêng cho từng lần phát hành).
   - Tách mã lỗi `TOKEN_EXPIRED` (`401`) khi token quá hạn `exp` và `UNAUTHORIZED` (`401`) khi sai chữ ký, sai định dạng header `Authorization: Bearer <token>`, thiếu `sub`, hoặc tài khoản tương ứng trong DB không tồn tại hay đã chuyển sang `disabled`.
4. Giới hạn tần suất IP (rate limiting HTTP `429`):
   - `InMemoryRateLimiter` sử dụng `threading.Lock` an toàn đa luồng, đồng hồ đơn điệu `time.monotonic` (không bị sai lệch khi đồng bộ NTP) và cơ chế tự dọn dẹp (`_prune_expired_unlocked`) khi số bucket vượt ngưỡng `512` để tránh rò rỉ bộ nhớ khi bị quét từ nhiều IP.
   - Decorator `@rate_limit_auth` đặt ngay đầu route `/auth/login` và `/auth/register`, từ chối request vượt ngưỡng trước khi parse JSON hay gọi `bcrypt.checkpw`, bảo vệ CPU khỏi tấn công Bcrypt DoS.

### Lớp 2: Phân quyền RBAC, chống IDOR và che giấu tài nguyên ẩn

1. Phân tách `401 Unauthorized` và `403 Forbidden`:
   - Mọi thao tác quản trị (`POST /api/v1/movies`, `PATCH /api/v1/movies/{movieId}`, `DELETE /api/v1/movies/{movieId}`, `POST /api/v1/genres`) đều gắn `@admin_required`. Khách chưa đăng nhập nhận `401 UNAUTHORIZED`; tài khoản `role=user` đã đăng nhập (kể cả khi truy cập từ giao diện `/admin`) nhận `403 FORBIDDEN`.
2. Chống leo thang đặc quyền (anti-privilege escalation):
   - Chống mass assignment khi đăng ký: nếu client chèn `"role": "admin"` hoặc `"isAdmin": true` vào body `POST /api/v1/auth/register`, tầng schema bỏ qua toàn bộ trường lạ và `AuthService.register` luôn khóa cứng `role="user"`.
   - Đối chiếu vai trò sống từ PostgreSQL: trong `_load_authenticated_user` (`backend/app/security/decorators.py`), `g.current_role` được gán từ `user.role` truy vấn trực tiếp trong cơ sở dữ liệu chứ không tin vào claim `role` trong payload JWT. Khi một quản trị viên bị hạ quyền xuống `user` hoặc bị khóa `disabled`, token cũ dù chưa hết hạn `exp` vẫn bị chặn quyền admin ngay lập tức.
3. Chống IDOR (Insecure Direct Object Reference) trên `/api/v1/me/*`:
   - Thiết kế URL `/api/v1/me/favorites`, `/me/ratings`, `/me/watch-progress`, `/me/preferences/genres`, `/me/recommendations` và `/auth/me` không nhận `userId` trên đường dẫn.
   - Mọi tham số giả mạo như `?userId=<victim_uuid>` hoặc header `X-User-Id` đều bị bỏ qua; nếu gửi `userId` trong JSON body của `PUT /me/*`, schema validator từ chối với `422 VALIDATION_ERROR`. Toàn bộ truy vấn repository đều khóa theo `g.current_user_id` lấy từ JWT `sub` đã xác thực chữ ký.
4. Chính sách `404 masking` cho tài nguyên ẩn (`status: hidden`):
   - Phim chưa xuất bản hoặc đã xóa mềm (`is_published = False`) bị ẩn khỏi `Guest` và `user` trên `GET /api/v1/movies` (kể cả khi truyền `?includeHidden=true`).
   - Khi `Guest` hoặc `user` truy cập trực tiếp UUID phim ẩn qua `GET /movies/{id}`, `GET /movies/{id}/similar`, `PUT /me/favorites/{id}`, `PUT /me/ratings/{id}`, hoặc `PUT /me/watch-progress/{id}`, backend trả về `404 NOT_FOUND` thay vì `403 FORBIDDEN`, tránh rò rỉ thông tin về sự tồn tại của UUID phim nội bộ.

### Lớp 3: Kiểm tra đầu vào, chống path traversal và bảo vệ trình duyệt

1. Kiểm tra `Content-Type`, cú pháp JSON và ràng buộc kiểu dữ liệu:
   - `parse_json_object()` yêu cầu `Content-Type: application/json` (trả về `415 Unsupported Media Type` nếu sai MIME) và bắt buộc gốc payload là JSON object `{...}` (trả về `400 Bad Request` cho mảng `[]`, chuỗi, số, `null`, hoặc JSON rỗng/lỗi cú pháp).
   - Hệ thống kiểm tra UUID hợp lệ trên mọi tham số đường dẫn (`parse_uuid_v4` trả về `400`), số nguyên truy vấn không chứa dấu gạch dưới `1_0` hay kiểu `bool` (`parse_int_query`), điểm đánh giá `Decimal` từ `1,0` đến `5,0` bước `0,5` (chặn `NaN`, `Infinity`, `-Infinity` trả về `422`), URI `http`/`https` bắt buộc có `hostname` hợp lệ (`is_valid_uri`), và từ chối trường dư (`additionalProperties: false` trả về `422`).
2. Phòng chống SQL injection:
   - Toàn bộ truy vấn dữ liệu (`100%`) dùng SQLAlchemy 2.0 ORM và câu lệnh tham số hóa (`bound parameters`), không ghép nối chuỗi SQL thủ công ở bất kỳ repository nào (kể cả tham số tìm kiếm tự do `q` trên `GET /api/v1/movies`).
3. Chống path traversal và kiểm tra biên byte-range tại `/media/<path:filename>`:
   - `backend/app/api/media.py` chuẩn hóa cả thư mục gốc lẫn đường dẫn đích bằng `Path.resolve()` rồi kiểm tra `target.is_relative_to(media_root)` và `target.is_file()`. Mọi nỗ lực thoát thư mục (`/media/..`, `/media/../secret.txt`, `/media/%2e%2e/...`) hoặc trỏ vào thư mục con đều trả về `404`, không đọc tệp cấu hình hay mã nguồn ngoài `MEDIA_DIR`.
   - Bộ phân tích `Range` tuân thủ RFC 9110: từ chối đơn vị khác `bytes=`, tệp rỗng `0` byte, `bytes=-`, `bytes=-0`, `start >= file_size` hoặc `start > end` bằng mã `416 Range Not Satisfiable` kèm `Content-Range: bytes */<size>`.
4. Bảo vệ phía trình duyệt (security headers và CORS):
   - `X-Content-Type-Options: nosniff` ngăn trình duyệt tự suy đoán MIME dẫn tới XSS qua tệp tải về; `X-Frame-Options: DENY` chống tấn công Clickjacking nhúng giao diện/API vào `<iframe>` độc hại.
   - Cấu hình CORS tách riêng môi trường phát triển và production, không bật cookie cross-origin (`supports_credentials=False`), loại bỏ bề mặt tấn công CSRF trên kiến trúc Bearer Token.

### Lớp 4: Che giấu lỗi nội bộ và khử bí mật trong log

1. Che giấu chi tiết hạ tầng qua chuẩn lỗi RFC 7807 (`backend/app/errors/handlers.py`):
   - Mọi ngoại lệ không lường trước (`Exception`, bao gồm lỗi kết nối PostgreSQL `OperationalError` tại `/api/v1/health` hoặc các route nghiệp vụ) đều được gom về phản hồi chuẩn `application/problem+json` mã `500 INTERNAL_SERVER_ERROR` với thông điệp tổng quát tiếng Việt và mã `traceId` (UUID v4) khớp với header `X-Trace-Id`. Stack trace Python, cấu trúc bảng SQL và mật khẩu trong `DATABASE_URL` không lọt ra HTTP response.
2. Chống log injection qua `X-Trace-Id` / `X-Request-Id`:
   - `_resolve_request_trace_id()` trong `backend/app/logging_middleware.py` chỉ chấp nhận tái sử dụng mã truy vết từ client nếu parse thành công `uuid.UUID(...)`; mọi chuỗi chứa ký tự xuống dòng, điều khiển hoặc payload độc hại đều bị loại bỏ và thay bằng UUID v4 mới do server tự sinh.
3. Tự động che giấu thông tin nhạy cảm đa tầng (`sanitize_log_payload` và `redact_sensitive_text`):
   - Trước khi ghi ra `stdout` dưới dạng JSON một dòng, middleware quét đệ quy qua `dict`, `list`, `tuple` và `str`:
     - Mọi khóa chứa từ khóa nhạy cảm (`password`, `passwd`, `secret`, `token`, `authorization`, `cookie`, `api_key`, `apikey`, `jwt`, không phân biệt hoa thường hay dấu `-`/`_`) đều bị thay giá trị thành `"[REDACTED]"`.
     - Mọi chuỗi văn bản tự do (kể cả thông điệp `str(err)` trong `unhandled_exception`) đều được quét regex che mẫu `Bearer <credentials>` thành `Bearer [REDACTED]` và chuỗi JWT 3 đoạn `eyJ...` thành `[REDACTED]`.

## 3. Bằng chứng kiểm thử tự động và lệnh kiểm chứng trực tiếp

### Bảng đối chiếu kiểm thử bảo mật (`tests/pytest/test_security_w15.py`)

Toàn bộ bộ kiểm thử tự động đạt `106/106` tests PASS (tăng từ 95 lên 106 tests), tỷ lệ câu lệnh được kiểm thử đạt `99%` (`1.971 / 1.985` statements), trong đó tất cả mô-đun bảo mật, cấu hình và 3 mô-đun mục tiêu (`health.py`, `media.py`, `logging_middleware.py`) đều đạt `100%` coverage:

| Nhóm kiểm chứng | Hàm kiểm thử trong `test_security_w15.py` | Kết quả và coverage |
| :--- | :--- | :--- |
| Rate Limit `429` trên `/auth/login`, `Retry-After`, `X-RateLimit-*`, cô lập IP và reset cửa sổ | `test_login_rate_limit_429_headers_rfc7807_and_window_reset` | PASS (`rate_limit.py`: `100%`) |
| Rate Limit `/auth/register`, chống giả mạo `X-Forwarded-For` và chế độ `TRUST_PROXY_HEADERS` | `test_register_rate_limit_anti_spoofing_and_proxy_header_modes` | PASS (`auth.py`: `100%`) |
| Cờ tắt `RATE_LIMIT_ENABLED`, tự dọn bộ nhớ `> 512` IP và gom lỗi Werkzeug `429` về RFC 7807 | `test_rate_limiter_disable_flag_auto_init_pruning_and_werkzeug_429` | PASS (`handlers.py`: `100%`) |
| Security Headers (`nosniff`, `DENY`, `Referrer-Policy`, `Cache-Control: no-store`) | `test_security_headers_present_across_success_media_docs_and_errors` | PASS (`headers.py`: `100%`) |
| Chốt chặn CORS Production (chặn `*`, kiểm tra allowlist Origin) và parser cấu hình `.env` | `test_production_cors_guards_and_env_config_parsers` | PASS (`config.py`: `100%`) |
| JWT giả chữ ký, sửa payload `role=admin`, `alg="none"`, token hết hạn và user không tồn tại (`401`) | `test_forged_tampered_alg_none_expired_and_orphaned_jwt_return_401` | PASS (`jwt_utils.py`: `100%`) |
| Chặn leo quyền `role=admin` khi đăng ký, hạ quyền DB so với JWT cũ, chặn user gọi API Admin (`403`) và `404` masking | `test_privilege_escalation_prevention_and_admin_rbac_403` | PASS (`decorators.py`: `100%`) |
| Anti-IDOR chéo giữa 2 user trên `/me/*` và vô hiệu hóa `?userId=` / `X-User-Id` | `test_cross_user_anti_idor_all_me_resources_and_spoofed_userid_ignored` | PASS (`me.py`: `100%`) |
| Chống Path Traversal `/media/..` (`404`) và các nhánh biên `Range` (`416`, early EOF) | `test_media_path_traversal_and_range_edge_branches` | PASS (`media.py`: `100%`) |
| Sập kết nối DB tại `/api/v1/health` trả RFC 7807 `500` không lộ chuỗi mật khẩu DB | `test_health_database_outage_returns_rfc7807_500_without_secret_leak` | PASS (`health.py`: `100%`) |
| Khử bí mật đệ quy trên `list`/`tuple` và ghim `traceId` lười (`get_trace_id`) | `test_logging_middleware_list_redaction_and_lazy_trace_id_pinning` | PASS (`logging_middleware.py`: `100%`) |

### Lệnh chạy kiểm chứng nhanh

```sh
# 1. Chạy riêng bộ kiểm thử bảo mật Tuần 15
pytest -v tests/pytest/test_security_w15.py

# 2. Chạy toàn bộ pytest kèm báo cáo test coverage
pytest -v --cov=app --cov-report=term-missing tests/pytest

# 3. Kích hoạt trực tiếp HTTP 429 + kiểm tra Retry-After, X-RateLimit-* và Security Headers khi demo live
for i in $(seq 1 11); do
  curl -s -o /dev/null -w "req $i -> HTTP %{http_code}\n" \
    -X POST http://localhost:5000/api/v1/auth/login \
    -H "Content-Type: application/json" \
    -d '{"email":"minh.nguyen@example.com","password":"wrong-password"}'
done

curl -i -X POST http://localhost:5000/api/v1/auth/login \
  -H "Content-Type: application/json" \
  -d '{"email":"minh.nguyen@example.com","password":"wrong-password"}'
```

## 4. Bảng rủi ro còn lại và khuyến nghị nâng cấp production

Trong phạm vi MVP và bảo vệ đồ án, hệ thống đáp ứng đầy đủ các yêu cầu bảo mật đặt ra, nhưng vẫn còn một số đánh đổi kiến trúc cần nâng cấp khi đưa lên môi trường production quy mô lớn:

| # | Rủi ro còn lại (residual risk) | Mức độ | Nguyên nhân / giới hạn hiện tại trong MVP | Khuyến nghị giải pháp cho production |
| :---: | :--- | :---: | :--- | :--- |
| 1 | Rate limit lưu trong RAM từng worker process (multi-worker drift) | Trung bình - Cao | `InMemoryRateLimiter` lưu bộ đếm trong bộ nhớ tiến trình Python. Khi chạy Gunicorn nhiều worker (`--workers N`) hoặc scale ngang nhiều container, ngưỡng thực tế của một IP có thể giãn tới tối đa `N × RATE_LIMIT_AUTH_MAX_REQUESTS` và bộ đếm bị xóa khi khởi động lại container. | Chuyển tầng lưu trữ bộ đếm sang Redis tập trung (dùng thuật toán Sliding Window Counter hoặc Token Bucket qua atomic Lua script hoặc `Flask-Limiter` với `redis://`), giúp đồng bộ hạn mức giữa mọi worker và replica. |
| 2 | Chưa có refresh token và danh sách thu hồi JWT tức thời (revocation list) | Trung bình - Cao | Access token hiện là stateless JWT có thời hạn mặc định `3600` giây. Hệ thống đã chặn được tài khoản bị khóa (`status = disabled`) nhờ tra cứu DB, nhưng chưa thể thu hồi riêng lẻ từng token khi người dùng bấm "Đăng xuất" hoặc đổi mật khẩu trước khi token hết hạn `exp`. | Rút ngắn thời hạn Access Token xuống 5-15 phút, bổ sung Refresh Token xoay vòng (Refresh Token Rotation) lưu hash trong DB/Redis, và duy trì JWT Revocation List theo claim `jti` trên Redis với TTL bằng thời gian còn lại của `exp`. |
| 3 | Lưu JWT trong `localStorage` trên SPA và thiếu HSTS / CSP ở tầng TLS Edge | Trung bình | Frontend React hiện lưu Bearer token tại `localStorage` để gọi REST API; nếu phát sinh lỗ hổng XSS từ thư viện bên thứ ba, script độc hại có thể đọc được token. Ngoài ra, MVP chạy HTTP cục bộ nên chưa bật HSTS. | Đặt hệ thống sau HTTPS/TLS tại Nginx/Cloudflare kèm header `Strict-Transport-Security` (HSTS) và `Content-Security-Policy`; chuyển Refresh Token sang `HttpOnly; Secure; SameSite=Strict` cookie và chỉ giữ Access Token ngắn hạn trong bộ nhớ RAM của ứng dụng React. |
| 4 | Rủi ro cấu hình sai `TRUST_PROXY_HEADERS` nếu lộ cổng backend trực tiếp | Trung bình | Nếu bật `TRUST_PROXY_HEADERS=true` để đọc `X-Forwarded-For` từ Nginx nhưng vẫn mở công khai cổng `5000` của container `backend` ra Internet, kẻ tấn công có thể gọi thẳng cổng `5000` kèm `X-Forwarded-For` giả. | Trong production, không publish cổng `5000` ra host công cộng (chỉ cho phép giao tiếp trong mạng nội bộ Docker/Kubernetes từ Nginx Ingress) và cấu hình `Werkzeug ProxyFix` chỉ tin cậy dải CIDR cụ thể của Load Balancer. |
| 5 | Đường dẫn phát video `/media/*` chưa có chữ ký thời hạn (signed URL) | Thấp - Trung bình | Các tệp video mẫu CC BY 3.0 hiện được phục vụ công khai qua `/media/<filename>` để trình duyệt phát trực tiếp bằng thẻ `<video>` chuẩn HTTP 206 mà không cần gửi header `Authorization`. | Với kho phim bản quyền thương mại, tách lưu trữ video sang Object Storage + CDN (S3/GCS + CloudFront/Cloud CDN) và cấp Pre-signed URL hoặc Signed Cookie ngắn hạn gắn với phiên xem hợp lệ của người dùng. |
