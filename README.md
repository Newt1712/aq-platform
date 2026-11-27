# AQ Platform

Nền tảng dữ liệu chất lượng không khí xây trên kho lưu trữ công khai của OpenAQ.
Phạm vi hiện có: **Hà Nội, 01/11/2022 → 31/10/2026** (phân tích) và kiểm kê OpenAQ châu Á (nền tảng).

**Mới vào dự án?** Bắt đầu ở [`docs/onboarding.md`](docs/onboarding.md).
Định nghĩa bài toán: [`docs/problem.md`](docs/problem.md) · Dữ liệu và giới hạn: [`docs/data_card.md`](docs/data_card.md).
Sơ đồ kiến trúc (file sống, cập nhật cùng code): [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Cấu trúc

```
src/aqp/        package: config.py (khung thời gian, HANOI_BBOX, đường dẫn, secret), http.py, cli.py
  ingest/       tải dữ liệu gốc -> data/raw/ (bất biến)
  profiling/    độ phủ (kiểm tra khả thi), data capture và tầng trạm
  transform/    build_hourly (raw -> theo giờ), qc (gắn cờ Q1-Q8)
tests/          data/ (data contract, cần dữ liệu local), unit/ (không cần dữ liệu)
docs/           problem.md, data_card.md, ARCHITECTURE.md
reports/        đầu ra sinh tự động: data_quality.md, qc/*.csv, data_capture.csv
references/     văn bản gốc (WHO 2021, Thông tư BTNMT): không commit, nguồn tải ghi trong data card
data/           raw / interim / processed / external (không commit, trừ external/)
```

## Chạy lại từ đầu

```bash
python -m pip install -r requirements-dev.txt   # runtime (requirements.txt) + pytest, scipy, matplotlib
python -m pip install -e .            # cài lệnh aqp; thêm ".[cds]" nếu cần ERA5 từ CDS
cp .env.example .env                  # điền OPENAQ_API_KEY, FIRMS_MAP_KEY, CDSAPI_URL/KEY

# 1. Thu thập (raw, bất biến)
aqp ingest openaq-locations      # metadata toàn VN (cần key)
aqp ingest openaq-archive --hanoi  # mọi trạm chuẩn trong khung Hà Nội
aqp ingest weather               # cần data/interim/stations.csv (chạy build-hourly trước)
aqp ingest cams
aqp ingest firms-area
aqp ingest era5-blh              # lớp biên 2024 từ Copernicus CDS (pip install -e ".[cds]", key + licence)

# 2. Làm sạch
aqp transform build-hourly       # raw -> data/interim/openaq_hourly.parquet, stations.csv
aqp transform qc                 # -> data/processed/hourly_qc.parquet + reports/data_quality.md
aqp transform daily              # -> data/processed/daily.parquet (ngày giờ VN, >= 18/24 giờ)
aqp transform weather            # -> data/processed/weather_hourly.parquet (lấp lớp biên 1–6/2024 từ CDS)
aqp transform fires              # -> data/processed/fire_points.parquet, fire_days.parquet
aqp profile capture              # -> reports/data_capture.csv

# 3. Tích hợp
aqp integrate features           # -> data/processed/features_hourly.parquet (trạm × giờ)
aqp integrate features-daily     # -> data/processed/features_daily.parquet (trạm × ngày) + reports/weather_groups.csv

# 4. Kiểm thử
python -m pytest -q                   # test cần dữ liệu tự skip khi không có data/ (CI)
```

Không cài package: `PYTHONPATH=src python -m aqp <stage> <step>`. Thư mục dữ liệu khác: `--data-dir` hoặc `AQP_DATA_DIR`; thư mục báo cáo: `AQP_REPORTS_DIR`.

## Chạy bằng Docker

```bash
docker compose build                                   # image aqp:latest (runtime) và aqp:test
docker compose run --rm pipeline transform qc          # mọi lệnh aqp; ./data -> /data, ./reports -> /app/reports
docker compose run --rm pipeline ingest openaq-archive --hanoi
docker compose run --rm test                           # pytest trong container; data test chạy vì ./data được mount
docker run --rm aqp:test                          # như CI: không có dữ liệu, data test tự skip
```

Image **không chứa** `data/` hay `.env` (xem `.dockerignore`). Key được Compose đọc từ `.env` trên máy lúc chạy (CI: biến môi trường).

## Quy ước

- `data/raw/` không bao giờ bị sửa. **Mọi phân tích đọc từ `data/processed/hourly_qc.parquet`**, không đọc raw.
- Phân tích chính dùng `qc_level != "invalid"`; sensitivity analysis chỉ dùng `qc_level == "ok"`.
- Mỗi lỗi dữ liệu mới phát hiện → thêm một quy tắc vào `src/aqp/transform/qc.py` **và** một test vào `tests/`.
- Kết quả QC (số giờ bị gắn cờ, kiểm chứng trên lỗi đã biết, vấn đề còn mở): `reports/data_quality.md`.
- Thêm/xóa module → cập nhật `docs/ARCHITECTURE.md` trong cùng lần thay đổi (test sẽ fail nếu quên).
