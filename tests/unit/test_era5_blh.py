"""ERA5 BLH download bookkeeping, without network.
Mistakes it guards (2026-11-26): 12 one-month requests each waited hours in the CDS queue; two copies of
the job ran at once and one overwrote a finished raw file."""
import pytest

from aqp.ingest import era5_blh_cds as e


def test_months_read_from_single_and_batch_names(tmp_path):
    for name in ["era5_blh_2024-01.nc", "era5_blh_2024-05.nc", "era5_blh_2024-06-07-08.nc", "other.nc",
                 "era5_blh_2024-09.part"]:
        (tmp_path / name).write_bytes(b"")
    assert e.covered_months(tmp_path) == {1, 5, 6, 7, 8}


def test_one_request_for_all_missing_months():
    missing = [12, 6, 7]
    assert e.batch_name(missing) == "era5_blh_2024-06-07-12.nc"
    assert e.request(missing)["month"] == ["06", "07", "12"]


def test_second_run_is_refused(tmp_path):
    lock = e.acquire_lock(tmp_path)
    with pytest.raises(SystemExit, match="another era5-blh download is running"):
        e.acquire_lock(tmp_path)
    lock.unlink()
    e.acquire_lock(tmp_path)  # free again


def test_nothing_requested_when_complete(tmp_path, capsys):
    (tmp_path / "era5_blh_2024-01-02-03-04-05-06-07-08-09-10-11-12.nc").write_bytes(b"")
    e.download(tmp_path)  # must return before importing cdsapi or reading secrets
    assert "all 12 months" in capsys.readouterr().out


def _cds_file(path, start, hours):
    """A tiny file shaped like a CDS download: blh(valid_time, latitude, longitude) plus a scalar coord."""
    np = pytest.importorskip("numpy")
    pd = pytest.importorskip("pandas")
    xr = pytest.importorskip("xarray")
    pytest.importorskip("netCDF4")
    values = np.arange(hours * 4, dtype="float32").reshape(hours, 2, 2)
    ds = xr.Dataset({"blh": (("valid_time", "latitude", "longitude"), values)},
                    coords={"valid_time": pd.date_range(start, periods=hours, freq="h"),
                            "latitude": [21.25, 21.0], "longitude": [105.75, 106.0], "number": 0})
    ds.to_netcdf(path)


def test_check_reads_single_and_batch_files_without_dask(tmp_path, monkeypatch):
    """2026-11-27: --check used xr.open_mfdataset, which needs dask (not installed), and failed."""
    xr = pytest.importorskip("xarray")
    monkeypatch.setattr(xr, "open_mfdataset", lambda *a, **k: pytest.fail("open_mfdataset needs dask"))
    _cds_file(tmp_path / "era5_blh_2024-02-03.nc", "2024-02-01", 48)  # batch file, sorts after 2024-01
    _cds_file(tmp_path / "era5_blh_2024-01.nc", "2024-01-01", 24)
    times = e.open_cds(tmp_path).indexes["valid_time"]
    assert len(times) == 72 and times.is_monotonic_increasing and not times.has_duplicates


def test_overlapping_cds_files_are_refused(tmp_path):
    _cds_file(tmp_path / "era5_blh_2024-01.nc", "2024-01-01", 24)
    _cds_file(tmp_path / "era5_blh_2024-01-02.nc", "2024-01-01", 48)
    with pytest.raises(SystemExit, match="overlap in time"):
        e.open_cds(tmp_path)
