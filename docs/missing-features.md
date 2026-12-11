# Các chức năng còn thiếu và trạng thái

> **Cập nhật trạng thái:** bảng audit bên dưới là snapshot lịch sử trước khi
> xây SecureTransfer app. Dùng bảng hiện hành sau đây để theo dõi phần còn thiếu;
> test/build có bằng chứng được cập nhật trong [test-report.md](test-report.md).

## Trạng thái hiện tại

| Chức năng | Trạng thái | Còn cần làm |
|---|---|---|
| Live SSH connection/host-key verification | PARTIAL | Chạy với IP, account, key và `known_hosts` thật của Ubuntu VM. |
| SSH terminal allow-list | PARTIAL | Xác minh từng lệnh trên đúng distro/privilege; không hỗ trợ arbitrary shell. |
| Dashboard CPU/RAM/Disk/Uptime/SSH | PARTIAL | Đối chiếu kết quả API với Server và kiểm tra polling trên UTM. |
| SCP upload/download | PARTIAL | Chạy kiểm thử OpenSSH `scp` hai chiều, progress, SHA-256 và overwrite rejection trên VM. |
| SFTP listing/mutation/upload/download | PARTIAL | Xác minh account, chroot, permissions, symlink/traversal policy và hash trên VM. |
| Admin/SFTP API roles | PARTIAL | Unit/API access tests có; cần xác nhận credential tách biệt và quyền Linux tối thiểu trong lab. |
| Security Center (sshd/UFW/Fail2ban/chroot) | PARTIAL | Đọc live state; cần cài/configure trên Ubuntu và xác nhận `sshd -T -C` đúng account. |
| Audit search/filter/CSV | PARTIAL | Unit test có; cần nghiệm thu hành vi/UI và quyền truy cập trên triển khai thật. |
| Settings/reconnect/offline errors | PARTIAL | Frontend build/test và end-to-end qua host-key failure/recovery còn cần làm. |
| SSH hardening, SFTP provisioning, UFW, Fail2ban scripts | PARTIAL | Có script backup/validation/rollback; chưa chạy trên VM; rollback UFW cần được kiểm tra ngoài băng. |
| Local automated tests/frontend build | PARTIAL | Pytest 20 passed, 6 skipped; frontend build passed. Chưa phải CI/VM acceptance. |
| SSH/SCP/SFTP integration suite | MISSING (evidence) | Test đã viết nhưng chưa chạy với Ubuntu Server được cấu hình và xác minh. |
| GitHub Actions | PARTIAL | Workflow đã thêm; cần quan sát CI run thực tế trên GitHub sau push/PR. |
| Cài đặt/chạy app | PARTIAL | Script đã có; cần kiểm tra trên máy triển khai sạch và làm theo `.env` thật. |
| Documentation/demo | PARTIAL | README/architecture/installation/demo cập nhật; cần đồng bộ kết quả VM, test report và screenshot/log sạch secrets. |

## Quy ước trạng thái

- **DONE** — Có triển khai hoàn chỉnh và bằng chứng kiểm thử trong phạm vi
  repository.
- **PARTIAL** — Có một phần tài liệu hoặc chức năng, nhưng còn thiếu hoặc chưa
  được xác minh.
- **MISSING** — Chưa có artifact/triển khai tương ứng.
- **BROKEN** — Artifact có tồn tại nhưng rỗng, sai hoặc không dùng được theo
  mục đích.

## Quy ước/trạng thái tại snapshot lịch sử

Ở snapshot ban đầu, chưa có chức năng hệ thống nào được xếp `DONE`: chưa có
source code hoặc test chạy được. Thông tin “SSH đã kết nối trước đó” do nhóm
cung cấp là trạng thái môi trường, không phải kết quả test của repo.

## Linux, SSH, SCP và SFTP

| Chức năng | Trạng thái | Khoảng trống để hoàn thành |
|---|---|---|
| Phát hiện distro/version | MISSING | Hướng dẫn hiện hardcode Ubuntu 24.04; cần thu thập OS thực tế trên client/server. |
| UTM network và địa chỉ | PARTIAL | Có ví dụ NAT/loopback nhưng không ghi network mode, route/IP hoặc quy trình xác minh guest-to-guest/forwarding. |
| Cài và khởi động SSH server | PARTIAL | `scripts/server/install-ssh.sh` kiểm tra Ubuntu/package, cài nếu thiếu, bật dịch vụ và báo lỗi; chưa được chạy kiểm chứng trên VM Ubuntu thật. |
| Kiểm tra SSH port | PARTIAL | Script đọc port hiệu lực từ `sshd -T` và đối chiếu listener; tài liệu cũ trước đó dùng `grep ':22'`, còn cần xác nhận trên VM thật. |
| SSH host-key verification | MISSING | Không có hướng dẫn lấy fingerprint từ console và so với client. |
| Tạo/cài SSH key | MISSING | Chỉ nêu khuyến nghị, không có thủ tục hoặc test đăng nhập bằng key. |
| Root/password/public-key hardening | PARTIAL | Có script drop-in với backup, `sshd -t`, `sshd -T`, reload và rollback; cần chạy/kiểm chứng trên Ubuntu Server thật và xác nhận key login từ Client. |
| SCP upload/download | MISSING | Không có thao tác hoặc test truyền file. |
| SFTP upload/download/browse | MISSING | Không có hướng dẫn hoặc test SFTP. |
| SHA-256/integrity | MISSING | Không có checksum trước/sau truyền. |
| SFTP-only account | MISSING | Không có user/group hoặc cấu hình `ForceCommand internal-sftp`. |
| SFTP Chroot | MISSING | Không có quyền root-owned chroot, writable subdirectory hay test escape. |
| Firewall rules | MISSING | Không có rule/checklist hoặc bảo vệ chống lockout. |
| Backup/restore cấu hình | MISSING | Không có backup, verify hay phục hồi. |

## Phần mềm, test và vận hành

| Chức năng / artifact | Trạng thái | Khoảng trống để hoàn thành |
|---|---|---|
| README triển khai | PARTIAL | Chỉ có tên và mô tả một dòng. |
| Architecture | BROKEN | `docs/architecture.md` rỗng. |
| Bash scripts | PARTIAL | Có script cài OpenSSH Server và scripts cấu hình/xác minh hardening; client/transfer/automation, backup/restore riêng và automated tests vẫn thiếu. |
| Configurations | MISSING | `configs/` chỉ có `.gitkeep`; không có config mẫu. |
| Source code | MISSING | `source-code/` rỗng; không có backend/frontend. |
| API/backend | MISSING | Không có endpoint, xác thực, tích hợp SSH hoặc dependency manifest. |
| Database/schema/migrations | MISSING | Không có. |
| Frontend/dashboard | MISSING | Không có. |
| Security audit/score | MISSING | Không có kiểm tra hoặc tiêu chí score giải thích được. |
| Logs/monitoring | MISSING | Không lấy journal, metrics hoặc session events. |
| Automated tests | MISSING | `tests/` chỉ có `.gitkeep`; không có pytest, shell tests hoặc integration tests. |
| Demo/test evidence | MISSING | Không có file trong `demo/`, `reports/` hoặc `slides/`. |
| Ignore rules/secrets handling | PARTIAL | Tài liệu nói không commit secrets, nhưng chưa có `.gitignore` hoặc secrets workflow. |
| CI/lint/security checks | MISSING | Không có workflow hoặc cấu hình lint/test. |
| Team PR workflow | MISSING | Chưa có đóng góp/team guide hay rule được ghi trong repo. |

## Tài liệu cần chỉnh sau khi có dữ liệu lab

1. Xác nhận OS thật thay cho giả định Ubuntu 24.04 hoặc ghi rõ phạm vi hỗ trợ.
2. Thay ví dụ `127.0.0.1:2222` bằng hướng dẫn đúng với UTM network mode thực
   tế; giải thích khi nào cần port forwarding.
3. Xác định service unit (`ssh`/`sshd`) và port thực tế, không mặc định.
4. Sửa kiểm tra port để khớp chính xác listener.
5. Thêm SSH host-key fingerprint, key login và an toàn rollback.
6. Ghi rõ expected output và tiêu chí PASS/FAIL cho SCP, SFTP và checksum.

## File tồn tại nhưng không phải tính năng

- `configs/.gitkeep`, `demo/.gitkeep`, `scripts/.gitkeep`, `slides/.gitkeep`,
  `tests/.gitkeep`: placeholder rỗng.
- `docs/architecture.md`: file rỗng, do đó `BROKEN`.
- `docker/`, `reports/`, `source-code/`: thư mục rỗng, không được Git theo dõi.
- `.DS_Store`: file macOS untracked; không phải project feature.

Không phát hiện file nội dung trùng lặp; các `.gitkeep` trùng hash vì cùng là
file placeholder 0 byte.

## Danh sách công việc ưu tiên

1. **P0 — Khảo sát VM:** thu thập distro, hostname, IP, route, UTM mode,
   username, SSH unit/port; giữ kín secrets.
2. **P0 — Xác minh SSH an toàn:** kiểm tra host-key fingerprint và SSH key
   login; chưa tắt password nếu chưa kiểm tra key và recovery.
3. **P1 — SCP/SFTP:** upload/download hai chiều, quyền file và checksum SHA-256
   trên VM thật.
4. **P1 — Sửa tài liệu nền:** kiến trúc, cài đặt theo môi trường đã quan sát,
   troubleshooting và kịch bản demo.
5. **P1 — Repo hygiene:** thêm ignore rules và quy trình branch/PR; không đưa
   `.DS_Store`, private key hoặc secrets vào Git.
6. **P2 — Automation/tests:** viết các script an toàn, idempotent và tests cho
   hành vi đã chốt.
7. **P3 — Ứng dụng quản trị:** chỉ sau khi các luồng Linux ổn định mới quyết
   định có cần API/UI/database hay không.

## Rủi ro kỹ thuật

- NAT loopback và địa chỉ VM có thể bị nhầm, dẫn tới kết nối tới host thay vì
  server.
- Cổng kiểm tra sai có thể tạo cảm giác dịch vụ đang nghe cổng 22 dù thực tế
  chỉ listener khác (ví dụ 2222) được match.
- Hardening hoặc firewall thay đổi thiếu backup/recovery có thể khóa nhóm khỏi
  máy chủ.
- Chấp nhận host key không xác minh làm suy yếu xác thực danh tính server.
- Chưa có ignore rules làm tăng nguy cơ commit secrets/file local.
- Thiếu tests và bằng chứng khiến trạng thái hoàn thành không thể tái lập.
- Phạm vi dashboard/API lớn hơn nhiều so với nền tảng hiện có; triển khai UI
  trước SSH/SCP/SFTP thật sẽ dễ tạo chức năng giả.
