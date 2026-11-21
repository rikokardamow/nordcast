import ipaddress
import os
import socket
from datetime import date
from pathlib import Path

import psycopg
import pytest
import vcr

from nordcast import store
from nordcast.calendar import RELEASE_KIND, isp_releases

# Local Supabase from `supabase start`. Override with NORDCAST_TEST_DATABASE_URL.
LOCAL_DB = "postgresql://postgres:postgres@127.0.0.1:44332/postgres"
# The suite drops and rebuilds this database, so two suites running at once
# (two worktrees, two sessions) need different names or they break each other.
TEST_DB = os.environ.get("NORDCAST_TEST_DB", "nordcast_test")
MIGRATIONS = Path(__file__).parent.parent / "supabase" / "migrations"


@pytest.fixture(scope="session")
def test_db_url():
    """A fresh database built from the migrations, so tests never see or
    depend on whatever data is in the development database."""
    admin_url = os.environ.get("NORDCAST_TEST_DATABASE_URL", LOCAL_DB)
    try:
        admin = psycopg.connect(admin_url, connect_timeout=3, autocommit=True)
    except psycopg.OperationalError:
        pytest.skip("local database not running (supabase start)")
    with admin:
        admin.execute(f"drop database if exists {TEST_DB} with (force)")
        admin.execute(f"create database {TEST_DB}")
    url = admin_url.rsplit("/", 1)[0] + f"/{TEST_DB}"
    with psycopg.connect(url, autocommit=True) as conn:
        # Supabase's own defaults: the browser roles get every table in public,
        # so only row level security and the views stand in their way.
        conn.execute(
            "grant usage on schema public to anon, authenticated;"
            " alter default privileges in schema public"
            " grant all on tables to anon, authenticated;"
            " alter default privileges in schema public"
            " grant all on functions to anon, authenticated;"
        )
        for migration in sorted(MIGRATIONS.glob("*.sql")):
            conn.execute(migration.read_text())
        # Four days around the October 2026 clock change.
        releases = isp_releases(date(2026, 10, 24), date(2026, 10, 27))
        store.load_releases(conn, "energinet", RELEASE_KIND, releases)
    return url


@pytest.fixture
def db(test_db_url):
    conn = psycopg.connect(test_db_url)
    # Each test runs in a transaction that is rolled back, so nothing sticks.
    conn.autocommit = False
    yield conn
    conn.rollback()
    conn.close()


# Replays tests/cassettes. Records only when a cassette is missing.
recorder = vcr.VCR(
    cassette_library_dir="tests/cassettes",
    record_mode="once",
    decode_compressed_response=True,
)


# --- Offline by default -------------------------------------------------------
# The suite makes no network call. Tests that need the live Energi Data Service
# carry @pytest.mark.network and run only with `pytest --network` (the hourly
# check in ops/run_jobs.sh does that). A guard refuses any other connection
# beyond this machine, so a test that quietly reaches out fails by name.


def pytest_addoption(parser):
    parser.addoption(
        "--network",
        action="store_true",
        default=False,
        help="also run the tests that call the live Energi Data Service",
    )


def pytest_collection_modifyitems(config, items):
    if config.getoption("--network"):
        return
    skip = pytest.mark.skip(reason="needs --network (live Energi Data Service call)")
    for item in items:
        if "network" in item.keywords:
            item.add_marker(skip)


def _is_local(host) -> bool:
    if isinstance(host, bytes):
        host = host.decode()
    if host in (None, "", "localhost"):
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


@pytest.fixture(autouse=True)
def _no_network(request, monkeypatch):
    """Refuse connections beyond this machine unless the test is marked network
    and --network was given. The local database on 127.0.0.1 is allowed."""
    if request.config.getoption("--network") and request.node.get_closest_marker(
        "network"
    ):
        return
    real_connect = socket.socket.connect
    real_getaddrinfo = socket.getaddrinfo

    def connect(self, address):
        if isinstance(address, tuple) and not _is_local(address[0]):
            raise RuntimeError(f"offline suite: refused connection to {address[0]}")
        return real_connect(self, address)

    def getaddrinfo(host, *args, **kwargs):
        if not _is_local(host):
            raise RuntimeError(f"offline suite: refused name lookup for {host}")
        return real_getaddrinfo(host, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", connect)
    monkeypatch.setattr(socket, "getaddrinfo", getaddrinfo)
