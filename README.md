# MNP: Movie Navigator Promax

MNP là nền tảng khám phá, xem phim mẫu và gợi ý phim cá nhân hóa theo nội dung, xây dựng theo kiến trúc Flask Modular Monolith 4 lớp kết nối PostgreSQL 15, tích hợp AI TF-IDF với Cosine Similarity và giao diện React Web cùng Admin UI. Hệ thống tuân thủ hợp đồng OpenAPI 3.0.3 với 21 operations và endpoint phát video chuẩn HTTP Byte-Range `206 Partial Content`. Xem [Project Brief](docs/project-brief.md) để nắm phạm vi MVP và bài toán cốt lõi.

## Cấu trúc repository

| Thư mục / Tệp                            | Nội dung                                                                                                            |
| ------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- |
| [`backend/`](backend/)                     | Mã nguồn Flask 4 lớp, 8 ORM models, Alembic migrations, `scripts/seed.py`, Dockerfile và entrypoint.           |
| [`frontend/`](frontend/)                   | Ứng dụng React + Vite + TypeScript cho người dùng và trang quản trị Admin UI cùng Nginx proxy.              |
| [`docker-compose.yml`](docker-compose.yml) | Cấu hình khởi chạy full-stack gồm PostgreSQL 15, Flask backend, Frontend và Swagger UI.                        |
| [`.env.example`](.env.example)             | Mẫu biến môi trường dùng cho Docker Compose và chạy cục bộ.                                                |
| [`openapi/`](openapi/)                     | Hợp đồng API OpenAPI 3.0.3 cho 21 operations v1, bản xem trước `openapi-v2-preview.yaml` và schema lỗi RFC 7807. |
| [`static/videos/`](static/videos/)         | Các tệp video mẫu `.mp4` phục vụ kiểm thử HTTP `206` và tài liệu ghi công Blender CC BY 3.0.          |
| [`tests/`](tests/)                         | Bộ kiểm thử tự động `pytest`, Postman / Newman 23 requests, load test `tests/perf/` và demo `tests/demo/`. |
| [`docs/`](docs/)                           | Kiến trúc, mô hình dữ liệu, phân tích patterns, bảo mật, hiệu năng, vòng đời API, DX, kịch bản demo và báo cáo. |
| [`mock/`](mock/)                           | Cấu hình Prism Mock Server độc lập từ Tuần 12.                                                                |

## Cài đặt và khởi chạy full-stack bằng Docker

### 1. Clone mã nguồn và cấu hình môi trường

```sh
git clone https://github.com/manhtranVN/HK1_2627_INT3505E_2_Group7.git
cd HK1_2627_INT3505E_2_Group7
cp .env.example .env
```

Có thể chỉnh lại `JWT_SECRET_KEY`, `POSTGRES_PASSWORD` hoặc `SWAGGER_PORT` trong tệp `.env` nếu cổng `8080` trên máy đang được sử dụng. Tuyệt đối không commit tệp `.env` thật lên Git.

### 2. Khởi động toàn bộ dịch vụ

```sh
docker compose up -d --build
docker compose ps
```

Khi khởi động, container `mnp-backend` tự động đợi PostgreSQL sẵn sàng, chạy `alembic upgrade head` để tạo đủ 8 bảng và chạy `backend/scripts/seed.py` theo cơ chế idempotent để nạp sẵn dữ liệu mẫu.

Địa chỉ truy cập sau khi các container ở trạng thái `healthy`:

* Frontend React Web & Admin UI: `http://localhost:3000`
* Swagger UI tích hợp trong Flask backend: `http://localhost:5000/docs`
* Swagger UI container độc lập: `http://localhost:8080`
* REST API v1 Base URL: `http://localhost:5000/api/v1`
* REST API v2 Preview URL: `http://localhost:5000/api/v2`

## Tài khoản và dữ liệu mẫu sau khi seed

Script `backend/scripts/seed.py` nạp sẵn 3 tài khoản, 8 thể loại và 12 bộ phim:

| Vai trò  | Email                       | Mật khẩu        | Mục đích sử dụng                                                                            |
| --------- | --------------------------- | ----------------- | ------------------------------------------------------------------------------------------------ |
| `admin` | `admin@mnp.local`         | `AdminDemo123!` | Quản trị danh mục phim, tạo thể loại, chuyển trạng thái `hidden` tại `/admin`.     |
| `user`  | `minh.nguyen@example.com` | `UserDemo123!`  | Kiểm thử luồng người dùng có lịch sử tương tác, đánh giá, gợi ý cá nhân hóa. |
| `user`  | `lan.tran@example.com`    | `UserDemo123!`  | Kiểm thử cô lập dữ liệu cá nhân chống IDOR giữa hai tài khoản khác nhau.            |

Trong 12 phim mẫu có 3 phim công khai gắn tệp video mẫu `.mp4` phục vụ phát trực tuyến HTTP `206` gồm `Sintel`, `Big Buck Bunny`, `Tears of Steel`, 7 phim công khai chỉ có metadata và 2 phim ở trạng thái `hidden` để kiểm chứng cơ chế trả `404` với người dùng thường.

## Vận hành database, reset sạch và kiểm thử

### Chạy Alembic migration và seed thủ công trong container

```sh
docker compose exec backend alembic upgrade head
docker compose exec backend python /app/backend/scripts/seed.py
```

### Quy trình reset sạch và khôi phục dữ liệu mẫu

Dùng khi cần xóa toàn bộ dữ liệu thay đổi trong quá trình kiểm thử và đưa hệ thống về trạng thái sạch ban đầu:

```sh
docker compose down -v
docker compose up -d --build
```

### Kiểm tra nhanh bằng cURL

Kiểm tra kết nối PostgreSQL thật và trạng thái dịch vụ:

```sh
curl -i http://localhost:5000/api/v1/health
```

Kiểm tra phát video mẫu chuẩn HTTP Byte-Range `206 Partial Content`:

```sh
curl -i -H "Range: bytes=0-1023" http://localhost:5000/media/sintel-sample.mp4
```

### Chạy automated tests

Chạy toàn bộ bộ kiểm thử `pytest` kèm báo cáo coverage:

```sh
docker compose run --rm --no-deps -v "$PWD/tests:/app/tests:ro" backend python -m pytest -v --cov=app --cov-report=term-missing /app/tests/pytest
```

Chạy kiểm thử tích hợp Postman / Newman 23 requests trên Docker PostgreSQL 15 thật:

```sh
npx --yes newman run tests/postman/mnp-week13-qa.postman_collection.json \
  -e tests/postman/mnp-local.postman_environment.json \
  --reporters cli
```

## Phương án chạy dự phòng offline

Khi không dùng Docker, chạy trực tiếp Flask backend bằng SQLite cục bộ và Frontend qua Vite. Xem chi tiết tại [`docs/demo/demo-script-w14.md`](docs/demo/demo-script-w14.md).

```sh
# Terminal 1: Backend Flask với SQLite
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
export DATABASE_URL="sqlite:///mnp_offline.db"
alembic upgrade head
python scripts/seed.py
python run.py
```

```sh
# Terminal 2: Frontend React Vite
cd frontend
npm install
npm run dev
```

## Tài liệu tham khảo nội bộ

* Kịch bản demo bảo vệ Giai đoạn 2 Tuần 15: [`docs/demo/demo-script-w15.md`](docs/demo/demo-script-w15.md)
* Kịch bản demo chính và dự phòng Tuần 14: [`docs/demo/demo-script-w14.md`](docs/demo/demo-script-w14.md)
* Lịch sử thay đổi dự án: [`CHANGELOG.md`](CHANGELOG.md)
* Báo cáo cuối kỳ và tiến độ Tuần 15: [`docs/progress-week15.md`](docs/progress-week15.md)
* Đánh giá bảo mật 4 lớp Tuần 15: [`docs/security/w15-security-review.md`](docs/security/w15-security-review.md)
* Bằng chứng hiệu năng và tối ưu TF-IDF Cache: [`docs/evidence/w15-performance-evidence.md`](docs/evidence/w15-performance-evidence.md)
* Báo cáo kiểm thử tổng hợp Tuần 15: [`docs/evidence/w15-test-report.md`](docs/evidence/w15-test-report.md)
* Kế hoạch quản lý vòng đời API và migration v1 sang v2: [`docs/lifecycle/api-lifecycle-and-migration.md`](docs/lifecycle/api-lifecycle-and-migration.md)
* Hướng dẫn Developer Experience và Quickstart: [`docs/api/developer-experience-guide.md`](docs/api/developer-experience-guide.md)
* Đặc tả OpenAPI v2 Preview: [`openapi/openapi-v2-preview.yaml`](openapi/openapi-v2-preview.yaml)
* Phân tích API Design Patterns và Trade-offs: [`docs/design/api-patterns-and-tradeoffs.md`](docs/design/api-patterns-and-tradeoffs.md)
* Kiến trúc hệ thống và phân tầng nội bộ: [`docs/design/architecture.md`](docs/design/architecture.md)
* Thiết kế dữ liệu và tách Resource Model khỏi DB Schema: [`docs/design/resource-vs-db.md`](docs/design/resource-vs-db.md)
* Quy ước REST API và chuẩn lỗi RFC 7807: [`docs/api/api-conventions.md`](docs/api/api-conventions.md)
* Cấu hình Prism Mock Server Tuần 12: [`mock/README.md`](mock/README.md)
