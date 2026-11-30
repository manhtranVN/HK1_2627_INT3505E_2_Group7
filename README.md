# MNP — Movie Navigator Promax

MNP giúp người xem tìm và lọc phim, lưu phim yêu thích, xem tiếp video mẫu và nhận gợi ý dựa trên sở thích. Quản trị viên dùng chung API để quản lý danh mục phim và thể loại. Xem [Project Brief](docs/project-brief.md) để biết luồng nghiệp vụ trọng tâm và phạm vi MVP.

Hệ thống triển khai hợp đồng **OpenAPI 3.0.3** thành dịch vụ **Flask REST API** dưới `/api/v1` kết nối thật với **PostgreSQL 15**, đóng gói trọn vẹn qua **Docker Compose**, kèm Swagger UI trỏ thẳng vào backend thật và endpoint phát video mẫu hỗ trợ HTTP Byte-Range `206 Partial Content`.

## Cấu trúc repo

| Thư mục / Tệp                            | Nội dung                                                                                                   |
| ------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| [`backend/`](backend/)                     | Mã nguồn Flask 4 lớp, 8 ORM models, Dockerfile, entrypoint và script tải video mẫu.                   |
| [`docker-compose.yml`](docker-compose.yml) | Cấu hình chạy PostgreSQL 15, Flask backend và Swagger UI nối backend thật.                            |
| [`.env.example`](.env.example)             | Mẫu biến môi trường cho Docker và môi trường local.                                                |
| [`openapi/`](openapi/)                     | Hợp đồng API OpenAPI 3.0.3 cho toàn bộ endpoints.                                                      |
| [`static/videos/`](static/videos/)         | Thư mục chứa các tệp video mẫu `.mp4` và thông tin ghi công Blender CC BY 3.0.                   |
| [`tests/`](tests/)                         | Bộ kiểm thử tự động `pytest` cho hệ thống, xác thực, danh mục và media `206`.               |
| [`mock/`](mock/)                           | Docker Compose chạy Swagger UI và Prism Mock Server độc lập từ Tuần 12.                              |
| [`docs/`](docs/)                           | Tài liệu kiến trúc, mô hình dữ liệu, quy ước API, ví dụ phản hồi và bằng chứng kiểm thử. |
| [`old_exercise/`](old_exercise/)           | Bài thực hành các tuần trước.                                                                        |

## Chạy hệ thống bằng Docker

Chạy từ thư mục gốc của repository. Sau khi clone, sao chép tệp mẫu môi trường và khởi động toàn bộ dịch vụ bằng một lệnh:

```sh
git clone https://github.com/manhtranVN/HK1_2627_INT3505E_2_Group7.git
cd HK1_2627_INT3505E_2_Group7
cp .env.example .env
docker compose up -d --build
```

Sau khi các container ở trạng thái `healthy`:

* Swagger UI tích hợp trong Flask: `http://localhost:5000/docs`
* Swagger UI container độc lập trỏ backend thật: `http://localhost:8080`
* API Base URL: `http://localhost:5000/api/v1`

### Kiểm tra nhanh bằng cURL

Kiểm tra trạng thái sống của service và kết nối PostgreSQL thật:

```sh
curl -i http://localhost:5000/api/v1/health
```

Kiểm tra phát video mẫu với HTTP Byte-Range `206 Partial Content`:

```sh
curl -i -H "Range: bytes=0-1023" http://localhost:5000/media/sintel-sample.mp4
```

### Chạy bộ kiểm thử tự động

```sh
docker compose run --rm --no-deps -v "$PWD/tests:/app/tests:ro" backend python -m pytest -v /app/tests/pytest
```

Dừng các dịch vụ Docker:

```sh
docker compose down
```

## Chạy thử bằng Mock Server

Nếu chỉ cần kiểm thử hợp đồng API bằng Prism mà không bật Flask và PostgreSQL, xem hướng dẫn tại [`mock/README.md`](mock/README.md) hoặc chạy:

```sh
docker compose -f mock/docker-compose.mock.yml up -d
```
