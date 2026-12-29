from datetime import UTC, datetime
from multiprocessing.pool import ThreadPool
from types import SimpleNamespace

import pytest

from thredds_crawler.crawl import INV_NS, Crawl

# logger = logging.getLogger("thredds_crawler")
# logger.setLevel(logging.DEBUG)
# logger.handlers = [logging.StreamHandler()]


NAIVE_CUTOFF = datetime(2016, 1, 2)  # noqa: DTZ001 - naive filter bounds are interpreted as UTC
UTC_CUTOFF = NAIVE_CUTOFF.replace(tzinfo=UTC)


@pytest.mark.parametrize(
    ("after", "before", "expected"),
    [
        (UTC_CUTOFF, None, ["middle", "late"]),
        (NAIVE_CUTOFF, None, ["middle", "late"]),
        (None, NAIVE_CUTOFF, ["early", "middle"]),
        (NAIVE_CUTOFF, UTC_CUTOFF, ["middle"]),
    ],
)
def test_modified_time(monkeypatch, after, before, expected):
    datasets = {
        "early": "2016-01-01T23:59:59Z",
        "middle": "2016-01-02T02:00:00+02:00",
        "late": "2016-01-02T00:00:01",
    }

    def get_catalog(url, **_kwargs: object):
        dataset_id = url.partition("?dataset=")[2]
        entries = "".join(
            f'<dataset name="{name}" ID="{name}" urlPath="{name}.nc"><date type="modified">{modified}</date></dataset>'
            for name, modified in datasets.items()
            if not dataset_id or name == dataset_id
        )
        return SimpleNamespace(text=f'<catalog xmlns="{INV_NS}">{entries}</catalog>')

    # Keep the mocked catalog and leaf requests in the same process.
    monkeypatch.setattr("thredds_crawler.crawl.mp.Pool", ThreadPool)
    monkeypatch.setattr("thredds_crawler.crawl.requests.get", get_catalog)
    crawl = Crawl("https://example.org/catalog.xml", after=after, before=before)
    assert [dataset.id for dataset in crawl.datasets] == expected


def test_single_dataset():
    c = Crawl(
        "https://tds.maracoos.org/thredds/catalog/REALTIME-MODIS.xml",
        select=["MODIS1"],
    )
    assert len(c.datasets) == 1
    assert c.datasets[0].id == "MODIS1"
    assert len(c.datasets[0].services) == 1
    service_names = sorted(x.get("service") for x in c.datasets[0].services)
    assert service_names == ["compound"]


def test_two_datasets():
    c = Crawl(
        "https://tds.maracoos.org/thredds/catalog/REALTIME-MODIS.xml",
        select=["MODIS1", "MODIS3"],
    )
    expected_dataset = 2
    assert len(c.datasets) == expected_dataset


def test_regex_selects():
    c = Crawl(
        "https://tds.maracoos.org/thredds/catalog/REALTIME-MODIS.xml",
        select=["MODIS[2-8]"],
    )
    expected_dataset = 2
    assert len(c.datasets) == expected_dataset


def test_regex_skips():
    skip_everything = ".*"
    c = Crawl(
        "https://tds.maracoos.org/thredds/catalog/REALTIME-MODIS.xml",
        skip=[skip_everything],
    )
    expected_dataset = 0
    assert len(c.datasets) == expected_dataset


def test_get_all_dap_links():
    c = Crawl(
        "https://tds.marine.rutgers.edu/thredds/catalog/roms/doppio/2017_da/avg/catalog.xml",
    )
    services = [s.get("url") for d in c.datasets for s in d.services if s.get("service").lower() == "opendap"]
    assert len(services) == 1


def test_dataset_size():
    c = Crawl(
        "https://tds.marine.rutgers.edu/thredds/catalog/roms/doppio/2017_da/avg/catalog.xml",
    )
    assert c.datasets[0].size


def test_unidata_parse():
    selects = [".*Best.*"]
    skips = [
        *Crawl.SKIPS,
        ".*grib2",
        ".*grib1",
        ".*GrbF.*",
        ".*ncx2",
        "Radar Data",
        "Station Data",
        "Point Feature Collections",
        "Satellite Data",
        r"Unidata NEXRAD Composites \(GINI\)",
        "Unidata case studies",
        ".*Reflectivity-[0-9]{8}",
    ]
    c = Crawl(
        "https://thredds.ucar.edu/thredds/catalog/catalog.xml",
        select=selects,
        skip=skips,
    )

    assert len(c.datasets) > 0

    isos = [(d.id, s.get("url")) for d in c.datasets for s in d.services if s.get("service").lower() == "iso"]
    assert len(isos) > 0
