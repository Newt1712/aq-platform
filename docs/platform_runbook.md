# Chạy lại nền tảng Lambda từ trạng thái sạch

Hướng dẫn kỹ thuật cho phần nền tảng (`platform/`): dựng stack, chạy các kịch bản, kiểm tra kết quả. Các lệnh chạy từ thư mục gốc của repo. **Trạng thái xác minh của từng bước ghi ở cuối file**; một bước chưa được chạy thử từ trạng thái sạch thì chưa được coi là đã kiểm chứng.

## 0. Điều kiện

| Cần có | Ghi chú |
|---|---|
| Docker Engine + Compose v2 | đã dùng Docker Desktop (Windows) và Docker Engine 29 (Ubuntu 22.04) |
| 8 GB RAM tối thiểu cho stack stream | đo: Kafka 3 broker ≈ 0,3 đến 0,5 GB mỗi broker, speed layer 2,5 đến 3,0 GB, Redis 0,2 GB; job normalize tới 4 GB |
| `.env.r2` | `S3_ENDPOINT`, `S3_REGION`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `LANDING_BUCKET`, `CURATED_BUCKET` (token R2 chỉ trên hai bucket). Không commit, không dán vào log |
| `.env` | `OPENAQ_API_KEY` (cho poller), `FIRMS_MAP_KEY` (cho nạp FIRMS) |
| Dữ liệu đã nằm trên R2 | `aqp-landing` (N1: 505.614 file), `aqp-curated` (curated + views). Nếu chưa có: mục 2 |
| Python 3 trên máy chủ | chạy các script kịch bản (chỉ dùng thư viện chuẩn); `duckdb` cho S15 |

**Quy ước tên:** các script kịch bản gọi container theo tên mặc định `aq-platform-<service>-1`, nên thư mục repo phải tên `aq-platform` (hoặc đặt `COMPOSE_PROJECT_NAME=aq-platform`).

**Trạng thái sạch** nghĩa là: không có container và volume nào của dự án (`docker compose ... down -v`). Dữ liệu trên R2 không thuộc trạng thái này và không bị xóa.

## 1. Dựng image

```bash
docker compose --env-file .env --env-file .env.r2 --profile batch --profile stream --profile dashboard build spark replayer dashboard
docker compose --env-file .env --env-file .env.r2 --profile batch build bulk-ingest   # chỉ khi cần nạp dữ liệu (mục 2)
```

Ba image: `aqp-spark` (batch và speed), `aqp-stream` (replayer, poller), `aqp-dashboard`; `aqp-ingest` cho nạp.

## 2. Dữ liệu (một lần, bỏ qua nếu R2 đã có)

```bash
# landing: OpenAQ N1 -> R2 (dừng và chạy lại được; lần hai tải 0 file)
docker compose --env-file .env.r2 --profile batch run --rm --no-deps bulk-ingest --countries VN,LA,KH,TH --from 2019-01 --to 2026-10
# curated: normalize N1 (~70 phút trên laptop, 32 thread)
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[32,4]" --driver-memory 4g normalize.py --verify
# views
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[32,4]" --driver-memory 4g views.py --verify
# FIRMS (area API, vùng N1 -> landing/firms/area/), cùng image nạp
docker compose --env-file .env --env-file .env.r2 --profile batch run --rm --no-deps --entrypoint python bulk-ingest firms_landing.py [--dry-run]
```

## 3. Bật stack stream

```bash
docker compose --env-file .env --env-file .env.r2 --profile stream up -d kafka1 kafka2 kafka3 redis
docker compose --env-file .env --env-file .env.r2 --profile stream run --rm kafka-init      # tạo 3 topic, RF 3
docker compose --env-file .env --env-file .env.r2 --profile stream up -d poller speed        # dữ liệu live + speed layer
docker compose --env-file .env.r2 --profile dashboard up -d --no-deps dashboard              # http://localhost:8501
```

Kiểm tra: `docker ps` có 3 broker `healthy`, `redis` `healthy`; `docker logs aq-platform-poller-1` có dòng `POLL_STATS` sau khoảng 2 phút (84 request, 0 HTTP 429); `docker logs aq-platform-speed-1` có dòng `SPEED_BATCH`.

### Tra lỗi

Mỗi service chạy lâu dài giữ tối đa 5 file log × 10 MB (`compose.yaml`, `x-logging`). Log còn sau khi container khởi động lại, nhưng **mất khi container được tạo lại** (`up` sau khi đổi image hoặc cấu hình, `down`). Vì vậy lưu ra file trước khi triển khai:

```bash
docker compose --profile stream --profile dashboard logs -t --no-color > logs-$(date +%F-%H%M).log 2>&1
```

Tìm lỗi:

```bash
docker compose --profile stream --profile dashboard ps -a          # service nào đã dừng hoặc vừa khởi động lại
docker compose --profile stream --profile dashboard logs -t --since 6h 2>&1 | grep -iE -A10 'traceback|exception|error[^s_]| error |_DOWN|unavailable'   # "error" đứng riêng: không khớp "http_errors": 0
```

| Trong log | Ý nghĩa |
|---|---|
| `POLL_STATS` có `error` | vòng poll dừng vì lỗi mạng; traceback ở ngay phía trên |
| `POLL_STATS` có `first_error` | OpenAQ API trả lỗi (mã và đoạn đầu nội dung) |
| `POLL_STATS` có `first_delivery_error` | Kafka không xác nhận tin |
| `POLL_STATS` có `unconfirmed` lớn hơn 0 | hết 120 s mà Kafka chưa trả lời; vòng này không được ghi là đã gửi, vòng sau gửi lại những gì API còn trả |
| `SPEED_REDIS_DOWN` | speed không ghi được Redis, đang thử lại |
| `speed view unavailable`, `alerts unavailable` | dashboard không đọc được Redis (chế độ degraded) |

**Xem log trên trình duyệt (Dozzle).** Bật một lần, sau đó tự chạy lại cùng máy:

```bash
docker compose --profile logs up -d --no-deps dozzle      # trên máy chạy hệ thống
ssh -N -L 8888:127.0.0.1:8888 <user>@<server>             # trên máy mình, giữ nguyên cửa sổ này
```

Mở http://localhost:8888, chọn container ở cột trái. Dozzle đọc Docker socket (tương đương toàn quyền trên máy) nên chỉ nghe trên localhost, không mở ra internet. Nó không lưu log: log của container đã tạo lại vẫn mất.

## 4. Kịch bản

Mỗi script tự bật phần còn thiếu, ghi một dòng vào `reports/platform/<kịch bản>.csv` và in một dòng bắt đầu bằng tên kịch bản. Cột `pass` là kết quả tự kiểm.

| Kịch bản | Lệnh | Cần stack stream |
|---|---|---|
| S3 mất broker | `python platform/scenarios/s3_broker_loss.py` | có |
| S5 speed sập và chạy lại | `python platform/scenarios/s5_restart.py` | có |
| S7 speed so với batch | `python platform/scenarios/s7_speed_vs_batch.py` | có |
| S8 cảnh báo Hà Nội | `python platform/scenarios/s8_alerts.py` | có |
| S9 mất Redis | `python platform/scenarios/s9_redis_loss.py` | có (cần dashboard) |
| S6 độ trễ và watermark | `python platform/scenarios/s6_watermark_sweep.py` | có |
| S2 stress | `python3 platform/scenarios/s2_stress.py` | có |
| S13 chạy lại | `python platform/scenarios/s13_rerun.py` | poller chạy |
| S10 small files | `docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[32,4]" small_files.py` (rất lâu: landing mất khoảng 38 phút) | không |
| S11 năng lực batch | `python3 platform/scenarios/s11_capacity.py` (mỗi mức thread 10 đến 30 phút) | không |
| S4 mất worker (cụm giả lập) | `docker compose --env-file .env.r2 --profile cluster up -d spark-master spark-worker1 spark-worker2` rồi `python platform/scenarios/s4_lose_worker.py` | không |
| S1, S14 từ log live | `python platform/scenarios/s1_s14_live_stats.py` | poller và speed đã chạy một thời gian |
| Dự báo vượt ngưỡng (Spark MLlib) | `docker compose --env-file .env.r2 --profile batch run --rm --no-deps -v "$PWD/reports/platform:/out" spark --master "local[16,4]" --driver-memory 6g forecast.py --report /out --verify` (cần views `hourly` và `fire_exposure`; ghi `views/ml_*` và `reports/platform/ml_*`) | không |
| Tổng quan và xu hướng PM2.5 (trang Overview, gồm tab Trends) | `python platform/scenarios/trend_analysis.py` (đọc view `daily` từ R2 theo `.env.r2`; cần `pandas`, `pyarrow`, `boto3`; ghi `reports/platform/trend_*.csv`, `overview_*.csv`) | không |

## 5. Kiểm thử không cần dữ liệu

```bash
python -m pytest tests/unit -q                                            # trên máy chủ
docker compose --profile batch run --rm --no-deps --entrypoint python3 spark -m pytest -q tests/platform   # trong image Spark
```

## 6. Tắt và về trạng thái sạch

```bash
docker compose --profile batch --profile stream --profile dashboard --profile cluster --profile logs down -v
```

`-v` xóa volume Kafka, Redis, checkpoint và trạng thái poller trên máy này; dữ liệu trên R2 giữ nguyên.

## Trạng thái xác minh

Hai lần liên tiếp từ trạng thái sạch (`down -v`), VPS Ubuntu 22.04, 2026-12-09. Tóm tắt thời gian: `reports/platform/vps_snapshot_20261209/clean_run{1,2}_summary.txt`.

| Bước | Lần 1 | Lần 2 |
|---|---|---|
| 1 dựng image (cache layer còn) | ✅ 6 s | ✅ 6 s |
| 3 bật stack, dashboard 200, 0 HTTP 429 | ✅ | ✅ |
| 4 kịch bản S3, S5, S9 | ✅ pass cả ba | ✅ pass cả ba |
| 5 kiểm thử `tests/platform` | ✅ 28 passed | ✅ 28 passed |
| 6 về trạng thái sạch (`down -v`) | ✅ 12 s | ✅ 12 s |

Chưa kiểm chứng: build từ image trống, mục 2 (nạp dữ liệu), S2, S4, S6, S7, S8, S10, S11, S13 từ trạng thái sạch, chạy trên Windows. Các lệnh này lấy từ chú thích `compose.yaml` và phần `Usage` của script.
