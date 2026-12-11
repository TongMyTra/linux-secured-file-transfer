# SecureTransfer — demo 5 phút

## Chuẩn bị trước buổi demo

1. Trên Ubuntu Server, cài OpenSSH, tạo/xác minh ED25519 login và provision
   tài khoản SFTP-only theo [installation-guide.md](../docs/installation-guide.md).
2. Xác minh `known_hosts` qua fingerprint đáng tin cậy; không tắt password
   authentication trước khi mở SSH key session mới thành công.
3. Cấu hình `.env` với SSH target, verified key path, SFTP username và hai API
   token khác nhau; cấu hình frontend `.env.local`.
4. Chạy backend và frontend bằng các script khởi chạy. Kiểm tra API connection
   báo online và host-key fingerprint trước khi bắt đầu.
5. Chuẩn bị một file kiểm thử không chứa dữ liệu nhạy cảm, và ghi SHA-256 gốc.

Không có kết nối tới Ubuntu thì dừng tại lỗi/offline và báo rõ blocker. Không
thay bằng ảnh, mock data hoặc kết quả test giả.

| Thời gian | Thao tác | Bằng chứng |
|---|---|---|
| 0:00–0:40 | Dashboard | CPU/RAM/Disk/uptime và `systemctl` đọc live từ server. |
| 0:00–0:40 | Dashboard | CPU/RAM/Disk/uptime và SSH state lấy trực tiếp từ server; chỉ trình bày số liệu có nguồn. |
| 0:40–1:20 | Terminal: `whoami`, `hostname`, `uptime` | Allow-list read-only và host-key verification. |
| 1:20–2:10 | SCP file mẫu | Tốc độ/progress và SHA-256 trên hai đầu; chỉ PASS khi hash khớp. |
| 2:10–3:10 | SFTP Manager | Browse/upload/rename/mkdir/delete trong home/chroot; user không có shell. |
| 3:10–4:10 | Security Center | `sshd -T`, SSH service, UFW, Fail2ban và chroot từ host thật. |
| 4:10–5:00 | Audit + negative test | Admin/SFTP role boundary; traversal/overwrite bị từ chối; đối chiếu audit event. |

Ghi ngày giờ, hostname, client account và kết quả thật cho từng bước. Nếu thao
tác bị lỗi, ghi lỗi và trạng thái `FAIL/BLOCKED`; không tuyên bố test pass.
Không demo lệnh xóa trên dữ liệu thật.

## SCP và SFTP

SCP truyền thống dùng giao thức SCP/remote shell. Từ OpenSSH 9.0, `scp` mặc
định dùng SFTP ở phía dưới; dùng `scp -O` để ép legacy SCP. SecureTransfer
dùng Paramiko SFTP cho manager/API; script demo dùng OpenSSH `scp` và ghi rõ
protocol này.

Không đổi sang mock data khi demo lỗi: kiểm tra `known_hosts`, route VM,
`systemctl status ssh`, `ss -tlnp`, và dùng UTM console để rollback hardening.
