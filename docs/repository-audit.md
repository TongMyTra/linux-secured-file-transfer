# Báo cáo kiểm toán repository (snapshot lịch sử)

**Ngày kiểm tra:** 2026-11-12
**Repository:** `TongMyTra/linux-secured-file-transfer`
**Phạm vi snapshot:** trạng thái Git và nội dung repository trước khi thêm ứng dụng
SecureTransfer; không thay đổi hay kiểm thử VM.

> Báo cáo dưới đây giữ lại kết quả baseline ban đầu để làm lịch sử, không mô tả
> working tree hiện tại. Repository hiện đã có React/Vite, FastAPI, SQLite
> audit, scripts hardening/provision/firewall, tests và CI. Trạng thái kiểm thử
> mới nhất được ghi tại [test-report.md](test-report.md); các luồng tích hợp
> vẫn cần chạy trên Ubuntu VM thật.

## Trạng thái hiện tại (sau baseline)

| Nhóm | Trạng thái hiện tại | Bằng chứng/giới hạn |
|---|---|---|
| Backend FastAPI | PARTIAL | SSH-backed APIs và role tokens đã có; mới xác minh bằng unit/API tests, chưa kết nối VM trong phiên làm việc này. |
| React UI | PARTIAL | Dashboard, allow-listed terminal, SCP/SFTP, Security, Audit, Settings; Vite production build đã pass locally. |
| SCP/SFTP | PARTIAL | OpenSSH SCP + Paramiko SFTP, progress/hash/path checks; 6 VM integration checks vẫn bị skip/chưa chạy với VM. |
| Hardening/chroot/UFW/Fail2ban | PARTIAL | Scripts có backup/validation/rollback; phải chạy và kiểm tra trên Ubuntu/UTM, không được xem là đã áp dụng. |
| CI/tests | PARTIAL | Local: 20 passed, 6 skipped; frontend build passed. Workflow được thêm nhưng GitHub run chưa quan sát. |

## Baseline snapshot trước khi triển khai (lịch sử)

## Tóm tắt điều hành

Tại thời điểm snapshot, repository là một khung tài liệu ban đầu, chưa phải
hệ thống truyền tệp hay quản trị dịch vụ Linux. Chỉ có một hướng dẫn cài OpenSSH ngắn; không có
script, mã nguồn, cấu hình triển khai hoặc test thực thi. `docs/architecture.md`
đang rỗng. Hướng dẫn hiện tại giả định Ubuntu 24.04, systemd và một cấu hình
NAT/port-forward cụ thể, nên chưa đủ để làm hướng dẫn tái lập trên môi trường
UTM thực tế.

Theo thông tin nhóm đã cung cấp tại thời điểm đó, SSH client → server từng kết
nối được. Snapshot này không kết nối VM để xác minh lại; tại thời điểm snapshot,
repo chưa có test hoặc bằng chứng kiểm thử SCP/SFTP.

## Trạng thái Git và inventory

| Hạng mục | Kết quả |
|---|---|
| Branch hiện tại | `develop` |
| Trạng thái branch | `develop` cùng commit với `origin/develop`; remote `main` cũng trỏ cùng commit |
| Commit gần nhất | `eef1fd53a22a781bb5fe15f213e08163e49e8a1b` — `docs: add initial SSH server setup guide` |
| Commit trước đó | `2a40556d7486179b344cd7d653fb8756c8ef7b1c` — `Initial commit` |
| Working tree | Không có thay đổi tracked; có `.DS_Store` untracked |
| Remote `origin` | `https://github.com/TongMyTra/linux-secured-file-transfer.git` |
| File tracked | 8 file: 3 Markdown và 5 placeholder `.gitkeep` |
| Script / source / test thực thi | Không có file `.sh`, `.py` hoặc test code |
| Cấu hình có nội dung | Không có |

Các thư mục `docker/`, `reports/`, và `source-code/` tồn tại trong working
copy nhưng rỗng và không được Git theo dõi. `configs/`, `demo/`, `scripts/`,
`slides/`, `tests/` chỉ có `.gitkeep`.

## Trạng thái chức năng

`DONE` nghĩa là có triển khai hoặc hướng dẫn hoàn chỉnh, có thể kiểm chứng từ
repository. `PARTIAL` nghĩa là có một phần mô tả/chức năng nhưng chưa đầy đủ
hoặc chưa xác minh. `MISSING` nghĩa là không có triển khai. `BROKEN` nghĩa là
artifact có tồn tại nhưng rỗng, sai, hoặc không thể đáp ứng mục đích hiện tại.

| Chức năng / artifact | Trạng thái | Bằng chứng và nhận xét |
|---|---|---|
| README và mô tả phạm vi | PARTIAL | `README.md` chỉ có tên repo và một dòng mô tả; không có cách cài, chạy hoặc demo. |
| Kiến trúc hệ thống | BROKEN | `docs/architecture.md` là file rỗng. |
| Hướng dẫn cài SSH | PARTIAL | Có lệnh cài và bật SSH cho Ubuntu/systemd; không xác định đúng distro/mạng VM thực tế. |
| SSH connectivity | PARTIAL | Người dùng từng báo kết nối hoạt động; không có cấu hình, bằng chứng hoặc test trong repo để xác nhận. |
| SSH key authentication | PARTIAL | Chỉ có lưu ý chung; thiếu quy trình tạo key, cài public key, xác minh host key và kiểm thử. |
| SSH hardening | PARTIAL | Có nhắc root/password authentication; không có cấu hình hay quy trình rollback. |
| SCP upload/download | MISSING | Không có lệnh demo, script, source hay test SCP trong repository. |
| SFTP browse/put/get | MISSING | Không có hướng dẫn hoặc mã SFTP. |
| SFTP-only user / Chroot | MISSING | Không có cấu hình hoặc quy trình. |
| Firewall | MISSING | Không có cấu hình hoặc kiểm tra firewall. |
| Bash automation | MISSING | `scripts/` chỉ chứa `.gitkeep`. |
| Backend/API | MISSING | Không có mã backend hoặc dependency manifest. |
| Frontend/dashboard | MISSING | Không có ứng dụng frontend. |
| Database | MISSING | Không có schema hoặc migration. |
| Security audit | MISSING | Không có kiểm tra bảo mật tự động hoặc tiêu chí đánh giá. |
| Monitoring/logs | MISSING | Không có tích hợp metrics/journal. |
| Kiểm thử | MISSING | `tests/` chỉ chứa `.gitkeep`; không có automated test. |
| Backup/restore | MISSING | Không có script hoặc hướng dẫn. |
| Integrity/hash | MISSING | Không có checksum demo hoặc xác minh file sau truyền. |
| Tài liệu demo/slide | MISSING | `demo/` và `slides/` chỉ có placeholder. |
| Quản lý secrets | PARTIAL | Hướng dẫn nhắc không commit private key/mật khẩu, nhưng chưa có `.gitignore` hoặc quy trình secrets. |

## Đánh giá cấu trúc và trùng lặp

- Không phát hiện file nội dung bị trùng lặp.
- Các file `.gitkeep` đều rỗng và có cùng hash; đây là placeholder có chủ đích,
  không phải nội dung trùng lặp cần xóa.
- `.DS_Store` là file macOS chưa được theo dõi. Chưa có `.gitignore` để tránh
  các file hệ điều hành hoặc secret bị thêm nhầm.
- `docker/`, `reports/`, `source-code/` hiện rỗng và không xuất hiện trong
  `git status` vì Git không lưu directory rỗng.
- Không có build/test command hoặc manifest để chạy kiểm tra dự án.

## Vấn đề tài liệu và cấu hình

1. `docs/installation-guide.md` cố định Ubuntu Server 24.04 và `apt`, trong
   khi distro/version thật của VM chưa được chứng minh trong repo.
2. Tài liệu giả định unit `ssh` và systemd; distro khác có thể dùng `sshd`
   hoặc init/service manager khác.
3. `grep ':22'` có thể khớp cả cổng như `2222`, nên không phải phép xác nhận
   chính xác rằng chỉ cổng 22 đang lắng nghe.
4. Ví dụ PowerShell kiểm tra `127.0.0.1:2222` chỉ đúng nếu host/UTM đã cấu hình
   port forwarding tương ứng. Tài liệu không hướng dẫn tạo hoặc xác minh mapping.
5. Hướng dẫn không ghi địa chỉ VM, username hay network mode thực tế; đây là
   điều đúng để tránh bịa thông tin, nhưng cần bổ sung sau khi đo trên lab.
6. Ghi chú bảo mật chưa chỉ dẫn xác minh host-key fingerprint, thiết lập
   public key, backup cấu hình, `sshd -t`, hoặc cách khôi phục khi mất SSH.

## Rủi ro kỹ thuật

- **Cấu hình sai máy/cổng:** loopback trên host không tự động là địa chỉ VM;
  kết nối có thể thất bại nếu NAT forwarding hoặc mạng guest-to-guest chưa cấu
  hình.
- **Khóa truy cập từ xa:** thay đổi cấu hình SSH/password/firewall mà không có
  console recovery và kiểm thử key có thể làm mất quyền quản trị.
- **Rò rỉ thông tin xác thực:** repo chưa có ignore rules; private key, `.env`
  hoặc file local có thể vô tình được thêm vào Git.
- **Tính đúng đắn chưa được chứng minh:** không có test, demo, log hoặc checksum
  artifact để chứng minh SCP/SFTP và bảo mật hoạt động.
- **Scope vượt tiến độ:** đề tài có thể mở rộng tới dashboard/API, nhưng chưa
  có kiến trúc, ranh giới quyền hoặc module Linux tối thiểu làm nền.

## Ưu tiên khuyến nghị

1. Xác nhận distro, hostname, địa chỉ, username, UTM network mode, SSH port và
   service unit trên hai VM; lưu kết quả đã lược bỏ thông tin nhạy cảm.
2. Chốt hướng kết nối giữa VM (guest-to-guest hoặc host forwarding) và kiểm
   chứng host-key fingerprint qua kênh tin cậy.
3. Hoàn thiện quy trình SSH key và rollback an toàn trước khi hardening.
4. Tạo demo SCP/SFTP hai chiều với checksum SHA-256 và ghi kết quả thực tế.
5. Viết kiến trúc và tiêu chí nghiệm thu dựa trên những bước đã chạy thật.
6. Bổ sung `.gitignore`, quy tắc branch/PR và automated checks trước khi thêm
   code.
7. Chỉ sau khi lab CLI ổn định mới quyết định backend/dashboard, database và
   quyền của từng thao tác.

## Giới hạn audit

Đây là audit working copy tại commit được nêu phía trên; không fetch GitHub,
không kết nối hai VM, không chạy lệnh cài đặt và không xác nhận cấu hình mạng
UTM. Mọi kết luận về hoạt động thực tế của VM ngoài repository được ghi rõ là
thông tin nhóm cung cấp, không phải kết quả độc lập đã kiểm chứng.
