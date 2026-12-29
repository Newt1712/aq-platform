# Build và chạy nền tảng (`platform/`)

Hướng dẫn riêng cho nền tảng Lambda: batch (Spark) + speed (Kafka, Spark Structured Streaming, Redis) + serving (Streamlit), kho dữ liệu là Cloudflare R2. Chỉ cần Docker: **không** phải cài package `aqp`, không cần thư mục `data/`. Chạy các kịch bản kiểm chứng: [`platform_runbook.md`](platform_runbook.md).

Mọi lệnh chạy từ thư mục gốc của repo, dùng được trong PowerShell và bash.

## 1. Cần có

| Cần | Ghi chú |
|---|---|
| Git, Docker Engine + Compose v2 | Windows: Docker Desktop phải đang chạy |
| Đĩa trống khoảng 10 GB | image Spark ≈ 3,2 GB, dashboard ≈ 0,6 GB, stream ≈ 0,5 GB, thêm Kafka, Redis và build cache |
| RAM | chỉ xem dashboard: vài GB; cả stack stream: từ 8 GB |
| Internet khi build | tải base image, jar từ Maven Central, package từ PyPI |
| File `.env.r2` và `.env` | chứa key, **không có trong git**: tự tạo hoặc chép từ máy đang chạy qua kênh riêng |

## 2. Lấy code

```bash
git clone https://github.com/Newt1712/aq-platform.git
cd aq-platform
# đã clone từ trước: git pull
```

## 3. Tạo file key

`.env.r2` (bắt buộc để chạy, không cần để build):

```
S3_ENDPOINT=https://<account-id>.r2.cloudflarestorage.com
S3_REGION=auto
S3_ACCESS_KEY=
S3_SECRET_KEY=
LANDING_BUCKET=
CURATED_BUCKET=
```

`.env` (chỉ cần cho poller và nạp FIRMS):

```
OPENAQ_API_KEY=
FIRMS_MAP_KEY=
```

## 4. Build

```bash
# chỉ xem dashboard
docker compose --profile dashboard build dashboard

# cả nền tảng: aqp-spark (batch, speed), aqp-stream (poller, replayer), aqp-dashboard
docker compose --profile batch --profile stream --profile dashboard build spark replayer dashboard
```

Kiểm tra image vừa build (không cần key, không đụng tới R2):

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

### 5.3. Job batch (ghi vào R2)

> ⚠️ Các job này **ghi đè** dữ liệu trong bucket curated. Chỉ chạy khi cần tính lại, và không chạy cùng lúc ở hai nơi.

Chạy theo đúng thứ tự (mỗi job đọc kết quả của job trước):

```bash
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[32,4]" --driver-memory 4g normalize.py --verify
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[32,4]" --driver-memory 4g views.py --verify
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[16,4]" --driver-memory 4g firms.py --verify
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[16,4]" --driver-memory 4g fire_exposure.py --verify
docker compose --env-file .env.r2 --profile batch run --rm --no-deps spark --master "local[16,4]" --driver-memory 6g forecast.py --verify
```

Số thread lớn hơn số core là chủ ý: đọc R2 chủ yếu chờ mạng.

`normalize.py` và `views.py` mặc định xử lý **mọi nước** có trong landing. Thêm `--countries VN,LA,KH,TH` để chỉ tính lại các nước đó: với tập này `normalize.py --verify` mất khoảng 70 phút trên laptop, đủ mọi nước thì lâu hơn nhiều. `views.py --latest-only` chỉ dựng view `latest` (trang Now) từ view `hourly` đã có. `fire_exposure.py` và `forecast.py` chỉ dùng VN, LA, KH, TH (các nước nằm trong vùng có dữ liệu cháy).

Nạp thêm dữ liệu từ kho OpenAQ cần thêm hai file trong `data/` không có trong git (inventory S3 và catalog trạm), xem [`platform_runbook.md`](platform_runbook.md) mục 2.

## 6. Cập nhật sau khi `git pull`

Build lại rồi tạo lại container đang chạy:

```bash
docker compose --profile batch --profile stream --profile dashboard build spark replayer dashboard
docker compose --env-file .env --env-file .env.r2 --profile stream --profile dashboard up -d --no-deps speed poller dashboard   # cả stack
docker compose --env-file .env.r2 --profile dashboard up -d --no-deps dashboard                                               # chỉ dashboard
```

## 7. Chạy trên máy chủ

Cùng các lệnh trên. File key chép lên bằng `scp`. Cổng chỉ mở trên `127.0.0.1` của máy chủ, nên xem dashboard qua SSH tunnel từ máy mình:

```bash
ssh -L 8501:127.0.0.1:8501 <user>@<máy-chủ>
```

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

Các lần sau chỉ cần bước 3. Lưu file trong `platform/dashboard/` là trang tự chạy lại; đổi `requirements.txt` thì chạy `docker compose up --build`. Lần đầu máy tải khoảng 170 MB view, các lần sau chỉ tải phần đổi (kiểm tra mỗi 10 phút). Số live lấy thẳng từ máy chủ, tải lại trang để thấy số mới. Tắt: `Ctrl+C`, rồi `docker compose down` (thêm `-v` sẽ xóa cả bản chép view).

## 8. Tắt

```bash
docker compose --profile batch --profile stream --profile dashboard --profile cluster down
```

Thêm `-v` sẽ xóa volume Kafka, Redis, checkpoint và trạng thái poller trên máy đó. Dữ liệu trên R2 giữ nguyên.

## 9. Lỗi thường gặp

| Dấu hiệu | Nguyên nhân và cách xử lý |
|---|---|
| `S3_ENDPOINT not set` | thiếu `--env-file .env.r2` hoặc file còn trống |
| `couldn't find env file` | chưa tạo `.env` hay `.env.r2` ở thư mục gốc |
| `port is already allocated` | cổng 8501, 16379 hoặc 19092–19094 đang bị chương trình khác giữ (kể cả SSH tunnel) |
| Build dừng ở bước `ADD` jar | máy không tới được `repo1.maven.org`; chạy lại khi có mạng |
