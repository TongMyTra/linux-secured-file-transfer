# SecureTransfer — demo 5 phút

Chuẩn bị: chạy `scripts/server/install-ssh.sh`, xác minh host key, tạo ED25519,
chạy `scripts/server/provision-users.sh tongmytra-server employee`, rồi cấu hình `.env`.
Không tắt password authentication trước khi mở SSH key session mới thành công.

| Thời gian | Thao tác | Bằng chứng |
|---|---|---|
| 0:00–0:40 | Dashboard | CPU/RAM/Disk/uptime và `systemctl` đọc live từ server. |
| 0:40–1:30 | Terminal: `whoami`, `hostname`, `uptime` | Allow-list và host-key verification. |
| 1:30–2:20 | SCP file mẫu | SHA-256 trước/sau; chỉ PASS khi hash khớp. |
| 2:20–3:20 | SFTP Manager | Browse/upload/rename/mkdir/delete; employee không có shell. |
| 3:20–4:20 | Security Center | `sshd -T`, `sshd -t`, UFW, Fail2ban từ host thật. |
| 4:20–5:00 | Audit + negative test | SSH shell employee bị từ chối; traversal bị từ chối; log đối chiếu. |

## SCP và SFTP

SCP truyền thống dùng giao thức SCP/remote shell. Từ OpenSSH 9.0, `scp` mặc
định dùng SFTP ở phía dưới; dùng `scp -O` để ép legacy SCP. SecureTransfer
dùng Paramiko SFTP cho manager/API; script demo dùng OpenSSH `scp` và ghi rõ
protocol này.

Không đổi sang mock data khi demo lỗi: kiểm tra `known_hosts`, route VM,
`systemctl status ssh`, `ss -tlnp`, và dùng UTM console để rollback hardening.
