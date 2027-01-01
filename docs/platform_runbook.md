# Chạy lại nền tảng Lambda từ trạng thái sạch

Hướng dẫn kỹ thuật cho phần nền tảng (`platform/`): dựng stack, chạy các kịch bản, kiểm tra kết quả. Cài đặt, file key và dựng dữ liệu nằm ở [`platform_build.md`](platform_build.md). Các lệnh chạy từ thư mục gốc của repo. **Trạng thái xác minh của từng bước ghi ở cuối file**; một bước chưa được chạy thử từ trạng thái sạch thì chưa được coi là đã kiểm chứng.

## 0. Điều kiện

| Cần có | Ghi chú |
|---|---|
| Docker Engine + Compose v2 | đã dùng Docker Desktop (Windows) và Docker Engine 29 (Ubuntu 22.04) |
| 8 GB RAM tối thiểu cho stack stream | đo: Kafka 3 broker ≈ 0,3 đến 0,5 GB mỗi broker, speed layer 2,5 đến 3,0 GB, Redis 0,2 GB; job normalize tới 4 GB; `views.py` có Ấn Độ cần 6 GB heap |
| `.env.r2` | `S3_ENDPOINT`, `S3_REGION`, `S3_ACCESS_KEY`, `S3_SECRET_KEY`, `LANDING_BUCKET`, `CURATED_BUCKET` (token R2 chỉ trên hai bucket). Không commit, không dán vào log |
| `.env` | `OPENAQ_API_KEY` (cho poller), `FIRMS_MAP_KEY` (cho nạp FIRMS) |
| Dữ liệu đã nằm trên R2 | landing, curated và views. Nếu chưa có: mục 2 |
| Python 3.12 trên máy chạy script | chạy các script kịch bản; script cần thư viện được ghi ở cột "Thư viện" mục 4 (cách cài ở đầu mục đó) |

**Quy ước tên:** các script kịch bản gọi container theo tên mặc định `aq-platform-<service>-1`, nên thư mục repo phải tên `aq-platform` (hoặc đặt `COMPOSE_PROJECT_NAME=aq-platform`).

**Trạng thái sạch** nghĩa là: không có container và volume nào của dự án (`docker compose ... down -v`). Dữ liệu trên R2 không thuộc trạng thái này và không bị xóa.

## 1. Dựng image

```bash
docker compose --env-file .env --env-file .env.r2 --profile batch --profile stream --profile dashboard build spark replayer dashboard
```

Ba image: `aqp-spark` (batch và speed), `aqp-stream` (replayer, poller), `aqp-dashboard`.

## 2. Dữ liệu (một lần, bỏ qua nếu R2 đã có)

Làm theo [`platform_build.md`](platform_build.md) mục 5.4 (dựng từ bucket trống) hoặc 5.3 (chỉ tính lại view). Các kịch bản dưới đây cần curated và views của VN, LA, KH, TH; S15 và dự báo cần thêm `firms.py` rồi `fire_exposure.py`.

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

**Xem log trên trình duyệt (Dozzle).** Mỗi máy có một Dozzle riêng, chỉ thấy container của máy đó. Xem từ máy mình, hai bên dùng cổng khác nhau nên mở cùng lúc được:

| | local (máy mình) | vps (máy chủ) |
|---|---|---|
| Dozzle | http://localhost:8888 | http://localhost:8889 |
| Dashboard | http://localhost:8501 | http://localhost:8502 |

Trên mỗi máy, thêm tên vào `.env` (`DOZZLE_HOSTNAME=local` trên máy mình, `DOZZLE_HOSTNAME=vps` trên máy chủ; bỏ trống thì trang hiện tên máy Docker), rồi bật một lần, sau đó tự chạy lại cùng máy:

```bash
docker compose --profile logs up -d --no-deps dozzle
```

Mở đường vào máy chủ từ máy mình (cần SSH quản trị), giữ nguyên cửa sổ:

```powershell
powershell -ExecutionPolicy Bypass -File platform\vps_view.ps1              # host "aqp-vps" trong ~/.ssh/config
powershell -ExecutionPolicy Bypass -File platform\vps_view.ps1 <user>@<server>
```

Linux hoặc macOS: `ssh -N -L 8889:127.0.0.1:8888 -L 8502:127.0.0.1:8501 <user>@<server>`.

Trong trang, chọn container ở cột trái. Dozzle đọc Docker socket (tương đương toàn quyền trên máy) nên chỉ nghe trên localhost, không mở ra internet. Nó không lưu log: log của container đã tạo lại vẫn mất.

## 4. Kịch bản

Mỗi kịch bản ghi kết quả vào `reports/platform/` và thường in một dòng bắt đầu bằng tên kịch bản; cột `pass` (nếu có) là kết quả tự kiểm. **Các file này được git theo dõi**: chạy xong sẽ thấy thay đổi trong `git status`, bỏ bằng `git checkout -- reports/platform`.

Script cần thư viện (cột "Thư viện" có ghi) thì cài một lần:

```bash
python -m pip install -r requirements.txt boto3==1.44.12
```

Máy chưa có Python nhưng có [`uv`](https://docs.astral.sh/uv/): thay `python <script>` bằng

```bash
uv run --no-project --python 3.12 --with-requirements requirements.txt --with boto3==1.44.12 -- python <script>
```

**Kịch bản luồng stream** (bật stack ở mục 3 trước):

| Kịch bản | Lệnh | Thư viện | Ghi chú |
|---|---|---|---|
| S3 mất broker | `python platform/scenarios/s3_broker_loss.py` | | |
| S5 speed sập và chạy lại | `python platform/scenarios/s5_restart.py` | | |
| S7 speed so với batch | `python platform/scenarios/s7_speed_vs_batch.py` | | |
| S8 cảnh báo Hà Nội | `python platform/scenarios/s8_alerts.py` | | |
| S9 mất Redis | `python platform/scenarios/s9_redis_loss.py` | | cần dashboard đang chạy |
| S2 stress | `python platform/scenarios/s2_stress.py` | | |
| S6 (a) độ trễ thật | `python platform/scenarios/s6_lag_distribution.py` | có | cần raw sink có dữ liệu của poller; ghi `s6_lag_sample.csv` |
| S6 (b) watermark | `python platform/scenarios/s6_watermark_sweep.py` | | đọc `s6_lag_sample.csv` (đã có trong git; chạy (a) nếu muốn đo lại) |
| S13 chạy lại | `python platform/scenarios/s13_rerun.py` | | cần poller chạy và log tham chiếu (xem dưới) |
| S1, S14 từ log live | `python platform/scenarios/s1_s14_live_stats.py` | | poller và speed đã chạy một thời gian |

**Kịch bản batch** (không cần stack stream):

| Kịch bản | Lệnh | Thư viện | Ghi chú |
|---|---|---|---|
| S10 small files | `docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[32,4]" small_files.py` | | rất lâu: landing mất khoảng 38 phút |
| S11 năng lực batch | `python platform/scenarios/s11_capacity.py` | | mỗi mức thread 10 đến 30 phút; xem ghi chú dưới |
| S11 ngoại suy | `python platform/scenarios/s11_extrapolate.py` | | tính trên giấy từ số đo |
| S4 mất worker | `docker compose --env-file .env.r2 --profile cluster up -d spark-master spark-worker1 spark-worker2` rồi `python platform/scenarios/s4_lose_worker.py` | | cần log tham chiếu; bucket curated phải tên `aqp-curated` |
| S15 cháy và PM2.5 | `python platform/scenarios/s15_analysis.py` rồi `python platform/scenarios/s15_check.py` | có | cần `firms.py` và `fire_exposure.py` đã chạy; `s15_check` `pass` khi so được ít nhất 100 dòng và không dòng nào khác |
| Dự báo vượt ngưỡng (Spark MLlib) | `docker compose --env-file .env.r2 --profile batch run --rm --no-deps -v "${PWD}/reports/platform:/out" spark --master "local[16,4]" --driver-memory 6g forecast.py --report /out --verify` | | cần views `hourly` và `fire_exposure`; ghi `views/ml_*` và `reports/platform/ml_*` |
| So mô hình với persistence | `python platform/scenarios/ml_compare.py` | có | sau dự báo |
| Tổng quan và xu hướng PM2.5 | `python platform/scenarios/trend_analysis.py` | có | đọc view `daily` theo `.env.r2`; ghi `trend_*.csv`, `overview_*.csv` |

**Log tham chiếu** (S4, S13) là đầu ra đã lưu của một lần `normalize.py` đầy đủ, không có trong git. Tạo bằng PowerShell:

```powershell
New-Item -ItemType Directory -Force data/interim/r2_spike | Out-Null
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[32,4]" --driver-memory 4g normalize.py --countries VN,LA,KH,TH --verify | Out-File -Encoding utf8 data/interim/r2_spike/r2_n1_normalize4_station.log
```

Trên Linux hoặc Git Bash: thay `New-Item ...` bằng `mkdir -p data/interim/r2_spike` và `| Out-File ...` bằng `> data/interim/r2_spike/r2_n1_normalize4_station.log`. S13 nhận đường dẫn khác qua `--reference`.

**S11** đọc tên bucket curated từ biến môi trường `CURATED_BUCKET` (không tự đọc `.env.r2`): nếu bucket không tên `aqp-curated` thì đặt biến này trước khi chạy. Script để lại dữ liệu tạm dưới `_s11/` trong bucket curated, cần xóa tay.

**Công cụ đo cho báo cáo:**

| Lệnh (`python platform/scenarios/...`) | Đo gì | Thư viện |
|---|---|---|
| `r2_usage.py` | dung lượng hai bucket theo prefix | có |
| `archive_counts.py` | kích thước kho OpenAQ (cần inventory ở `data/interim/`) | có |
| `api_duplicates.py` | dòng lặp của API `latest` (cần `OPENAQ_API_KEY`) | |
| `batch_run_times.py reports/platform/batch_runs/*.log` | thời gian chạy batch từ log | |
| `compare_normalize.py REFERENCE.log CANDIDATE.log` | hai lần normalize có giống nhau không | |
| `compression_ratio.py data/raw/openaq` | tỷ lệ nén gzip | |

## 5. Kiểm thử không cần dữ liệu

```bash
# trên máy, có Python 3.12
python -m pip install -r requirements-dev.txt
python -m pytest tests/unit -q

# hoặc chỉ cần Docker (image test chưa chứa data/external và platform/, nên phải mount)
docker compose build test
docker compose run --rm -v "${PWD}/data/external:/app/data/external:ro" -v "${PWD}/platform:/app/platform:ro" test

# test Spark, trong image Spark
docker compose --profile batch run --rm --no-deps --entrypoint python3 spark -m pytest -q tests/platform
```

## 6. Tắt và về trạng thái sạch

```bash
docker compose --profile batch --profile stream --profile dashboard --profile cluster --profile logs --profile dev-gateway down -v
```

`-v` xóa volume Kafka, Redis, checkpoint, trạng thái poller và bản chép view trên máy này; dữ liệu trên R2 giữ nguyên.

## Trạng thái xác minh

Hai lần liên tiếp từ trạng thái sạch (`down -v`), VPS Ubuntu 22.04, 2026-12-09. Tóm tắt thời gian: `reports/platform/vps_snapshot_20261209/clean_run{1,2}_summary.txt`.

| Bước | Lần 1 | Lần 2 |
|---|---|---|
| 1 dựng image (cache layer còn) | ✅ 6 s | ✅ 6 s |
| 3 bật stack, dashboard 200, 0 HTTP 429 | ✅ | ✅ |
| 4 kịch bản S3, S5, S9 | ✅ pass cả ba | ✅ pass cả ba |
| 5 kiểm thử `tests/platform` | ✅ 28 passed | ✅ 28 passed |
| 6 về trạng thái sạch (`down -v`) | ✅ 12 s | ✅ 12 s |

**Chạy thử trên Windows 11 + Docker Desktop, 2026-12-30**, trên bản clone mới, với một máy chủ S3 giả (`rclone serve s3`) thay cho R2 và mẫu 4 trạm Hà Nội (2023-01 đến 2025-03). Mẫu nhỏ nên chỉ xác nhận lệnh chạy được, không xác nhận thời gian hay số đo.

| Bước | Kết quả |
|---|---|
| Build `spark`, `replayer`, `dashboard`, `bulk-ingest`, `pipeline`, `test` | ✅ |
| `platform_build.md` 5.4: bước 1 (inventory, với danh mục trạm tự tạo), 2 (nạp landing), 3 (file quy ước giờ) | ✅ |
| 5.3: `normalize`, `views`, `firms`, `fire_exposure`, `forecast` (điểm cháy là dữ liệu giả) | ✅ |
| 5.5: Kafka 3 broker, `kafka-init`, `speed`, `replayer`, Redis | ✅ |
| Dashboard trả lời, ba trang dựng được không lỗi | ✅ |
| `tests/platform` | ✅ 49 passed |
| Unit test (trên máy); test trong Docker (có mount) | ✅ 297 passed; ✅ 303 passed |
| S3; `s15_analysis`, `s15_check` (chạy được, `pass` sai vì mẫu chỉ có 93 dòng), `ml_compare`, `trend_analysis`, `r2_usage`, `s11_extrapolate` | ✅ chạy được |
| `down -v` | ✅ |

Chưa kiểm chứng: R2 thật, lấy danh mục trạm bằng API, nạp FIRMS thật, poller live, build trên máy không có cache, S2, S4, S5 đến S11, S13, S1/S14 (S5 và S9 đã chạy trên VPS ngày 9/12, xem bảng trên). Các lệnh này lấy từ chú thích `compose.yaml` và phần `Usage` của script.
