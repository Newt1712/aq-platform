# Build và chạy nền tảng (`platform/`)

Hướng dẫn đầy đủ cho nền tảng Lambda: batch (Spark) + speed (Kafka, Spark Structured Streaming, Redis) + serving (Streamlit), kho dữ liệu là Cloudflare R2. Chỉ cần Docker: **không** phải cài package `aqp` hay Python. Chạy các kịch bản kiểm chứng: [`platform_runbook.md`](platform_runbook.md).

Mọi lệnh chạy từ thư mục gốc của repo, dùng được trong PowerShell và bash. Trên Windows nên dùng PowerShell (Git Bash tự đổi đường dẫn trong tham số `-v`).

| Bạn muốn | Cần key gì | Làm mục |
|---|---|---|
| Xem dashboard, không có key R2 | file `.env` do người giữ máy chủ gửi | 7.1 |
| Xem dashboard từ R2 đã có dữ liệu | R2 | 1 đến 4, rồi 5.1 |
| Chạy cả stack, có dữ liệu live | R2, OpenAQ | 1 đến 4, rồi 5.2 |
| Tính lại batch view, dự báo | R2 | 1 đến 4, rồi 5.3 |
| Dựng toàn bộ dữ liệu từ bucket trống | R2, OpenAQ, FIRMS | 1 đến 4, rồi 5.4 |
| Thử luồng speed mà không có key OpenAQ | R2 (bucket thử) | 1 đến 4, rồi 5.5 |

## 1. Cần có

| Cần | Ghi chú |
|---|---|
| Git, Docker Engine + Compose v2 | Windows: Docker Desktop phải đang chạy |
| Đĩa trống khoảng 15 GB | image đo ngày 30/12: `aqp-spark` 4,9 GB; `aqp-dashboard`, `aqp:latest`, `aqp-ingest`, `aqp-stream` mỗi cái 0,7 đến 0,8 GB; Kafka 0,7 GB; Redis 0,2 GB; thêm build cache |
| RAM cấp cho Docker | chỉ xem dashboard: vài GB; stack stream hoặc job batch: từ 8 GB (view có Ấn Độ cần riêng 6 GB heap) |
| Internet khi build | tải base image, jar từ Maven Central, package từ PyPI |

## 2. Lấy code

```bash
git clone https://github.com/Newt1712/aq-platform.git
cd aq-platform
# đã clone từ trước: git pull
```

## 3. Tạo file key

Hai file ở thư mục gốc, **không có trong git**: tự tạo, hoặc chép từ máy đang chạy qua kênh riêng.

`.env.r2` (bắt buộc để chạy, không cần để build):

```
S3_ENDPOINT=https://<account-id>.r2.cloudflarestorage.com
S3_REGION=auto
S3_ACCESS_KEY=
S3_SECRET_KEY=
LANDING_BUCKET=aqp-landing
CURATED_BUCKET=aqp-curated
```

`.env` (dùng cho poller, danh sách file kho OpenAQ và nạp FIRMS; không làm ba việc này thì vẫn tạo file và để trống, vì các lệnh `--env-file .env` cần file tồn tại):

```
OPENAQ_API_KEY=
FIRMS_MAP_KEY=
```

| Key | Lấy ở đâu |
|---|---|
| `S3_*` | Cloudflare → R2: tạo sẵn hai bucket, rồi tạo API token quyền "Object Read & Write" giới hạn vào hai bucket đó |
| `OPENAQ_API_KEY` | tài khoản tại https://explore.openaq.org |
| `FIRMS_MAP_KEY` | https://firms.modaps.eosdis.nasa.gov/api/map_key/ |

Tên bucket đặt khác cũng chạy được, trừ kịch bản S4 (ghi cứng `aqp-curated`).

## 4. Build

```bash
# chỉ xem dashboard
docker compose --profile dashboard build dashboard

# cả nền tảng: aqp-spark (batch, speed), aqp-stream (poller, replayer), aqp-dashboard
docker compose --profile batch --profile stream --profile dashboard build spark replayer dashboard

# thêm khi dựng dữ liệu từ đầu (mục 5.4): aqp-ingest (nạp) và aqp:latest (lệnh aqp)
docker compose --profile batch build bulk-ingest
docker compose build pipeline
```

Kiểm tra image Spark vừa build (không cần key, không đụng tới R2):

```bash
docker compose --profile batch run --rm --no-deps --entrypoint python3 spark -m pytest -q tests/platform
```

## 5. Chạy

### 5.1. Chỉ dashboard (chỉ đọc R2)

```bash
docker compose --env-file .env.r2 --profile dashboard up -d --no-deps dashboard
```

Mở http://localhost:8501. Không có Redis thì trang **Now** hiển thị giá trị của batch view (degraded mode). Lần tải đầu của trang Now mất vài chục giây, các lần sau nhanh hơn (cache 1 giờ).

### 5.2. Cả stack, có dữ liệu live

Cần: R2 đã có dữ liệu (nếu chưa: mục 5.4) và `OPENAQ_API_KEY` trong `.env`.

> ⚠️ **Trên cùng một bộ bucket chỉ một máy được chạy `poller` và `speed`.** `speed` ghi raw sink vào bucket landing, hai máy cùng chạy sẽ ghi dữ liệu trùng; hai poller dùng chung một OpenAQ key còn chia nhau hạn mức gọi API. Nếu máy chủ đang chạy thì trên máy khác chỉ làm mục 5.1, hoặc dùng bucket và key riêng.

```bash
docker compose --env-file .env --env-file .env.r2 --profile stream up -d kafka1 kafka2 kafka3 redis
docker compose --env-file .env --env-file .env.r2 --profile stream run --rm kafka-init      # tạo 3 topic, RF 3
docker compose --env-file .env --env-file .env.r2 --profile stream up -d poller speed
docker compose --env-file .env.r2 --profile dashboard up -d --no-deps dashboard
```

Kiểm tra:

```bash
docker ps                                  # 3 broker và redis "healthy"
docker logs aq-platform-poller-1           # có dòng POLL_STATS sau vài phút
docker logs aq-platform-speed-1            # có dòng SPEED_BATCH
```

### 5.3. Tính lại batch view (ghi vào R2)

> ⚠️ Các job này **ghi đè** dữ liệu trong bucket curated. Chỉ chạy khi cần tính lại, và không chạy cùng lúc ở hai nơi.

Chạy theo đúng thứ tự (mỗi job đọc kết quả của job trước):

```bash
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[32,4]" --driver-memory 4g normalize.py --verify
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[32,4]" --driver-memory 6g views.py --verify
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[16,4]" --driver-memory 4g firms.py --verify
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[16,4]" --driver-memory 4g fire_exposure.py --verify
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[16,4]" --driver-memory 6g forecast.py --verify
```

Số thread lớn hơn số core là chủ ý: đọc R2 chủ yếu chờ mạng. Mỗi job in một dòng `..._STATS` khi xong.

| Tùy chọn | Tác dụng |
|---|---|
| `normalize.py --countries VN,LA,KH,TH` | chỉ các nước đó (mặc định: mọi nước có trong landing). Bốn nước này mất khoảng 70 đến 85 phút trên laptop; đủ 8 nơi lâu hơn nhiều |
| `normalize.py --months 2025-03` | chỉ các tháng đó |
| `views.py --countries IN,KR` | chỉ dựng lại phần của các nước đó |
| `views.py --stream` | ghép thêm bản đo live mà `speed` đã ghi vào raw sink nhưng curated chưa có (quy tắc V13), để batch view không dừng ở tháng nạp cuối. Đã dùng thì lần chạy nào cũng dùng. Sau khi `git pull` phải build lại image `aqp-spark` |
| `views.py --latest-only` | chỉ dựng view `latest` (trang Now) từ view `hourly` đã có |
| `forecast.py --report /out` | ghi thêm CSV số đo; thêm `-v "${PWD}/reports/platform:/out"` ngay trước chữ `spark`. **Ghi đè** các file `ml_*` mà git đang theo dõi |

`fire_exposure.py` và `forecast.py` chỉ dùng VN, LA, KH, TH (các nước nằm trong vùng có dữ liệu cháy).

### 5.4. Dựng toàn bộ dữ liệu từ bucket trống

Chỉ làm một lần cho một bộ bucket. Cần `.env` (`OPENAQ_API_KEY`, `FIRMS_MAP_KEY`), `.env.r2` và các image ở mục 4. Mỗi bước chạy lại được nếu bị ngắt.

**Bước 1. Danh mục trạm và danh sách file của kho OpenAQ** (ghi vào thư mục `data/` trên máy):

```bash
docker compose run --rm pipeline ingest openaq-inventory
```

Tạo `data/raw/openaq_meta/locations_asia.json` và `data/interim/s3_inventory_asia.parquet`. Lệnh liệt kê trạm của cả 20 nước và vùng ở châu Á nên chạy lâu; chạy lại thì tiếp tục từ chỗ dừng.

**Bước 2. Nạp file thô vào landing** (nạp cả danh mục trạm; không lưu bản sao trên máy):

```bash
docker compose --env-file .env.r2 --profile batch run --rm --no-deps bulk-ingest --countries VN,LA,KH,TH,IN,KR,TW,HK --from 2019-01 --to 2026-10
```

Tám nơi có khoảng 1,78 triệu file (2,8 GB nén); với tốc độ nhóm đã đo trên laptop (73 đến 88 file/giây) là khoảng 6 đến 7 giờ. Muốn nhanh hơn để thử thì chỉ nạp `--countries VN,LA,KH,TH` (505.614 file). Thêm `--dry-run` để xem còn bao nhiêu file; `--dry-run` báo `NoSuchBucket` nếu bucket landing chưa tồn tại.

**Bước 3. Đưa file quy ước mốc giờ lên landing.** `views.py` và `speed.py` đọc file này; không job nào tự upload nó.

```bash
docker compose --env-file .env.r2 --profile batch run --rm --no-deps -v "${PWD}/data/external:/ext:ro" --entrypoint python bulk-ingest -c "import os,boto3; s3=boto3.client('s3',endpoint_url=os.environ['S3_ENDPOINT'],region_name=os.environ['S3_REGION'],aws_access_key_id=os.environ['S3_ACCESS_KEY'],aws_secret_access_key=os.environ['S3_SECRET_KEY']); s3.upload_file('/ext/openaq_time_convention.csv',os.environ['LANDING_BUCKET'],'openaq_meta/openaq_time_convention.csv'); print('uploaded')"
```

**Bước 4. Nạp điểm cháy FIRMS vào landing** (hộp 97–110 E, 5–24 N, 2019-01 đến 2026-10):

```bash
docker compose --env-file .env --env-file .env.r2 --profile batch run --rm --no-deps --entrypoint python bulk-ingest firms_landing.py --dry-run
docker compose --env-file .env --env-file .env.r2 --profile batch run --rm --no-deps --entrypoint python bulk-ingest firms_landing.py
```

Khoảng 1.150 lần gọi API, mỗi lần cách nhau 2,5 giây, nên ít nhất khoảng 50 phút. Một số mạng không vào được máy chủ FIRMS (`URLError`): đổi mạng, hoặc thêm `FIRMS_API=https://firms2.modaps.eosdis.nasa.gov/api` vào `.env`.

**Bước 5. Chạy năm job ở mục 5.3**, đúng thứ tự: `normalize` → `views` → `firms` → `fire_exposure` → `forecast`.

**Bước 6. Bật stack** theo mục 5.2 và mở http://localhost:8501.

### 5.5. Phát lại dữ liệu cũ qua speed layer (không cần key OpenAQ)

`replayer` đọc dữ liệu trong curated và gửi vào Kafka theo đúng thứ tự thời gian, nhanh gấp `--speed` lần.

> ⚠️ Chỉ làm trên bucket thử: `speed` cũng ghi các bản phát lại (`source = "replay"`) vào raw sink của bucket landing. Đừng phát lại vào speed đang chạy cùng poller: dữ liệu cũ nằm sau watermark nên bị bỏ.

```bash
docker compose --env-file .env.r2 --profile stream up -d kafka1 kafka2 kafka3 redis
docker compose --env-file .env.r2 --profile stream run --rm kafka-init
docker compose --env-file .env.r2 --profile stream up -d speed
docker compose --env-file .env.r2 --profile stream run --rm --no-deps replayer --from 2025-02-01T00:00 --to 2025-02-04T00:00 --countries VN --speed 3600
```

Kiểm tra: `docker logs aq-platform-speed-1` có dòng `SPEED_BATCH` với `rows` lớn hơn 0; `docker exec aq-platform-redis-1 redis-cli scard aq:stations` lớn hơn 0. Trang Now vẫn hiện giá trị batch nếu batch mới hơn đoạn phát lại.

## 6. Cập nhật sau khi `git pull`

Build lại rồi tạo lại container đang chạy:

```bash
docker compose --profile batch --profile stream --profile dashboard build spark replayer dashboard
docker compose --env-file .env --env-file .env.r2 --profile stream --profile dashboard up -d --no-deps speed poller dashboard   # cả stack
docker compose --env-file .env.r2 --profile dashboard up -d --no-deps dashboard                                               # chỉ dashboard
```

Log của container bị tạo lại sẽ mất: cần thì lưu trước ([runbook](platform_runbook.md), mục "Tra lỗi").

## 7. Chạy trên máy chủ

Cùng các lệnh trên. File key chép lên bằng `scp`. Cổng chỉ mở trên `127.0.0.1` của máy chủ, nên xem dashboard qua SSH tunnel từ máy mình:

```bash
ssh -L 8501:127.0.0.1:8501 <user>@<máy-chủ>
```

Trên Linux, nếu job báo `Permission denied` khi ghi vào `data/` (container chạy bằng uid 1000): `sudo chown -R 1000:1000 data`.

### 7.1. Thành viên chạy dashboard ở máy mình, không cần key

Máy chủ giữ key R2. Thành viên chỉ đọc bản chép của các view dashboard cần, qua SSH; không ghi được vào R2 hay Redis thật.

**Trên máy chủ (một lần):**

```bash
docker compose --env-file .env.r2 --profile dev-gateway up -d views-sync views-gateway redis-dev
docker compose --profile dev-gateway logs views-sync      # "synced ...": đã chép xong; gateway chỉ khởi động sau lần chép đầu
sudo useradd --create-home --shell /usr/sbin/nologin aqdev
sudo install -d -m 700 -o aqdev -g aqdev /home/aqdev/.ssh
```

Cả nhóm dùng chung một key chỉ để mở đường hầm. Tạo key ở máy của người giữ máy chủ, **không đưa vào git**:

```bash
ssh-keygen -t ed25519 -N "" -C team -f ~/.ssh/aqp_team
```

Thêm một dòng vào `/home/aqdev/.ssh/authorized_keys` trên máy chủ (chủ sở hữu `aqdev`, quyền 600). Dòng này chỉ cho mở đúng hai cổng, không cho chạy lệnh:

```text
restrict,port-forwarding,permitopen="127.0.0.1:19000",permitopen="127.0.0.1:16380" <nội dung aqp_team.pub>
```

Tạo file `.env` cho nhóm: địa chỉ máy chủ, và phần thân của file `aqp_team` nối thành một dòng.

```bash
printf 'DEV_SERVER=%s\nDEV_KEY=%s\n' <máy-chủ> "$(grep -v -- ----- ~/.ssh/aqp_team | tr -d '\r\n')" > aqp_team.env
```

Gửi riêng file này cho nhóm. Ai có file đều đọc được bản chép view và Redis. Đổi key: thay dòng trên máy chủ rồi gửi file mới; key cũ mất quyền ở lần nối sau.

**Trên máy thành viên** (cần Git và Docker đang chạy):

1. Tải code: `git clone https://github.com/Newt1712/aq-platform.git`, rồi `cd aq-platform/platform/dev`.
2. Đặt file nhận được vào thư mục đó, tên là `.env`.
3. Chạy `docker compose up` và mở http://localhost:8501.

Các lần sau chỉ cần bước 3. Lưu file trong `platform/dashboard/` là trang tự chạy lại; đổi `requirements.txt` thì chạy `docker compose up --build`. Lần đầu máy tải khoảng 60 MB view, các lần sau chỉ tải phần đổi (kiểm tra mỗi 10 phút). Số live lấy thẳng từ máy chủ, tải lại trang để thấy số mới. Tắt: `Ctrl+C`, rồi `docker compose down` (thêm `-v` sẽ xóa cả bản chép view). Cổng 8501 đang bận thì thêm `DASHBOARD_PORT=8502` vào file `.env`.

## 8. Tắt

```bash
docker compose --profile batch --profile stream --profile dashboard --profile cluster --profile logs --profile dev-gateway down
```

Thêm `-v` sẽ xóa volume Kafka, Redis, checkpoint, trạng thái poller và bản chép view trên máy đó. Dữ liệu trên R2 giữ nguyên. Trên máy chủ, lệnh này tắt cả đường vào của thành viên (`dev-gateway`).

## 9. Lỗi thường gặp

| Dấu hiệu | Nguyên nhân và cách xử lý |
|---|---|
| `S3_ENDPOINT not set` | thiếu `--env-file .env.r2` hoặc file còn trống |
| `couldn't find env file` | chưa tạo `.env` hay `.env.r2` ở thư mục gốc |
| `NoSuchBucket` | bucket chưa được tạo, hoặc tên trong `.env.r2` sai |
| `Path does not exist ... openaq_time_convention.csv` | chưa làm mục 5.4, bước 3 |
| `Path does not exist ... firms/events` hoặc `views/fire_exposure` | chạy job sai thứ tự (mục 5.3) |
| `OutOfMemoryError: Java heap space` | tăng `--driver-memory` và cấp thêm RAM cho Docker |
| `Permission denied` ở `/data` (Linux) | xem đầu mục 7 |
| `port is already allocated` | cổng 8501, 16379 hoặc 19092–19094 đang bị chương trình khác giữ (kể cả SSH tunnel, hoặc stack `platform/dev` cũng dùng 8501) |
| Build dừng ở bước `ADD` jar | máy không tới được `repo1.maven.org`; chạy lại khi có mạng |
