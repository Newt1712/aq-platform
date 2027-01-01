# Kịch bản demo: nền tảng Lambda và khả năng chịu lỗi (khoảng 15 phút)

> ⚠️ **Chưa tổng duyệt.** Lệnh lấy từ `platform/scenarios/` và [`platform_runbook.md`](platform_runbook.md). Số đo lấy từ `reports/platform/` (5–9/12), trước khi view đổi (V9, V10 ngày 23/12; V11 ngày 29/12) và thêm 4 nước vào landing (28/12). Phải triển khai code mới nhất lên VPS (lưu log trước, xem mục "Tra lỗi" của runbook) rồi chạy thử trước buổi demo.

## 1. Vai trò và màn hình

| Ai | Làm gì | Cần |
|---|---|---|
| Người trình bày | nói, thao tác dashboard ở máy mình | `http://localhost:8501` (nối tới VPS) |
| Người vận hành | chạy lệnh trên VPS, chiếu terminal và log trên Dozzle | SSH **quản trị** (key nhóm chỉ mở cổng dữ liệu), hai cửa sổ **A** (chạy) và **B** (quan sát), đứng ở thư mục `aq-platform` |

Dashboard trên VPS (chỉ dùng ở bước 5) và log (Dozzle): `ssh -L 8502:localhost:8501 -L 8889:127.0.0.1:8888 <user>@<máy-chủ>` (hoặc `platform\vps_view.ps1`), rồi mở `http://localhost:8502` và `http://localhost:8889`.

## 2. Hai điều không được làm

- **Không chạy `docker compose ... down -v` trên VPS** (mục 6 của runbook): xóa dữ liệu Kafka, Redis, checkpoint và trạng thái poller.
- **Không chạy hai thử nghiệm cùng lúc.** S3 và S5 dùng chung topic `openaq.replay`; dừng Redis khi S5 đang chạy làm sai kết quả S5.

## 3. Chuẩn bị

**Ít nhất một ngày trước**

1. Chạy thử `s3_broker_loss.py`, `s5_restart.py` và bước mất Redis trên VPS. Ghi lại thời gian chạy.
2. Quay màn hình lần chạy thử, dùng khi demo trục trặc.
3. Nếu S5 không pass hoặc lâu hơn khoảng 6 phút: bước 4 chỉ trình bày kết quả đã đo.

**30 phút trước**

Laptop (mở Docker Desktop trước; `platform/dev/.env` phải có `DEV_SERVER` và `DEV_KEY`, xin người giữ máy chủ):

```powershell
cd aq-platform/platform/dev
docker compose up -d
```

Trang **Now** phải ghi "Live: refreshed … UTC, every minute". Mở lần lượt cả 3 trang để nạp cache (giữ 1 giờ). Không `git pull` sau khi đã tổng duyệt.

VPS:

```bash
docker compose --profile logs up -d --no-deps dozzle   # một lần
docker ps --format 'table {{.Names}}\t{{.Status}}'
```

Phải có: `kafka1`–`kafka3` và `redis` (healthy), `speed`, `poller`, `dashboard`, `views-sync`, `views-gateway`, `redis-dev`, `dozzle`. Mở sẵn trang Now ở cổng 8502 và Dozzle ở cổng 8889.

## 4. Lịch trình

| Phút | Nội dung | Màn hình |
|---|---|---|
| 0–2 | Kiến trúc | sơ đồ trong [`ARCHITECTURE.md`](ARCHITECTURE.md) |
| 2–4:30 | Dữ liệu live | dashboard 8501, trang Now |
| 4:30–7 | Lỗi 1: mất một Kafka broker | terminal A, B |
| 7–12 | Lỗi 2: speed layer sập (xen phần phân tích) | terminal + dashboard 8501 |
| 12–13:30 | Lỗi 3: mất Redis | dashboard 8502 |
| 13:30–15 | Lỗi 4: mất worker Spark, tổng kết | file kết quả |

## 5. Từng bước

### Bước 1. Kiến trúc (2 phút)

Nói: "Batch layer dùng Spark đọc và ghi trên Cloudflare R2. Speed layer đi từ OpenAQ qua Kafka, Spark Streaming vào Redis. Dashboard ghép hai bên: giờ nào mới hơn thì lấy. Phần còn lại của demo là làm hỏng từng thành phần."

### Bước 2. Dữ liệu live (2 phút 30)

- Chỉ dòng "Live: refreshed … every minute" (trang tự làm mới mỗi phút), hai ô "From speed view" và "From batch view", ô giờ mới nhất (UTC, cộng 7 ra giờ Việt Nam).
- Rê chuột vào một chấm trên bản đồ, mở tab **Hanoi alerts**.

Nói: "Poller lấy dữ liệu 15 phút một lần, nguồn OpenAQ trễ một đến vài giờ, nên đây là gần thời gian thực."

### Bước 3. Mất một Kafka broker (2 phút 30)

A (khoảng 1,5 phút):

```bash
python3 platform/scenarios/s3_broker_loss.py
```

Script phát lại một tuần dữ liệu vào Kafka, sau 20 giây dừng broker đang giữ partition 0, cuối cùng bật lại.

B (sau khoảng 40 giây):

```bash
docker ps -a --format '{{.Names}} {{.Status}}' | grep -E 'kafka[123]'
UP=$(docker ps --format '{{.Names}}' | grep -m1 -E 'kafka[123]')   # một broker còn sống
docker exec $UP /opt/kafka/bin/kafka-topics.sh --bootstrap-server kafka1:9092,kafka2:9092,kafka3:9092 --describe --topic openaq.replay
```

Chỉ cho người xem: một broker `Exited`; mọi partition vẫn có `Leader`; `Isr` còn 2.

Kết quả chờ đợi ở A: `"failed": 0`, `in_topic` bằng `delivered`, `"pass": true`.

Nói: "Replication factor 3, min in-sync 2, `acks=all` và producer idempotent: mất một broker thì không mất và không ghi trùng message."

Đã đo (5 lần): mọi partition có leader lại sau 11–32 giây (tính cả thời gian tắt broker), đủ 3 bản sao sau 9–19 giây kể từ khi bật lại.

### Bước 4. Speed layer sập rồi chạy lại (5 phút)

A (khoảng 5 phút), chỉ chạy sau khi S3 đã in kết quả:

```bash
python3 platform/scenarios/s5_restart.py
```

Script chạy một speed instance riêng (không đụng speed live), phát lại một tuần có 2 % bản trùng, `docker kill` instance, 20 giây sau bật lại, rồi so từng giờ-trạm với batch.

B (sau khoảng 1–2 phút):

```bash
docker ps -a --filter name=s5-speed --format '{{.Names}} {{.Status}}'
```

**Trong lúc chờ**, người trình bày đi qua các trang **Overview** (gồm tab Trends) và **Forecast** (đọc bản chép ở máy, không bị thử nghiệm ảnh hưởng).

Kết quả chờ đợi: `"different": 0`, `"only_speed": 0`, `raw_rows` = `raw_positions` = `sent`, `"pass": true`.

Nói: "Job bị giết giữa chừng, chạy tiếp từ checkpoint. Kết quả bằng đúng batch: không mất, không đếm hai lần."

Đã đo (3 lần hợp lệ): 251.843 message, 0 giờ lệch, đuổi kịp sau 21–71 giây kể từ khi replayer gửi xong.

### Bước 5. Mất Redis (1 phút 30)

Chiếu dashboard **8502** (trên VPS). Không dùng 8501: nó đọc bản sao `redis-dev`, có thể vẫn hiện số cũ.

```bash
docker stop aq-platform-redis-1
```

Tải lại trang Now: "Degraded mode: speed view unavailable", "From speed view" bằng 0, bản đồ vẫn hiện số batch.

```bash
docker ps --format '{{.Names}} {{.Status}}' | grep -E 'speed|redis'   # speed vẫn Up
docker start aq-platform-redis-1
```

Tải lại trang: live trở lại.

Trên Dozzle: log `dashboard` có dòng `speed view unavailable`; log `speed` có `SPEED_REDIS_DOWN` nếu có micro-batch cần ghi đúng lúc Redis tắt.

Nói: "Mất kho serving thì dashboard lùi về batch, không báo lỗi trang. Speed layer không chết, chờ Redis rồi ghi tiếp."

Đã đo (S9, 3 lần): speed ghi lại sau 6–8 giây, 2.017/2.017 giờ-trạm bằng batch.

### Bước 6. Mất một worker Spark và tổng kết (1 phút 30)

Không chạy live (khoảng 21 phút). Mở `reports/platform/s4_lose_worker.csv`:

- cụm 2 worker chạy `normalize.py` một tháng, `docker kill` worker 1 khi stage đã xong 117/382 task;
- job vẫn hoàn thành trên worker còn lại: 1.284 giây, so với 730 giây khi không mất;
- checksum cả 4 partition giống lần chạy chuẩn.

Câu kết: "Broker, speed job, Redis, worker: mỗi lỗi đều có cách chịu riêng, và kết quả được kiểm bằng cách so với batch hoặc đếm lại."

## 6. Khi trục trặc

Script bị ngắt giữa chừng thì broker hoặc Redis có thể vẫn đang tắt:

```bash
docker start aq-platform-kafka1-1 aq-platform-kafka2-1 aq-platform-kafka3-1 aq-platform-redis-1
docker ps -a --filter name=s5-speed --format '{{.Names}}'   # container thử còn sót
docker rm -f <tên s5-speed-...>                            # chỉ xóa đúng tên vừa liệt kê
```

| Sự cố | Cách xử lý |
|---|---|
| Không SSH được vào VPS | chiếu video tổng duyệt và các file CSV |
| Laptop mất mạng, phải bật lại dashboard | `docker compose up -d --no-deps views dashboard` (chỉ có batch, không có live) |
| Không mở được dashboard 8502 | người vận hành chiếu màn hình của họ. Cách thay thế là `docker compose stop tunnel` ở laptop, nhưng phải nói rõ đây chỉ giả lập mất kết nối, không phải Redis hỏng |
| S3 hoặc S5 không pass | nói đúng như vậy, mở kết quả đã đo |

## 7. Câu hỏi có thể gặp: trả lời đúng giới hạn

- **Có mất máy thật không?** Không. Broker và worker là container trên một máy, đây là mô phỏng mất node. VPS chết thì phần live dừng.
- **Redis có dự phòng không?** Chỉ một instance. Thiết kế là suy giảm có kiểm soát, không phải sẵn sàng cao.
- **Speed có luôn khớp batch không?** Không. Đo S7: 10 % bản ghi đến muộn làm 1,8 % giờ sai ở speed, toàn bộ do đến sau watermark. Batch tính lại, đó là lý do dùng Lambda.
- **Mô hình dự báo tốt đến đâu?** F1 0,804 so với 0,799 của "mai giống hôm nay"; ở Lào và Việt Nam còn thấp hơn một chút.
