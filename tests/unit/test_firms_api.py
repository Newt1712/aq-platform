"""ingest/firms_area.py: the key may only be sent to the two NASA hosts."""
import pytest

from aqp.ingest.firms_area import APIS, api_base


def test_default_and_official_second_host():
    assert api_base(None) == api_base("") == APIS[0]
    assert api_base(APIS[1] + "/") == APIS[1]


@pytest.mark.parametrize("url", ["http://firms2.modaps.eosdis.nasa.gov/api", "https://example.com/api",
                                 "https://firms2.modaps.eosdis.nasa.gov.example.com/api"])
def test_any_other_address_is_refused(url):
    with pytest.raises(SystemExit):
        api_base(url)
