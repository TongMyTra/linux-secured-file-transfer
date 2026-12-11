# Lộ trình triển khai đề xuất

> **Cập nhật:** repository đã có SecureTransfer React/FastAPI implementation,
> scripts, CI và tests; bảng dưới đây là lộ trình ban đầu. Phần chưa hoàn thành
> quan trọng nhất là chạy integration suite và nghiệm thu UFW/Fail2ban/SSH
> chroot trên Ubuntu UTM thật. Xem [missing-features.md](missing-features.md)
> và [test-report.md](test-report.md) để biết trạng thái mới nhất.

Lộ trình này căn cứ vào trạng thái repository tại thời điểm audit: hiện chỉ có
hướng dẫn cài SSH ban đầu, chưa có mã chức năng hoặc test. Không coi một giai
đoạn là hoàn tất nếu chưa có kết quả tái lập được trên lab UTM.

## Nguyên tắc triển khai

- Bắt đầu từ Linux/OpenSSH thực tế; không dựng UI giả trước khi thao tác nền
  tảng chạy được.
- Không giả định distro, IP, username, port hay network mode.
- Từng thay đổi cấu hình phải có backup, validation và cách phục hồi.
- Bảo vệ private key, mật khẩu và token; không commit secrets.
- Mỗi hạng mục cần có tiêu chí nghiệm thu và bằng chứng chạy thật.
- Làm trên branch feature, mở PR vào `develop`; không phát triển trực tiếp trên
  `main`.

## Các giai đoạn

| Giai đoạn | Phạm vi | Tiêu chí hoàn thành |
|---|---|---|
| 0. Chốt môi trường và repo | Kiểm kê OS/version, IP, route, UTM networking, username, SSH service/port; quy định Git và secrets. | Bảng môi trường đã ghi, kết nối route được giải thích, host-key fingerprint lấy qua kênh tin cậy; không lộ secrets. |
| 1. Linux/OpenSSH lab | Cài/kiểm tra OpenSSH theo distro; xác thực SSH key; cấu hình SSH an toàn có backup và rollback; kiểm thử trên client thật. | SSH key login ổn định; cấu hình hợp lệ; test root/password policy theo mục tiêu; có console recovery và bằng chứng. |
| 2. SCP/SFTP và integrity | Thử upload/download hai chiều, kiểm tra quyền file, SHA-256; ghi lại lỗi/expected output. | SCP và SFTP hoạt động với user được phép; checksum khớp; quyền truy cập không bị bypass; kịch bản demo lặp lại được. |
| 3. SFTP-only và Chroot (nếu thuộc phạm vi) | Dedicated group/user, `internal-sftp`, chroot ownership/mode đúng, thư mục upload riêng. | User không có shell tương tác; không thoát chroot; upload chỉ vào thư mục được cấp quyền; cấu hình đã kiểm thử trên lab. |
| 4. Automation và baseline tests | Script nhỏ, idempotent cho kiểm tra môi trường, backup, SSH validation, transfer/integrity; ShellCheck và test phù hợp. | Script kiểm tra tham số/quyền/dependency, không ghi secrets, không chỉnh firewall/SSH nguy hiểm không xác nhận; test pass. |
| 5. Kiến trúc ứng dụng (chỉ khi cần) | Quyết định có thực sự cần API/UI; xác định nơi chạy, threat model, xác thực, quyền Linux tối thiểu và thao tác allowlist. | API contract và boundary được review; không có arbitrary shell execution; yêu cầu vận hành/khôi phục rõ ràng. |
| 6. Backend (nếu được duyệt) | Tích hợp SSH/SFTP an toàn với host-key verification, timeout, input validation, audit log. | API trả dữ liệu thật từ server; auth/access kiểm thử; thao tác destructive được bảo vệ; test unit + integration có môi trường lab. |
| 7. Persistence/UI (nếu được duyệt) | Chỉ thêm database/frontend sau khi API có chức năng ổn định. | UI không có control giả; schema, migration, auth/session, backup/restore và lỗi API được kiểm thử. |
| 8. Tích hợp và demo | Kịch bản đầu-cuối trên hai VM; hướng dẫn cài, troubleshooting, screenshots/log đã làm sạch. | Thành viên khác tái lập được; acceptance checklist có kết quả; PRs reviewed và bản demo khớp code. |

## Phân chia nhóm đề xuất

- **Trưởng nhóm:** môi trường/kiến trúc, bảo mật SSH, review PR và tích hợp.
- **Thành viên 2:** SCP/SFTP demo, file permissions và integrity checks.
- **Thành viên 3:** automation, backup/restore và (nếu được duyệt) SFTP chroot.
- **Thành viên 4:** test cases, log/audit evidence và demo materials.

Chia module sau khi thống nhất hostname/address format, tài liệu, acceptance
criteria và luồng PR; tránh nhiều người sửa đồng thời cùng một cấu hình SSH.

## Gate chuyển giai đoạn

Không bắt đầu phần backend/UI chỉ vì repo có cấu trúc thư mục. Trước khi qua
giai đoạn ứng dụng, cần có:

1. Kết quả SSH key, SCP, SFTP và SHA-256 thực tế.
2. IP/port/network mode được xác định và có thể truy cập an toàn.
3. Host-key verification hoạt động; không dùng `StrictHostKeyChecking=no`.
4. Quy trình rollback cấu hình SSH và cách phục hồi ngoài băng (UTM console).
5. Quyết định bằng văn bản về phạm vi API/UI và quyền tối thiểu của tài khoản
   Linux được API sử dụng.

## Cách theo dõi

Mỗi giai đoạn nên được chia thành issue/PR nhỏ theo deliverable. PR cần nêu:

- Mục tiêu và file ảnh hưởng.
- Lệnh chạy/test và kết quả thật.
- Cách rollback nếu thay đổi hệ thống.
- Bất kỳ giới hạn hoặc bước nào chưa kiểm chứng.

Không đánh dấu `DONE` chỉ dựa trên tài liệu hoặc mock test khi yêu cầu là kết
nối tới Linux thật.
