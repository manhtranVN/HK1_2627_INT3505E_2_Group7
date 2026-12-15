# Slide 3: Resource Model và ERD

Ghi chú nội dung cho Slide 3 trong deck Design Review (chưa phải bản trình chiếu hoàn chỉnh).

## Nội dung đưa lên slide

- [Resource Model](../design/resource-model.drawio): trang 01 là cây URI, trang 02 là API representations. UUID định danh tài nguyên; URL dùng danh từ số nhiều.
- [ERD](../design/erd.drawio): 8 bảng, 10 FK. PK màu vàng, FK màu xanh, PK/FK màu tím; PK ghép chặn trùng theo cặp ở các bảng nối và bảng tương tác.
- API tách khỏi schema lưu trữ: Movie nhúng `genres[]`, ẩn `password_hash` và `video_path`; nhóm `/me/*` suy ra user từ JWT `sub`.
- `watch_progress` lưu trạng thái xem hiện tại theo cặp user và phim. Lịch sử sự kiện xem là hướng mở rộng, chưa thêm bảng vào ERD 8 bảng.

Bố trí slide: dùng ERD SVG và cây URI SVG; phần giải thích DB/API chỉ giữ một ví dụ `Movie.genres[]`. Mở trang representation khi cần trả lời sâu hơn.

## Ghi chú và Q&A

1. **Vì sao không biến mỗi bảng thành một endpoint?** Consumer làm việc với resource và representation; bảng nối phục vụ lưu trữ và ràng buộc dữ liệu.
2. **Vì sao cần khóa ghép?** Mỗi cặp user/phim chỉ có một favorite, một rating và một trạng thái progress; gọi lại `PUT` không tạo thêm bản ghi.
3. **Vì sao không trả `userId` để client tự gửi?** Chủ sở hữu được xác định từ token; backend vẫn xác minh JWT và quyền sở hữu ở mọi thao tác.

Chi tiết thuộc tính nằm tại [Resource vs DB](../design/resource-vs-db.md). JSON dùng camelCase theo quy ước API; DB dùng snake_case. Các quyết định còn mở nằm trong [tài liệu bàn giao tuần 12](../handoff/qphong-week12.md).
