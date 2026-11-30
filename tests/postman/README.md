# MNP Week 13 — Postman / Newman QA Suite

Bộ kiểm thử HTTP tự động cho backend thật của **Movie Navigator Promax (MNP)** gồm 23 requests chia thành 4 nhóm:

1. **System & Catalog:** `/health`, `/genres`, `/movies?genre=animation`, `/movies/{movieId}/similar`.
2. **Auth, `/me/*` & AI Recommendations E2E:** Đăng ký user mới → kiểm chứng 3 chiến lược gợi ý tuần tự (`popular_fallback` → `genre_fallback` → `content_based`), kiểm chứng idempotency cho `PUT /me/favorites/{movieId}` (`201` → `200` giữ nguyên `createdAt`).
3. **Negative Cases (RFC 7807):** `400` sai UUID, `401` thiếu JWT, `403` user thường gọi API Admin, `404` che phim `hidden`, `409` trùng email, `422` sai `score=4.7` và `limit=99`.
4. **Anti-IDOR Isolation:** Đăng ký User B và xác minh dữ liệu `/me/favorites`, `/me/preferences/genres` tách biệt hoàn toàn với User A.

## Chạy bằng Newman CLI

Đảm bảo backend thật và PostgreSQL đã khởi chạy (`docker compose up -d` hoặc Flask local trên cổng `5000`), sau đó chạy từ thư mục gốc repo:

```bash
npx --yes newman run tests/postman/mnp-week13-qa.postman_collection.json \
  -e tests/postman/mnp-local.postman_environment.json \
  --reporters cli
```

Hoặc import trực tiếp hai tệp `.json` vào ứng dụng Postman Desktop và chọn **Run collection**.
