# Kiến trúc hệ thống — AQ Platform

> **File sống:** cập nhật trong cùng lần thay đổi với code (thêm/xóa script, đổi input/output, thêm nguồn dữ liệu, chốt công nghệ).
> Test `tests/unit/test_architecture.py` sẽ **fail** nếu có module trong `src/aqp/`, `platform/` hoặc `tests/` mà file này không nhắc tới, hoặc nếu đường dẫn cũ (`analysis/...`) quay lại.
> Sơ đồ viết bằng Mermaid (xem trên GitHub hoặc VS Code với extension *Markdown Preview Mermaid Support*).

**Cập nhật lần cuối:** 2026-11-27 (lần 18) · Chú thích: 🟩 đã chạy được · ⬜ kế hoạch (chưa có code)

---

## 1. Toàn cảnh: nền tảng và phân tích trong một repository

`platform/` dựng nền tảng Lambda trên toàn kho OpenAQ; `src/aqp/` phân tích tập con Hà Nội.
Hiện tại phần phân tích **chưa** đọc từ nền tảng mà tự thu thập trực tiếp từ S3 (đường 🟩 bên dưới); khi lớp `curated` của nền tảng sẵn sàng thì đổi nguồn vào.

```mermaid
flowchart LR
    subgraph SRC["Nguồn bên ngoài"]
        S3[("OpenAQ S3 archive<br/>csv.gz theo trạm/ngày")]
        API["OpenAQ v3 API<br/>(metadata, live)"]
        METEO["Open-Meteo ERA5<br/>(thời tiết)"]
        CDS["Copernicus CDS<br/>(ERA5 gốc, lấp lớp biên)"]
        FIRMS["NASA FIRMS<br/>(điểm cháy)"]
        CAMS["CAMS<br/>(PM2.5 model, chỉ đối chiếu)"]
    end

    subgraph BD["platform/ — Lambda"]
        LAND[("Bronze /aq/landing<br/>csv.gz bất biến<br/>SeaweedFS (S3 API, s3a://)")]
        COMP["Spark compaction<br/>+ catalog"]
        CUR[("Silver /aq/curated<br/>Parquet, UTC, µg/m³")]
        BV["Spark batch views"]
        POLL["Live poller"] --> KAFKA[["Kafka ×3"]]
        KAFKA --> SPEED["Structured Streaming<br/>(speed layer)"]
        SPEED --> REDIS[("Redis<br/>alert, speed view")]
        LAND --> COMP --> CUR --> BV
    end

    subgraph DS["src/aqp/ — phân tích Hà Nội"]
        COLLECT["ingest/"]
        RAW[("data/raw<br/>bất biến")]
        CLEAN["transform/<br/>build_hourly → qc → daily<br/>weather (ERA5 + lớp biên CDS)"]
        QC[("data/processed/<br/>hourly_qc.parquet<br/>SOURCE OF TRUTH")]
        INTEG["integrate/features.py (DuckDB)<br/>ghép thời tiết, cháy, lịch"]
        ANA["analysis/<br/>EDA, bootstrap, deweather"]
        REPORT["docs/, reports/<br/>problem.md, báo cáo"]
        COLLECT --> RAW --> CLEAN --> QC --> INTEG --> ANA --> REPORT
    end

    INV["ingest/openaq_inventory.py<br/>kiểm kê châu Á (không tải nội dung)<br/>chuyển sang platform/ khi dựng"]
    S3 --> INV
    DASH["dashboard/<br/>Streamlit (chung)"]

    S3 --> COLLECT
    API --> COLLECT
    METEO -.-> COLLECT
    CDS -.-> COLLECT
    FIRMS -.-> COLLECT
    CAMS -.-> COLLECT
    S3 -.-> LAND
    API -.-> POLL
    CUR -. "thay nguồn khi sẵn sàng" .-> CLEAN
    CLEAN -. "quy tắc QC đưa ngược lại" .-> COMP
    QC -. "export (DuckDB)" .-> DASH
    BV -.-> DASH
    REDIS -.-> DASH

    classDef done fill:#d8f3dc,stroke:#2d6a4f,color:#1b4332
    classDef plan fill:#f1f3f5,stroke:#adb5bd,stroke-dasharray:4 3,color:#495057
    class S3,API,COLLECT,RAW,CLEAN,QC,INV,METEO,CDS,FIRMS,CAMS,INTEG done
    class LAND,COMP,CUR,BV,POLL,KAFKA,SPEED,REDIS,ANA,REPORT,DASH plan
```

---

## 2. Pipeline phân tích hiện tại (chi tiết file)

```mermaid
flowchart TD
    S3[("OpenAQ S3<br/>public, không cần key")] -->|openaq_archive.py| RAWAQ[("data/raw/openaq/<br/>locationid=*/year=*/month=*/*.csv.gz")]
    API["OpenAQ v3 API<br/>OPENAQ_API_KEY trong .env"] -->|openaq_locations.py| META[("data/raw/openaq_meta/<br/>locations_vn.json")]

    RAWAQ -->|coverage.py| COV[("data/interim/<br/>coverage_yearly.csv<br/>coverage_monthly.csv")]
    COV --> GO["Kiểm tra khả thi<br/>GO/NO-GO"]

    RAWAQ --> BH["build_hourly.py<br/>B1 khung thời gian · B2 chỉ Hà Nội<br/>B3 trùng lặp · B4 mã -999/-9999<br/>B5 gộp theo giờ"]
    META --> BH
    BH --> HOURLY[("data/interim/<br/>openaq_hourly.parquet<br/>stations.csv<br/>build_steps.csv")]

    HOURLY --> QCPY["qc.py<br/>Q1–Q8 → qc_level ok/suspect/invalid<br/>không xóa dòng nào"]
    QCPY --> QCT[("data/processed/<br/>hourly_qc.parquet")]
    QCPY --> DQ["reports/data_quality.md<br/>reports/qc/*.csv<br/>(sinh tự động)"]

    QCT --> TEST{{"pytest tests/<br/>data contract"}}
    QCT --> CAP["capture.py<br/>validity, data capture, tầng trạm"] --> CAPF[("reports/<br/>data_capture.csv")]
    QCT --> DAY["daily.py<br/>D1 ngày giờ VN · D3 ≥ 18/24 giờ dùng được"] --> DAYT[("data/processed/<br/>daily.parquet")]
    ZONE[("data/external/<br/>station_zone.csv<br/>lập tay, có nguồn")]
    WRAW[("data/raw/weather/<br/>era5_*.json, manifest.csv<br/>cds/era5_blh_2024-*.nc")] --> WX["weather.py<br/>W1 khung theo UTC · W2 kiểm đơn vị<br/>W3 lấp lớp biên 1–6/2024 từ CDS"]
    WX --> WXT[("data/processed/<br/>weather_hourly.parquet")]
    FRAW[("data/raw/firms_area/<br/>VIIRS + MODIS, SP/NRT")] --> FX["fires.py<br/>F3 điểm dùng được · F4 ngày S-NPP mất tín hiệu<br/>F5 khoảng cách, góc · F6 vùng"]
    FX --> FXT[("data/processed/<br/>fire_points.parquet<br/>fire_days.parquet")]
    QCT --> INT["integrate/features.py (DuckDB)<br/>I1 khung = số đo · I2 thời tiết · I3 CAMS cột riêng<br/>I4 cháy 24 giờ, phía đầu gió · I5 thiếu = NULL · I6 lịch"]
    WXT --> INT
    FXT --> INT
    ZONE --> INT
    EVT[("data/external/<br/>events.csv")] --> INT
    INT --> FEAT[("data/processed/<br/>features_hourly.parquet")]
    DAYT --> DF["integrate/features_daily.py<br/>DF1 ngày có PM2.5 · DF2 thời tiết đủ 24 giờ<br/>DF3 nhóm thời tiết · DF4 cháy theo ngày · DF5 lịch"]
    WXT --> DF
    FEAT --> DF
    FXT --> DF
    DF --> DFT[("data/processed/<br/>features_daily.parquet")]
    DF --> WG["reports/weather_groups.csv<br/>ngưỡng nhóm thời tiết (sinh tự động)"]
    QCT --> NEXT["⬜ Phân tích<br/>đọc DUY NHẤT từ data/processed"]
    DAYT --> NEXT
    FEAT --> NEXT
    DFT --> NEXT

    classDef done fill:#d8f3dc,stroke:#2d6a4f,color:#1b4332
    classDef plan fill:#f1f3f5,stroke:#adb5bd,stroke-dasharray:4 3,color:#495057
    class S3,API,RAWAQ,META,COV,GO,BH,HOURLY,QCPY,QCT,DQ,TEST,CAP,CAPF,DAY,DAYT,ZONE,WRAW,WX,WXT,FRAW,FX,FXT,INT,EVT,FEAT,DF,DFT,WG done
    class NEXT plan
```

---

## 3. Danh mục thành phần

| Thành phần | Script / vị trí | Đọc | Ghi | Trạng thái |
|---|---|---|---|---|
| Tải kho OpenAQ | `src/aqp/ingest/openaq_archive.py` (`aqp ingest openaq-archive --hanoi`: mọi trạm chuẩn trong khung Hà Nội, lấy từ metadata) | S3 `openaq-data-archive`, `locations_vn.json` | `data/raw/openaq/` | 🟩 (38 trạm từ 2026-11-26) |
| Metadata trạm | `src/aqp/ingest/openaq_locations.py` | OpenAQ v3 API, `iso=VN` (không dùng bán kính) | `data/raw/openaq_meta/locations_vn.json` (`locations_hanoi.json` cũ giữ lại, không dùng) | 🟩 |
| Độ phủ (kiểm tra khả thi) | `src/aqp/profiling/coverage.py` | `data/raw/openaq/` | `data/interim/coverage_*.csv` | 🟩 |
| Stage 1: raw → giờ | `src/aqp/transform/build_hourly.py` | raw + metadata | `data/interim/openaq_hourly.parquet`, `stations.csv`, `build_steps.csv` | 🟩 |
| Stage 2: QC | `src/aqp/transform/qc.py` | `data/interim/*` | `data/processed/hourly_qc.parquet`, `reports/data_quality.md`, `reports/qc/*.csv` | 🟩 |
| Stage 3: giờ → ngày | `src/aqp/transform/daily.py` (`aqp transform daily`) | `hourly_qc.parquet` | `data/processed/daily.parquet` (trạm × chất × ngày giờ VN; `value` chỉ có khi ≥ 18/24 giờ `!= invalid`, `value_ok` cho sensitivity) | 🟩 (33.778 trạm-ngày; PM2.5 5.896 ngày hợp lệ) |
| Kiểm tra bảng ngày | `tests/data/test_daily.py` | `daily.parquet`, `hourly_qc.parquet` | — (quy tắc 18 giờ, ngày theo giờ VN, giờ invalid không vào trung bình, khớp tổng với bảng giờ) | 🟩 |
| Stage 3b: bảng thời tiết | `src/aqp/transform/weather.py` (`aqp transform weather`) | `data/raw/weather/era5_<id>.json`, `manifest.csv`, `data/raw/weather/cds/*.nc` | `data/processed/weather_hourly.parquet` (trạm × giờ UTC trong khung nghiên cứu; 10 biến ERA5 giữ đơn vị gốc, gió là m/s; `blh_source` = `open-meteo` / `cds`) | 🟩 (1.332.432 dòng = 38 trạm × 35.064 giờ; 165.984 giờ lớp biên lấy từ CDS = toàn bộ 1–6/2024; không còn ô trống) |
| Quy tắc bảng thời tiết | `tests/unit/test_weather.py` | — (không cần dữ liệu) | — (kiểm đơn vị, giờ UTC, khung giờ, lấp đúng ô ERA5 của trạm, không sửa input) | 🟩 |
| Kiểm tra bảng thời tiết | `tests/data/test_weather_hourly.py` | `weather_hourly.parquet`, `hourly_qc.parquet`, file CDS gốc | — (mỗi trạm đủ 35.064 giờ, CDS lấp đúng 1–6/2024 và đúng giá trị gốc, khoảng vật lý, gió là m/s, 6 ô lưới) | 🟩 |
| Vùng trạm | `data/external/station_zone.csv` (lập tay, có cột nguồn) | tên/địa chỉ trạm + tọa độ; 12 quận trước 1/7/2025 | — (Q5, Q7) | 🟩 38 trạm: 25 nội thành, 13 ngoại thành |
| Kiểm tra lịch sự kiện | `tests/data/test_events.py` | `events.csv` (trong git, chạy cả khi không có data) | — (cột, vai trò, khoảng ngày không chồng nhau, mùng 1 nằm trong Tết, ngày làm bù là cuối tuần ngoài kỳ nghỉ) | 🟩 |
| Kiểm tra vùng trạm | `tests/data/test_station_zone.py` | `station_zone.csv`, `stations.csv` | — (đủ trạm, vùng khớp quận, khớp kiểm chéo theo khoảng cách) | 🟩 |
| Data capture, tầng trạm | `src/aqp/profiling/capture.py` | `hourly_qc.parquet`, giai đoạn chính 2/2024–1/2025 | `reports/data_capture.csv` | 🟩 |
| Data contract | `tests/data/test_data_contract.py` (skip khi không có `data/`) | `hourly_qc.parquet`, `stations.csv`, `reports/qc/qc_rules.csv` | — | 🟩 |
| Kiểm tra đủ trạm | `tests/data/test_station_coverage.py` | `locations_vn.json`, `data/raw/openaq/`, `config.HANOI_BBOX` | — | 🟩 |
| Kiểm tra file này | `tests/unit/test_architecture.py` | `docs/ARCHITECTURE.md`, `README.md`, `src/aqp/`, `platform/`, `tests/` | — | 🟩 |
| Cấu hình chung | `src/aqp/config.py` | biến môi trường (`AQP_DATA_DIR`, `AQP_REPORTS_DIR`, key), `.env` khi chạy local | — (khung thời gian, giai đoạn chính `MAIN_START`/`MAIN_END`, `HANOI_BBOX`, đường dẫn, secret) | 🟩 |
| HTTP có retry + rate limit | `src/aqp/http.py`: chỉ retry 408/425/429/5xx/lỗi mạng; chờ theo `Retry-After` / `X-Ratelimit-Reset`, nếu không có thì backoff + jitter (tối đa 300 s); log mọi 429 (không lộ URL chứa key); `RateLimiter` (token bucket dùng chung, dừng khi `X-Ratelimit-Remaining: 0`) | — | — | 🟩 |
| Kiểm tra chính sách HTTP | `tests/unit/test_http.py` | — (không cần mạng) | — | 🟩 |
| CLI | `src/aqp/cli.py` (`aqp <stage> <step>`, cài bằng `pip install -e .`) | `--data-dir` / `AQP_DATA_DIR` | — | 🟩 |
| Kiểm tra tính di động | `tests/unit/test_portability.py` | mọi `to_csv` / `write_text` trong `src/` | — (bắt buộc ghi LF để Windows và container cho ra file giống hệt từng byte) | 🟩 |
| Container | `Dockerfile` (target `runtime`: entrypoint `aqp`, user không phải root; target `test`: pytest), `compose.yaml` (service `pipeline`, `test`), `.dockerignore` | volume `./data` → `/data`; `./reports` → `/app/reports`; key truyền lúc chạy qua `${...}` | image `aqp:latest` (442 MB), `aqp:test` (694 MB) | 🟩 (2026-11-26: báo cáo QC giống hệt từng byte giữa Windows và container; bảng QC 678.369 dòng giống hệt) |
| Thời tiết | `src/aqp/ingest/weather.py` | Open-Meteo ERA5 (38 trạm → 6 ô lưới, theo giờ) | `data/raw/weather/era5_<id>.json`, `manifest.csv` | 🟩 (lớp biên 1–6/2024 trống trên Open-Meteo; lấp ở `transform/weather.py`) |
| Lớp biên từ CDS | `src/aqp/ingest/era5_blh_cds.py` (cần `pip install -e ".[cds]"`) | Copernicus CDS `reanalysis-era5-single-levels`, `boundary_layer_height`, cả năm 2024, vùng 20,5–21,5°N × 105,5–106,25°E (key trong `.env`) | `data/raw/weather/cds/era5_blh_2024-<MM>[-<MM>...].nc` (tên file liệt kê các tháng bên trong); `--check` so với Open-Meteo trên 7–12/2024 | 🟩 12/12 tháng; CDS khớp Open-Meteo trên 7–12/2024 (4.416 giờ × 6 ô): r = 0,99999, bias ≤ 0,06 m, chênh tuyệt đối trung bình 1,24 m, lớn nhất 2,5 m (Open-Meteo làm tròn 5 m); CDS lấp đúng 4.368 giờ/ô, không còn giờ nào thiếu (kiểm 2026-11-27). `--check` đọc bằng `open_cds()` (`xr.concat`, không cần `dask`; sửa 2026-11-27) |
| Kiểm tra key của kho S3 | `tests/unit/test_openaq_archive.py` | — (không cần mạng) | — (key lấy từ danh sách S3 là dữ liệu không tin cậy: key lạ, `../`, đường dẫn tuyệt đối bị từ chối, không thành file ngoài `data/`) | 🟩 |
| Kiểm tra job tải ERA5 | `tests/unit/test_era5_blh.py` | — (không cần mạng) | — (gộp tháng thiếu, lock, đọc tháng từ tên file; đọc chung file tháng + file gộp mà không cần `dask`; từ chối file trùng giờ) | 🟩 |
| Điểm cháy (chính) | `src/aqp/ingest/firms_area.py` | NASA FIRMS area API, khung 100–111°E × 16–26°N, VIIRS-SNPP + MODIS, SP rồi NRT sau ngày SP kết thúc (key trong `.env`) | `data/raw/firms_area/<sensor>/<SOURCE>_<ngày>.csv` (mỗi file 5 ngày) | 🟩 (294 + 294 file, 103 MB; VIIRS 1,06 triệu điểm, MODIS 0,27 triệu; S-NPP mất tín hiệu: kiểm tra mẫu 2026-11-24 thấy 3 đợt; quét toàn bộ trong `transform/fires.py` thấy 39 ngày) |
| Điểm cháy (đối chiếu) | `src/aqp/ingest/firms_country.py` | NASA FIRMS, CSV năm: VN, Lào, Trung Quốc | `data/raw/firms/<sensor>/<year>/`, `manifest.csv` | 🟩 chỉ dùng kiểm chứng; không ghép với khung (cắt quốc gia ≠ cắt khung, lệch 23 %) |
| CAMS (đối chiếu) | `src/aqp/ingest/cams.py` | Open-Meteo Air Quality, `cams_global` | `data/raw/cams/cams_hanoi.json` | 🟩 |
| Lịch sự kiện | `data/external/events.csv` (lập tay, có nguồn; cột `role` analysis/exclude, `makeup_workdays`) | báo chí trích thông báo của cơ quan nhà nước | — | 🟩 (Tết 2023–2026, 27/4–1/5/2024; 18/4/2024 và 1/1/2025 chỉ để loại trừ) |
| Ngưỡng chất lượng không khí | `data/external/thresholds.csv` (lập tay từ văn bản gốc trong `references/`) | WHO 2021 Table 0.1; QCVN 05:2023/BTNMT | — (Q6) | 🟩 WHO (29 dòng, có số trang) · 🟩 QCVN 05:2023 Bảng 1 (15 dòng, có `valid_from`/`valid_to`: PM2.5 24 giờ 50 → 45 µg/Nm³ từ 01/01/2026) |
| Stage 3c: làm sạch điểm cháy | `src/aqp/transform/fires.py` (`aqp transform fires`; đọc CSV bằng DuckDB) | `data/raw/firms_area/<sensor>/*.csv` | `data/processed/fire_points.parquet` (mỗi điểm: cảm biến, SP/NRT, `utc`, độ tin cậy l/n/h, `usable`, `dist_km`, `bearing_deg` từ `HANOI_CENTER`, `within_300km`, `region` = `rrd` / `north_mountains` / `other`), `fire_days.parquet` (mỗi ngày UTC: số điểm từng cảm biến, `snpp_missing`) | 🟩 (1.329.852 điểm, 0 trùng; VIIRS dùng được 943.259; **39 ngày S-NPP mất tín hiệu**, gồm 3 đợt trong giai đoạn chính: 30/5–3/6, 10–15/7, 24–27/7/2024) |
| Quy tắc làm sạch điểm cháy | `tests/unit/test_fires.py` | — (không cần dữ liệu) | — (vùng của các địa danh đã biết, góc và khoảng cách, luật F4) | 🟩 |
| Stage 4: bảng tích hợp | `src/aqp/integrate/features.py` (`aqp integrate features`; SQL trên DuckDB) | `hourly_qc.parquet`, `weather_hourly.parquet`, `fire_points.parquet`, `fire_days.parquet`, `data/raw/cams/cams_hanoi.json`, `station_zone.csv`, `events.csv` | `data/processed/features_hourly.parquet` (trạm × giờ UTC có số đo; 6 chất dạng cột + `<chất>_qc`; 11 cột thời tiết; `pm25_cams`; `fires_<vùng>[_up]_24h` cho `rrd`, `north_mountains`, `r300`; `fire_missing`; `local_time`, `local_date`, `local_hour`, `dow`, `season`, `season2`, `event`, `workday`, `rush_hour`) | 🟩 (174.951 dòng = đúng số trạm-giờ của bảng QC, 44 cột; 0 dòng thiếu thời tiết, vùng hay CAMS; kiểm chéo độc lập bằng pandas: 36/36 khớp) |
| Quy tắc bảng tích hợp | `tests/unit/test_features.py` | — (dữ liệu tự tạo 3 ngày) | — (khung = số đo, CAMS không ghi đè, cửa sổ 24 giờ, phía đầu gió, ngày mất tín hiệu là NULL chứ không phải 0, lịch, `utc` giữ múi giờ) | 🟩 |
| Kiểm tra bảng tích hợp | `tests/data/test_features_hourly.py` | `features_hourly.parquet`, `hourly_qc.parquet`, `fire_*.parquet` | — (đủ trạm-giờ, giá trị và cờ QC không đổi, đủ thời tiết, NULL đúng khi thiếu, các ngày mất tín hiệu đã biết, Tết 2025) | 🟩 |
| Stage 4b: bảng theo ngày | `src/aqp/integrate/features_daily.py` (`aqp integrate features-daily`) | `daily.parquet` (PM2.5), `weather_hourly.parquet` (đủ 24 giờ), `features_hourly.parquet` (lịch, vùng), dữ liệu cháy qua các hàm của `integrate/features.py` | `data/processed/features_daily.parquet` (trạm × ngày giờ VN có PM2.5: PM2.5 ngày; gió, hướng gió vector, độ ổn định hướng, mưa, lớp biên 9–17 giờ; nhóm thời tiết mục 2.3 của `docs/problem.md` và các nhóm sensitivity; số điểm cháy theo ngày, NULL khi `fire_missing`; lịch), `reports/weather_groups.csv` (ngưỡng tercile và trung vị theo mùa) | 🟩 (8.341 trạm-ngày, 5.896 ngày hợp lệ, 38 trạm, 32 cột; ngưỡng tính trên 13.908 trạm-ngày của giai đoạn chính; 52 ngày `fire_missing` = 39 ngày mất tín hiệu + 13 đợt, vì mỗi đợt chạm thêm một ngày giờ VN) |
| Quy tắc bảng theo ngày | `tests/unit/test_features_daily.py` | — (dữ liệu tự tạo 2 ngày) | — (ngày giờ VN đủ 24 giờ, hướng gió trung bình vector, làm tròn mưa, lớp biên 9–17 giờ, ngưỡng chỉ lấy từ giai đoạn chính, giá trị đúng bằng ngưỡng vào nhóm dưới, góc phần tư, cháy theo ngày giờ VN, ngày mất tín hiệu là NULL, mọi phép ghép phải tìm thấy dòng) | 🟩 |
| Kiểm tra bảng theo ngày | `tests/data/test_features_daily_table.py` | `features_daily.parquet`, `daily.parquet`, `weather_hourly.parquet`, `features_hourly.parquet`, `fire_days.parquet`, `reports/weather_groups.csv` | — (đúng các trạm-ngày PM2.5; thời tiết và ngưỡng tính lại bằng cách thứ hai; nhóm khớp ngưỡng; cháy bằng cửa sổ 24 giờ lúc 23 giờ; lịch khớp bảng giờ) | 🟩 |
| Phân tích | `src/aqp/analysis/` | `data/processed/` | `reports/figures/` | ⬜ |
| Export cho dashboard | `export_serving.py` (vị trí chưa chốt) | `hourly_qc.parquet` | file DuckDB, các bảng gộp ngày/tháng | ⬜ |
| Dashboard | `dashboard/` | DuckDB (phân tích); batch view + Redis (nền tảng) | — | ⬜ |
| Kiểm kê kho S3 châu Á | `src/aqp/ingest/openaq_inventory.py` (phục vụ nền tảng; chuyển sang `platform/` khi dựng) | OpenAQ v3 API (20 nước), S3 LIST (chỉ key + kích thước) | `data/raw/openaq_meta/locations_asia.json`, `data/interim/s3_inventory_asia.parquet`, `s3_inventory_asia_summary.csv` | 🟩 |
| Nền tảng Lambda | `platform/` | S3, API live | SeaweedFS (S3 API), Kafka, Redis | ⬜ |

Dữ liệu raw khác đang có nhưng **chưa** đi vào pipeline: `data/raw/odmekong/historical_air_quality_2021_en.csv`; `data/raw/embassy_wayback/` (rỗng).

---

## 4. Nguyên tắc kiến trúc

1. **`data/raw/` bất biến.** Script thu thập bỏ qua file đã có; không script nào ghi đè raw.
2. **Một nguồn sự thật cho phân tích:** `data/processed/hourly_qc.parquet` cho số đo, và các bảng dẫn xuất cùng thư mục (`daily.parquet`, `weather_hourly.parquet` cho thời tiết). Không đọc raw trong phân tích.
3. **Không xóa, chỉ gắn cờ:** QC thêm `qc_level` + `qc_reasons`; phân tích chính dùng `!= invalid`, sensitivity dùng `== ok`.
4. **Mọi thứ sinh lại được:** báo cáo QC và (sau này) DB dashboard đều là *đầu ra* của pipeline, sửa bằng cách chạy lại, không sửa tay.
5. **Database là serving layer, không phải nguồn gốc** (quyết định 2026-11-24): khi dựng dashboard thì export từ Parquet sang DuckDB, kèm test đối chiếu số dòng và trung bình tháng. Phía nền tảng, serving đã chốt là Redis (speed view) + DuckDB đọc Parquet (batch view); PostgreSQL/TimescaleDB đã cân nhắc và loại (2026-11-24: dữ liệu batch view nhỏ, chỉ đọc, RAM máy đã chật). Lưu trữ đã chốt SeaweedFS (2026-11-27) nên DuckDB đọc batch view thẳng qua `httpfs` (`URL_STYLE 'path'`, đã chạy trong spike). Nếu sau này quay về HDFS: DuckDB có community extension `hdfs` (chưa thử).
6. **Mỗi lỗi dữ liệu → một quy tắc trong `qc.py` + một test.**
7. **Chạy được trong container** (mục tiêu 2026-11-26): đường dẫn I/O lấy từ biến môi trường, không suy ra từ vị trí file nguồn; image không chứa dữ liệu lẫn `.env`; dependency runtime pin trong `requirements.txt` (dev/phân tích trong `requirements-dev.txt`).

---

## 5. Vấn đề còn mở

| Vấn đề | Phương án | Cách quyết |
|---|---|---|
| Phạm vi dữ liệu của nền tảng | **OpenAQ châu Á, 20 nước**: đã đo 5,33 triệu file, 5,19 GB gz (khoảng 100 GB giải nén), file trung vị 720 B; khung 11/2022–10/2026: 3,41 triệu file, 3,69 GB. Phần phân tích giữ Hà Nội | Số đo đủ biện minh Spark và bài toán small files. Còn chọn: toàn kho hay chỉ khung 11/2022–10/2026. Lưu lượng live thấp (vài bản ghi/giây). **Loại Sensor.Community** (đo 2026-11-25: 9.646 bản ghi bụi/5 phút, chỉ 52 cảm biến ở 20 nước châu Á = 0,5 %, VN = 2) → Kafka chỉ nhận OpenAQ live; chứng minh tải bằng benchmark phát lại dữ liệu lịch sử (ghi rõ là benchmark) |
| Lưu trữ master dataset của nền tảng | ✅ **Đã chốt 2026-11-27: SeaweedFS** (S3 API, 4 volume server, replication `002`, bật `[master.maintenance]` để tự chạy `volume.fix.replication`). Đã loại: HDFS (NameNode nặng với small files, lệch hướng Lakehouse; vẫn so sánh trên giấy trong báo cáo), MinIO (archived, image bị gỡ khỏi Docker Hub), Garage (S3 API không đầy đủ), Ozone (nặng) | Spike SeaweedFS + Spark qua 4/4 tiêu chí (nhật ký 2026-11-27). Đường dẫn lưu trữ là tham số cấu hình để quay về HDFS được |
| Đặt tên tầng dữ liệu | Bronze/Silver/Gold ↔ `data/raw` / `data/interim` / `data/processed` | Áp dụng khi dựng `platform/` |
| Bật/tắt dịch vụ | Docker Compose profiles `batch` / `stream` / `dashboard`, thêm vào `compose.yaml` hiện có (service `pipeline` là job chạy một lần, không có profile) | Áp dụng khi dựng `platform/` |
| CI/CD (dời lại 2026-11-27) | CI chỉ chạy được test đơn vị và việc build image, vì test dữ liệu cần `data/` nên bị skip; lợi ích nhỏ khi một người phát triển và luôn chạy `pytest` trên máy. Khi lên GitHub: một workflow build target `test` của `Dockerfile`. CD: chưa có gì để deploy | Thêm CI khi có remote; nếu muốn CI kiểm được dữ liệu thì cần bộ dữ liệu mẫu nhỏ trong `tests/fixtures/`. Chốt CD khi dựng dashboard |
| Thư viện `[cds]` trong container | Đã pin (`cdsapi` 0.7.7, `xarray` 2026.9.0, `netCDF4` 1.7.5.1.post1) nhưng chưa có trong image runtime: bước CDS chạy trên máy | Thêm build arg hoặc target `cds` nếu cần chạy bước này trong container |

## 6. Nhật ký thay đổi kiến trúc

| Ngày | Thay đổi |
|---|---|
| 2026-11-24 | Tạo file. Đã có: collect (S3, API metadata), coverage, build_hourly, qc (Q1–Q8), data contract test. Chốt: Parquet là source of truth, DB chỉ là serving layer khi có dashboard. |
| 2026-11-24 | Serving của nền tảng: giữ Redis + DuckDB, loại PostgreSQL/TimescaleDB. Ghi chú: batch view phải xuất ra volume local vì DuckDB không đọc HDFS. |
| 2026-11-24 | Thu thập: thêm `weather.py`, `firms.py`, `cams.py`, `data/external/events.csv`. Vấn đề: lớp biên ERA5 trống 1–6/2024 trên Open-Meteo; FIRMS chưa có file năm 2026. |
| 2026-11-24 | Đo xong kho S3 châu Á: 5,33 triệu file, 5,19 GB gz; 2022 gần như trống; Trung Quốc dừng từ 2022. |
| 2026-11-24 | Nâng quy mô: nền tảng nhắm OpenAQ châu Á (20 nước). Thêm `platform/ingest/openaq_inventory.py` để đo kho S3. Không mở rộng sang thành phố VN khác (OpenAQ VN chỉ có Hà Nội và TP.HCM, TP.HCM thiếu trạm chuẩn). |
| 2026-11-24 | Lưu trữ của nền tảng chuyển sang **chưa chốt** (HDFS hoặc MinIO): HDFS không phải yêu cầu bắt buộc, cần so sánh trước khi chọn. Đã cân nhắc và loại: ClickHouse, sensor simulator, đưa dữ liệu lịch sử qua Kafka. |
| 2026-11-24 | Thêm nguồn Copernicus CDS và `era5_blh_cds.py` để lấp lớp biên 1–6/2024. Tải cả năm 2024: nửa cuối trùng Open-Meteo, dùng để kiểm chứng hai bản ERA5 khớp nhau trước khi ghép. |
| 2026-11-24 | FIRMS chuyển sang area API với một khung cố định cho **mọi năm** (`firms_area.py`). Kiểm chứng ngày 01–05/03/2025: 8.191/8.191 điểm từ file quốc gia có trong API; API thêm 23 % điểm Thái Lan/Myanmar, nên không trộn hai cách cắt. `firms.py` giữ làm đối chiếu. |
| 2026-11-24 | Thêm `data/external/thresholds.csv`: ngưỡng WHO 2021 (PM2.5, PM10, NO₂, CO; IT1–IT4 + AQG) trích từ Table 0.1. QCVN 05:2023 chờ văn bản có phụ lục. |
| 2026-11-25 | Loại Sensor.Community khỏi kế hoạch: 99,5 % cảm biến ngoài châu Á, không phục vụ câu hỏi nào. Kafka = OpenAQ live; kiểm tra tải bằng phát lại có ghi nhãn benchmark. |
| 2026-11-26 | Sửa lỗi chọn trạm: bán kính 25 km của API đã bỏ sót 6 trạm chuẩn ngoại thành (Sóc Sơn, Xuân Mai, Liên Quan, Quảng Phú Cầu, Vân Đình, Đội Bình). Metadata chuyển sang `iso=VN` + khung Hà Nội; `openaq_subset.py --hanoi` thay danh sách gõ tay; thêm `test_station_coverage.py`. Kết quả: 25 → 38 trạm, 543 nghìn → 678 nghìn dòng theo giờ. `qc.py` sửa trường hợp trạm không có giờ đối chiếu. |
| 2026-11-26 | Chốt dự án có CI/CD. Thêm vào Vấn đề còn mở: test phải chạy được trên CI khi không có dữ liệu local; đích CD chưa chốt. |
| 2026-11-26 | Tái cấu trúc thành package `src/aqp/` (`ingest/`, `profiling/`, `transform/`, `config.py`, `http.py`) + CLI `aqp` (`cli.py`, `pyproject.toml`). Đổi tên: `openaq_subset.py` → `ingest/openaq_archive.py`, `firms.py` → `ingest/firms_country.py`, `feasibility/coverage.py` → `profiling/coverage.py`; `openaq_inventory.py` tạm nằm trong `ingest/`. File này chuyển vào `docs/`; báo cáo sinh tự động chuyển sang `reports/`; test sang `tests/data/`, `tests/unit/`. Thêm `profiling/capture.py`. Test cần dữ liệu tự skip khi không có `data/` (chuẩn bị CI); thêm test chặn đường dẫn cũ. |
| 2026-11-26 | **Containerize:** thêm `Dockerfile` (target `runtime` + `test`, user không phải root), `compose.yaml`, `.dockerignore` (loại `.env`, `data/`). `config.REPORTS_DIR` đọc được từ `AQP_REPORTS_DIR`, vì vị trí cài package không còn là repo. Tách `requirements.txt` (runtime, thêm `tzdata`) và `requirements-dev.txt`; `scipy`, `matplotlib` chuyển sang nhóm phân tích. Lỗi tìm được khi so kết quả: Windows ghi CRLF, container ghi LF → mọi `to_csv`/`write_text` ép LF, thêm `.gitattributes` và `tests/unit/test_portability.py`. |
| 2026-11-26 | **Đổi tên dự án** `hanoi-air-quality` → `aq-platform` (package `aqp`, lệnh `aqp`, biến `AQP_DATA_DIR`/`AQP_REPORTS_DIR`, image `aqp:latest`/`aqp:test`): nền tảng dùng chung cho nhiều phân tích, phạm vi vượt ra ngoài Hà Nội. Giữ `HANOI_BBOX`, `HANOI_CENTER` vì đúng là Hà Nội. Test chặn tên cũ quay lại. |
| 2026-11-26 | `era5_blh_cds.py`: gộp mọi tháng còn thiếu vào một yêu cầu CDS (trước: 12 yêu cầu, mỗi cái chờ 5–13 giờ), thêm file lock và cấm ghi đè sau khi hai job chạy trùng ghi đè tháng 4. Pin `[cds]`. Thêm `tests/unit/test_era5_blh.py`. |
| 2026-11-27 | Kiểm chứng lại bằng nguồn ngoài: (1) sửa "DuckDB không đọc HDFS" → có community extension `hdfs`; (2) MinIO đã archived và mất image trên Docker Hub → loại hẳn. Số đo kho S3 châu Á tính lại từ `s3_inventory_asia.parquet`: khớp. |
| 2026-11-27 | Spike SeaweedFS 4.55 + Spark 4.3 (S3A, magic committer) trên 14.156 file thật: **GO** (đọc/ghi/overwrite, DuckDB đọc được, RAM idle ~340 MB so với HDFS ~840 MB). Điều kiện: số volume server > số bản sao (mất 1/3 server với 002 thì ghi bị chặn); bật `master.maintenance` để tự sửa bản sao. Lưu trữ vẫn **chưa chốt**. |
| 2026-11-27 | Thêm stage 3 `transform/daily.py` → `daily.parquet` (quy tắc ngày hợp lệ ≥ 18/24 giờ, ngày theo giờ VN; gộp cấp thành phố để cho phần phân tích) và `data/external/station_zone.csv` (nội/ngoại thành theo 12 quận cũ, kiểm chéo bằng khoảng cách tới Hồ Gươm). Hai test mới. |
| 2026-11-27 | Thêm stage 3b `transform/weather.py` → `weather_hourly.parquet`: W1 khung nghiên cứu theo UTC, W2 kiểm đơn vị (gió **đã là m/s**, không đổi từ km/h), W3 lấp lớp biên 1–6/2024 từ CDS theo đúng ô ERA5 của trạm và ghi `blh_source`, W4 không nội suy gì khác. Trong cùng một ô, các trạm chỉ lệch do Open-Meteo hiệu chỉnh độ cao (≤ 0,1 °C, ≤ 1 % độ ẩm, ≤ 0,9 hPa). Sửa `aqp ingest era5-blh --check`: `xr.open_mfdataset` cần `dask` (chưa cài) → `open_cds()` dùng `xr.concat`, từ chối file trùng giờ. Bốn test mới (`tests/unit/test_weather.py`, `tests/data/test_weather_hourly.py`, 2 test trong `test_era5_blh.py`). Thư mục repo đổi tên thành `aq-platform/`: lần đầu bị chặn vì Docker Desktop lấy thư mục làm working directory. |
| 2026-11-27 | **Chốt lưu trữ nền tảng: SeaweedFS** thay HDFS/MinIO. Sơ đồ và bảng thành phần cập nhật; DuckDB đọc batch view qua `httpfs`. Lý do và điều kiện (4 volume server, tự sửa bản sao) ở mục Vấn đề còn mở |
| 2026-11-27 | Bảo mật: (1) `openaq_archive.py` kiểm key S3 bằng mẫu cố định và từ chối key thoát khỏi `data/raw/openaq/` (path traversal; 14.156 file hiện có đều khớp mẫu), giải mã thực thể XML trong key; thêm `tests/unit/test_openaq_archive.py`. (2) `Dockerfile`: base cố định `python:3.12-slim-trixie`, `apt-get upgrade` lấy bản vá bảo mật của Debian (libzstd DSA-6657-1, shadow DSA-6661-1), pip 25.0.1 (12 advisory) → 26.3. Dependency Python đã pin và gián tiếp: không có CVE (OSV, 2026-11-27). CI/CD dời lại. |
| 2026-11-27 | Thêm stage 3c `transform/fires.py` → `fire_points.parquet`, `fire_days.parquet` và stage 4 `integrate/features.py` → `features_hourly.parquet` (bảng chung cho Q2–Q5 và deweathering, `docs/problem.md` 2.4). **Thêm DuckDB 2.0.1 vào runtime**: bước tích hợp viết bằng SQL (join, pivot, cửa sổ 24 giờ); DuckDB là thư viện nên không thêm service. Chốt ranh giới vùng cháy (F6): đa giác vẽ tay cho đồng bằng sông Hồng, phần còn lại từ 20°N trở lên là miền núi phía Bắc; sensitivity bằng bán kính 300 km. Luật F4 quét toàn bộ: 39 ngày S-NPP mất tín hiệu (trước đó chỉ biết 9). Lỗi tìm thấy khi kiểm chéo: DuckDB 2.0 trả `TIMESTAMPTZ` về pandas dạng không múi giờ → chuẩn hóa `utc` về UTC có múi giờ, có test giữ lại. Thêm 3 file test. |
| 2026-11-27 | Thêm ngưỡng QCVN 05:2023 Bảng 1 vào `data/external/thresholds.csv` (15 dòng; thêm cột `valid_from`/`valid_to`). QCVN là giới hạn tối đa, đơn vị µg/Nm³ (25 °C, 760 mmHg), không quy định tỷ lệ dữ liệu tối thiểu. |
| 2026-11-27 | `http.py` (R14): không retry 4xx vô ích (401/404...), tôn trọng header rate limit của server, jitter, giới hạn thời gian chờ, log 429; thêm `RateLimiter`. Giữ nguyên signature cũ nên các module ingest không phải sửa. Thêm `tests/unit/test_http.py` |
| 2026-11-27 | `events.csv`: thêm cột `role` (analysis = kỳ nghỉ Q4 ước lượng; exclude = chỉ để không làm ngày đối chứng) và `makeup_workdays`; thêm lễ 27/4–1/5/2024 (làm bù thứ Bảy 4/5), Giỗ Tổ 18/4/2024 và Tết dương lịch 1/1/2025 (exclude). Thêm `tests/data/test_events.py`; chạy lại `aqp integrate features` |
| 2026-11-27 | Thêm stage 4b `integrate/features_daily.py` → `features_daily.parquet` (trạm × ngày giờ VN có PM2.5, dùng cho Q4 matching, Q6 và nhóm thời tiết mục 2.3 của `docs/problem.md`) và `reports/weather_groups.csv`. Thời tiết ngày lấy từ `weather_hourly` đủ 24 giờ, không lấy từ `features_hourly`, vì bảng đó chỉ có giờ có số đo. Hướng gió ngày là vector trung bình; 4 góc phần tư 0/90/180/270° chọn trên dữ liệu thời tiết, trước khi xem PM2.5. Mưa làm tròn 0,1 mm (chưa làm tròn thì 11 trạm-ngày cộng ra 0,9999999999999999 và rơi khỏi nhóm ≥ 1 mm). `MAIN_START`/`MAIN_END` chuyển từ `profiling/capture.py` về `config.py`. Thêm 2 file test. |
