# AQ Platform

Nền tảng dữ liệu chất lượng không khí xây trên kho lưu trữ công khai của OpenAQ.

> 📍 **Phạm vi hiện có:** phân tích Hà Nội, 01/11/2022 → 31/10/2026; nền tảng 8 nơi ở châu Á (VN, LA, KH, TH, IN, KR, TW, HK), kho 2019-01 → 2026-10 và dữ liệu live.
>
> 👋 **Mới vào dự án?** Bắt đầu ở [`docs/onboarding.md`](docs/onboarding.md).
>
> ▶️ **Muốn chạy nền tảng** (dashboard, batch, stream; chỉ cần Docker): [`docs/platform_build.md`](docs/platform_build.md). Mục "Chạy lại từ đầu" bên dưới là của phần phân tích.

| ❓ Bạn muốn biết | 📄 Đọc |
|---|---|
| Dự án trả lời câu hỏi gì? | [`docs/problem.md`](docs/problem.md) |
| Dữ liệu từ đâu, có giới hạn nào? | [`docs/data_card.md`](docs/data_card.md) |
| Các thành phần nối với nhau thế nào? (file sống, cập nhật cùng code) | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) |
| Build và chạy nền tảng (`platform/`) thế nào? | [`docs/platform_build.md`](docs/platform_build.md) |

## 🗂️ Cấu trúc

```
src/aqp/        package: config.py (khung thời gian, HANOI_BBOX, đường dẫn, secret), http.py, cli.py
  ingest/       tải dữ liệu gốc -> data/raw/ (bất biến)
  profiling/    độ phủ (kiểm tra khả thi), data capture và tầng trạm
  transform/    build_hourly (raw -> theo giờ), qc (gắn cờ Q1-Q11), daily, weather, fires
  integrate/    ghép bảng cho phân tích: features (trạm × giờ), features_daily (trạm × ngày)
  analysis/     trả lời câu hỏi nghiên cứu: stats (block bootstrap), q1_cycles, q1_extras, q2_weather, q4_holidays, q6_exceedance
platform/       nền tảng: ingest/, spark/ (job batch + Dockerfile), stream/, dashboard/; kho là Cloudflare R2; chạy bằng compose profile
tests/          data/ (data contract, cần dữ liệu local), unit/ (không cần dữ liệu), platform/ (chạy trong image Spark)
docs/           onboarding.md, problem.md, data_card.md, ARCHITECTURE.md
reports/        đầu ra sinh tự động: data_quality.md, qc/*.csv, data_capture.csv, weather_groups.csv, fire_groups.csv, q4_matchability.csv, cross_source.csv, cams_check.csv, missingness.md, missingness/, q1_cycles.md, q1/, q2_weather.md, q2/, q4_holidays.md, q4/, q6_exceedance.md, q6/, timestamp_check.csv, figures/
references/     văn bản gốc (WHO 2021, Thông tư BTNMT): không commit, nguồn tải ghi trong data card
data/           raw / interim / processed / external (không commit, trừ external/)
```

## 🚀 Chạy lại từ đầu

> 📋 Các lệnh dưới đây xếp theo thứ tự phụ thuộc, chạy lần lượt từ trên xuống. Chi tiết về key và lưu ý: [`docs/onboarding.md`](docs/onboarding.md), mục 7.2.

```bash
python -m pip install -r requirements-dev.txt   # runtime (requirements.txt) + pytest, scipy, matplotlib, scikit-learn, joblib
python -m pip install -e .            # cài lệnh aqp; thêm ".[cds]" nếu cần ERA5 từ CDS
cp .env.example .env                  # điền OPENAQ_API_KEY, FIRMS_MAP_KEY, CDSAPI_URL/KEY

# 1. Thu thập (raw, bất biến)
aqp ingest openaq-locations      # metadata toàn VN (cần key)
aqp ingest openaq-archive --hanoi  # mọi trạm chuẩn trong khung Hà Nội
aqp transform build-hourly       # raw -> data/interim/openaq_hourly.parquet, stations.csv (bước sau cần)
aqp ingest openaq-periods        # kỳ đo theo API, làm bằng chứng cho nhãn thời gian (cần key)
aqp profile timestamps           # chặn: lỗi nếu một bản ghi trái quy ước đã khai báo
aqp ingest weather               # đọc data/interim/stations.csv
aqp ingest cams
aqp ingest firms-area
aqp ingest era5-blh              # lớp biên 2024 từ Copernicus CDS (pip install -e ".[cds]", key + licence)

# 2. Làm sạch
aqp transform qc                 # -> data/processed/hourly_qc.parquet + reports/data_quality.md
aqp transform daily              # -> data/processed/daily.parquet (ngày giờ VN, >= 18/24 giờ)
aqp transform weather            # -> data/processed/weather_hourly.parquet (lấp lớp biên 1–6/2024 từ CDS)
aqp transform fires              # -> data/processed/fire_points.parquet, fire_days.parquet
aqp profile capture              # -> reports/data_capture.csv

# 3. Tích hợp
aqp integrate features           # -> data/processed/features_hourly.parquet (trạm × giờ)
aqp integrate features-daily     # -> data/processed/features_daily.parquet (trạm × ngày) + reports/weather_groups.csv, fire_groups.csv
aqp profile matchability         # -> reports/q4_matchability.csv (Q4: số ngày đối chứng; không đọc giá trị PM2.5)
aqp profile cross-source         # -> reports/cross_source.csv, cams_check.csv
aqp profile missingness          # -> reports/missingness.md, missingness/*.csv (chỗ trống theo từng trạm)
aqp ingest history               # -> data/extension/raw/ (thời tiết và điểm cháy 2016 – 10/2022; tách khỏi khung nghiên cứu)
aqp transform history-qc         # -> data/extension/processed/{hourly_qc,daily}.parquet, reports/history/*.csv
aqp integrate history-features   # -> data/extension/processed/features_daily.parquet (thời tiết, điểm cháy)
aqp analysis q1                  # -> reports/q1_cycles.md, q1/*.csv, figures/q1_*.png (biểu đồ cần ".[analysis]")
aqp analysis q2                  # -> reports/q2_weather.md, q2/*.csv, figures/q2_*.png (biểu đồ cần ".[analysis]")
aqp analysis q3                  # đốt sinh khối: tương quan trễ với điểm cháy đầu gió -> reports/q3_fires.md, q3/*.csv (khoảng 3 phút)
aqp analysis q4                  # -> reports/q4_holidays.md, q4/*.csv, figures/q4_effects.png (khoảng 10 phút)
aqp analysis q4m-precision       # Q4M bước 1: độ chính xác từ đợt placebo (ghi nhật ký trước bước 2)
aqp analysis q4m                 # Q4M bước 2: Tết nhiều năm ở Đại sứ quán -> reports/q4m_tet_years.md
aqp analysis deweathering        # phần ML: thời tiết dự đoán PM2.5 ở Đại sứ quán -> reports/deweathering.md (khoảng 2 phút)
aqp analysis deweathering-eval   # phần ML, đánh giá bổ sung: nested CV, M2 so với Ridge, sai số theo µg/m³ -> reports/deweathering_eval.md (khoảng 10 phút)
aqp analysis all-tests           # mọi kiểm định + hiệu chỉnh Benjamini–Hochberg + tiêu chí thành công -> reports/all_tests.md (chạy sau cùng)
aqp analysis method-check        # ghép và deweathering trên cùng các đợt không có sự kiện -> reports/method_check.md (vài phút)
aqp analysis activity-check      # NO₂, CO có giảm trong các đợt của Q4 không -> reports/activity_check.md (sau q4)
aqp analysis covid-check         # ngày Covid-19 cho Q4M và deweathering, giãn cách làm đối chứng dương -> reports/covid_check.md
aqp analysis panel-check         # Q1, Q6 khi nhóm trạm cố định hoặc đã khử hiệu ứng trạm -> reports/panel_check.md (vài giây)
aqp analysis multivariate        # thời tiết nhiều biến: Spearman, độ dốc theo thông gió, hồi quy kèm VIF -> reports/multivariate.md
aqp analysis exceedance-weather  # tỷ lệ ngày > 50 µg/m³ theo mùa × gió × lớp biên, làm cơ sở cảnh báo -> reports/exceedance_weather.md
aqp analysis descriptive         # phân bố, Bland–Altman giữa hai nguồn, xu hướng ở Đại sứ quán -> reports/descriptive.md, figures/descriptive_*.png
aqp analysis missing-bounds      # tỷ lệ vượt ngưỡng của Q6 khi tính đến ngày thiếu: trọng số lịch, theo thời tiết, cận -> reports/missing_bounds.md
aqp ingest cams-eac4             # cho bước sau (key CDS, chấp nhận licence EAC4 trên ADS)
aqp analysis clean-days-check    # sáu ngày sạch đơn lẻ so với CAMS EAC4, số trước/sau Q11 -> reports/clean_days_check.md
aqp analysis night-blh           # lớp biên ban đêm: Spearman, hồi quy, Q2 phụ, tỷ lệ vượt 50 theo gió × lớp biên đêm, bảng khuyến nghị -> reports/night_blh.md
aqp analysis q6                  # -> reports/q6_exceedance.md, q6/*.csv, figures/q6_exceedance.png
aqp analysis synthesis           # trả lời câu hỏi chính -> reports/synthesis.md (chạy sau cùng: đọc kết quả của mọi phân tích trên)

# 4. Kiểm thử
python -m pytest -q                   # test cần dữ liệu tự skip khi không có data/ (CI)
```

> 💡 **Không cài package:** `PYTHONPATH=src python -m aqp <stage> <step>`.
>
> 📁 **Thư mục dữ liệu khác:** `--data-dir` hoặc `AQP_DATA_DIR`. **Thư mục báo cáo:** `AQP_REPORTS_DIR`.

## 🐳 Chạy bằng Docker

```bash
docker compose build                                   # image aqp:latest (runtime) và aqp:test
docker compose run --rm pipeline transform qc          # mọi lệnh aqp; ./data -> /data, ./reports -> /app/reports
docker compose run --rm pipeline ingest openaq-archive --hanoi
# pytest trong container. Image test chưa chứa data/external và platform/ nên phải mount; test cần dữ liệu tự skip
docker compose run --rm -v "${PWD}/data/external:/app/data/external:ro" -v "${PWD}/platform:/app/platform:ro" test
```

> 🔒 Image **không chứa** `data/` hay `.env` (xem `.dockerignore`). Key được Compose đọc từ `.env` trên máy lúc chạy (CI: biến môi trường).

## 📌 Quy ước

- 🕒 Mọi bảng đã xử lý dùng `utc` = **đầu** giờ đo. Ý nghĩa mốc thời gian của một nguồn mới phải được kiểm với tài liệu hoặc API của nguồn **trước khi** xây bước sau (data card mục 3d).
- 🚫 `data/raw/` không bao giờ bị sửa. **Mọi phân tích đọc từ `data/processed/hourly_qc.parquet`**, không đọc raw.
- 📊 Phân tích chính dùng `qc_level != "invalid"`; sensitivity analysis chỉ dùng `qc_level == "ok"`.
- 🧪 Mỗi lỗi dữ liệu mới phát hiện → thêm một quy tắc vào `src/aqp/transform/qc.py` **và** một test vào `tests/`.
- 🔍 Kết quả QC (số giờ bị gắn cờ, kiểm chứng trên lỗi đã biết, vấn đề còn mở): `reports/data_quality.md`.
- 🗺️ Thêm/xóa module → cập nhật `docs/ARCHITECTURE.md` trong cùng lần thay đổi (test sẽ fail nếu quên).
