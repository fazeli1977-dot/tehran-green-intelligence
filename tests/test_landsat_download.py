import zipfile
from io import BytesIO

import pytest

from src.data.landsat_download import (
    LandsatDownloadError,
    download_landsat_scene_bands,
    load_usgs_credentials,
)


SCENE_ID = "LC09_L2SP_164035_20261014_20261022_02_T1"


class FakeResponse:
    def __init__(self, *, data=None, content=b"", content_type="image/tiff", error=None):
        self.data = data
        self.content = content
        self.headers = {"Content-Type": content_type}
        self.error = error

    def raise_for_status(self):
        if self.error:
            raise self.error

    def json(self):
        return {"data": self.data, "errorCode": None}

    def iter_content(self, chunk_size):
        assert chunk_size > 0
        yield self.content

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        assert exc_type is None or exc_value is not None
        assert exc_type is None or traceback is not None
        return None


class FakeSession:
    def __init__(self):
        self.headers = {}
        self.posts = []
        self.closed = False

    def post(self, url, *, json, timeout, allow_redirects):
        self.posts.append((url, json, timeout))
        assert timeout > 0
        assert not allow_redirects
        if url.endswith("/login-token"):
            return FakeResponse(data="temporary-api-session")
        if url.endswith("/download-options"):
            return FakeResponse(
                data=[
                    {
                        "entityId": SCENE_ID,
                        "id": suffix,
                        "productName": f"{SCENE_ID}_{suffix}.TIF",
                        "available": True,
                    }
                    for suffix in (
                        "ST_B10",
                        "QA_PIXEL",
                        "QA_RADSAT",
                        "SR_B2",
                        "SR_B3",
                        "SR_B4",
                        "SR_B5",
                    )
                ]
            )
        if url.endswith("/download-request"):
            return FakeResponse(
                data={
                    "availableDownloads": [
                        {
                            "url": f"https://download.test/{SCENE_ID}_{suffix}.TIF",
                            "fileName": f"{SCENE_ID}_{suffix}.TIF",
                        }
                        for suffix in (
                            "ST_B10",
                            "QA_PIXEL",
                            "QA_RADSAT",
                            "SR_B2",
                            "SR_B3",
                            "SR_B4",
                            "SR_B5",
                        )
                    ]
                }
            )
        raise AssertionError(f"Unexpected M2M endpoint: {url}")

    def get(self, url, *, stream, timeout, allow_redirects):
        assert stream
        assert timeout > 0
        assert allow_redirects
        return FakeResponse(content=url.rsplit("/", 1)[-1].encode())

    def close(self):
        self.closed = True


def test_downloads_exact_required_bands_using_local_m2m_auth(monkeypatch):
    sessions = []

    def create_session():
        session = FakeSession()
        sessions.append(session)
        return session

    monkeypatch.setattr(
        "src.data.landsat_download.requests.Session",
        create_session,
    )
    def read_download(download_session, url):
        assert "X-Auth-Token" not in download_session.headers
        return url.rsplit("/", 1)[-1].encode()

    monkeypatch.setattr(
        "src.data.landsat_download._read_limited_download",
        read_download,
    )

    bands = download_landsat_scene_bands("local-user", "local-token", SCENE_ID)

    assert set(bands) == {
        "ST_B10",
        "QA_PIXEL",
        "QA_RADSAT",
        "SR_B2",
        "SR_B3",
        "SR_B4",
        "SR_B5",
    }
    assert all(b"LC09_L2SP" in content for content in bands.values())
    assert sessions[0].posts[0][1] == {
        "username": "local-user",
        "token": "local-token",
    }
    assert sessions[0].headers["X-Auth-Token"] == "temporary-api-session"
    assert sessions[1].headers == {}
    assert all(session.closed for session in sessions)


def test_download_rejects_invalid_credentials_and_scene_ids():
    with pytest.raises(LandsatDownloadError, match="username and M2M token"):
        download_landsat_scene_bands("", "token", SCENE_ID)

    with pytest.raises(LandsatDownloadError, match="Only Landsat 8 and Landsat 9"):
        download_landsat_scene_bands("user", "token", "LE07_SCENE")


def test_download_reports_usgs_authentication_errors(monkeypatch):
    class InvalidAuthSession(FakeSession):
        def post(self, url, *, json, timeout, allow_redirects):
            if url.endswith("/login-token"):
                assert json["username"] == "local-user"
                assert timeout > 0
                assert not allow_redirects
                response = FakeResponse()
                response.json = lambda: {
                    "data": None,
                    "errorCode": "AUTH_INVALID",
                    "errorMessage": "User credential verification failed",
                }
                return response
            raise AssertionError("Authentication should fail before download requests.")

    session = InvalidAuthSession()
    monkeypatch.setattr(
        "src.data.landsat_download.requests.Session",
        lambda: session,
    )

    with pytest.raises(LandsatDownloadError, match="AUTH_INVALID"):
        download_landsat_scene_bands("local-user", "wrong-token", SCENE_ID)
    assert session.closed


def test_sign_in_html_is_rejected_as_a_download(monkeypatch):
    class HtmlDownloadSession(FakeSession):
        def get(self, url, *, stream, timeout, allow_redirects):
            assert stream
            assert url.startswith("https://")
            assert timeout > 0
            assert allow_redirects
            return FakeResponse(content=b"<html>Sign in</html>", content_type="text/html")

    sessions = []

    def create_session():
        session = HtmlDownloadSession() if sessions else FakeSession()
        sessions.append(session)
        return session

    monkeypatch.setattr(
        "src.data.landsat_download.requests.Session",
        create_session,
    )

    with pytest.raises(LandsatDownloadError, match="sign-in page"):
        download_landsat_scene_bands("local-user", "local-token", SCENE_ID)
    assert sessions[0].headers["X-Auth-Token"] == "temporary-api-session"
    assert sessions[1].headers == {}


def test_extracts_requested_tiffs_from_zip_download():
    from src.data.landsat_download import _band_files_from_download

    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr(f"{SCENE_ID}_ST_B10.TIF", b"thermal")
        archive.writestr(f"{SCENE_ID}_SR_B4.TIF", b"red")
        archive.writestr("unrelated.txt", b"metadata")

    bands = _band_files_from_download("product.zip", output.getvalue(), {})
    assert bands == {"ST_B10": b"thermal", "SR_B4": b"red"}


def test_load_credentials_from_ignored_local_secrets_file(tmp_path, monkeypatch):
    secrets = tmp_path / ".streamlit" / "secrets.toml"
    secrets.parent.mkdir()
    secrets.write_text(
        '[usgs]\nusername = "local-user"\nm2m_token = "local-token"\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(
        "src.data.landsat_download.__file__",
        str(tmp_path / "src" / "data" / "landsat_download.py"),
    )

    assert load_usgs_credentials() == ("local-user", "local-token")
