from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from pathlib import PurePosixPath
import tomllib
import zipfile

import requests


M2M_API_URL = "https://m2m.cr.usgs.gov/api/api/json/stable/"
M2M_DATASET = "landsat_ot_c2_l2"
REQUEST_TIMEOUT_SECONDS = 60
MAX_DOWNLOAD_BYTES = 1_500_000_000
MAX_BAND_BYTES = 300_000_000
REQUIRED_FILES = (
    "ST_B10",
    "QA_PIXEL",
    "QA_RADSAT",
    "SR_B2",
    "SR_B3",
    "SR_B4",
    "SR_B5",
)


class LandsatDownloadError(RuntimeError):
    """Raised when USGS authentication or scene downloads fail."""


@dataclass(frozen=True)
class _Product:
    entity_id: str
    product_id: str
    matching_files: tuple[str, ...]


def load_usgs_credentials() -> tuple[str, str] | None:
    """Read local USGS credentials from the ignored Streamlit secrets file."""
    secrets_path = Path(__file__).resolve().parents[2] / ".streamlit" / "secrets.toml"
    if not secrets_path.exists():
        return None
    try:
        config = tomllib.loads(secrets_path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise LandsatDownloadError(
            "The local .streamlit/secrets.toml file could not be read."
        ) from exc

    credentials = config.get("usgs")
    if not isinstance(credentials, dict):
        raise LandsatDownloadError(
            "Add a [usgs] section to .streamlit/secrets.toml."
        )
    username = credentials.get("username")
    token = credentials.get("m2m_token")
    if not isinstance(username, str) or not username.strip():
        raise LandsatDownloadError(
            "Set usgs.username in .streamlit/secrets.toml."
        )
    if not isinstance(token, str) or not token.strip():
        raise LandsatDownloadError(
            "Set usgs.m2m_token in .streamlit/secrets.toml."
        )
    return username.strip(), token.strip()


def _response_data(response: requests.Response, endpoint: str):
    try:
        response.raise_for_status()
        result = response.json()
    except requests.RequestException as exc:
        raise LandsatDownloadError(
            f"USGS M2M request '{endpoint}' failed."
        ) from exc
    except ValueError as exc:
        raise LandsatDownloadError(
            f"USGS M2M returned an invalid response for '{endpoint}'."
        ) from exc

    if not isinstance(result, dict):
        raise LandsatDownloadError(
            f"USGS M2M returned an invalid response for '{endpoint}'."
        )
    error_code = result.get("errorCode")
    if error_code:
        message = result.get("errorMessage") or "Unknown USGS API error."
        raise LandsatDownloadError(f"USGS M2M {error_code}: {message}")
    return result.get("data")


def _file_suffixes(value: object) -> tuple[str, ...]:
    if isinstance(value, str):
        text = value.upper()
        return tuple(
            suffix
            for suffix in REQUIRED_FILES
            if f"_{suffix}.TIF" in text or f"_{suffix}.TIFF" in text
        )
    if isinstance(value, dict):
        matches = []
        for key, child in value.items():
            if key.lower() in {"filename", "name", "productname", "file"}:
                matches.extend(_file_suffixes(child))
            elif isinstance(child, (dict, list, tuple)):
                matches.extend(_file_suffixes(child))
        return tuple(dict.fromkeys(matches))
    if isinstance(value, (list, tuple)):
        return tuple(
            dict.fromkeys(
                suffix
                for child in value
                for suffix in _file_suffixes(child)
            )
        )
    return ()


def _products_for_scene(data: object, scene_id: str) -> list[_Product]:
    if isinstance(data, dict):
        for key in ("products", "downloadOptions", "options"):
            if key in data:
                return _products_for_scene(data[key], scene_id)
        candidates = [data]
    elif isinstance(data, list):
        candidates = data
    else:
        candidates = []

    products = []
    for candidate in candidates:
        if not isinstance(candidate, dict):
            continue
        if candidate.get("available") is False:
            continue
        entity_id = candidate.get("entityId") or scene_id
        product_id = (
            candidate.get("productId")
            or candidate.get("id")
            or candidate.get("productID")
        )
        matches = _file_suffixes(candidate)
        if isinstance(product_id, str) and matches:
            products.append(
                _Product(
                    entity_id=str(entity_id),
                    product_id=product_id,
                    matching_files=matches,
                )
            )
    return products


def _extract_download_entries(data: object) -> list[dict]:
    if isinstance(data, list):
        return [entry for entry in data if isinstance(entry, dict)]
    if isinstance(data, dict):
        for key in ("availableDownloads", "downloads", "data"):
            value = data.get(key)
            if isinstance(value, list):
                return [entry for entry in value if isinstance(entry, dict)]
        if "url" in data or "downloadUrl" in data:
            return [data]
    return []


def _safe_filename(value: str) -> str:
    return PurePosixPath(value.replace("\\", "/")).name


def _read_limited_download(session: requests.Session, url: str) -> bytes:
    try:
        with session.get(
            url,
            stream=True,
            timeout=REQUEST_TIMEOUT_SECONDS,
            allow_redirects=True,
        ) as response:
            response.raise_for_status()
            content_type = response.headers.get("Content-Type", "").lower()
            if "text/html" in content_type:
                raise LandsatDownloadError(
                    "USGS returned a sign-in page instead of a band file. "
                    "Check that the local M2M token has download access."
                )
            chunks = []
            size = 0
            for chunk in response.iter_content(chunk_size=1024 * 1024):
                if not chunk:
                    continue
                size += len(chunk)
                if size > MAX_DOWNLOAD_BYTES:
                    raise LandsatDownloadError(
                        "A USGS download exceeded the 1.5 GB safety limit."
                    )
                chunks.append(chunk)
    except requests.RequestException as exc:
        raise LandsatDownloadError("Unable to download a Landsat scene file.") from exc
    return b"".join(chunks)


def _suffix_from_name(name: str) -> str | None:
    upper_name = _safe_filename(name).upper()
    return next(
        (
            suffix
            for suffix in REQUIRED_FILES
            if upper_name.endswith(f"_{suffix}.TIF")
            or upper_name.endswith(f"_{suffix}.TIFF")
        ),
        None,
    )


def _band_files_from_download(
    filename: str,
    payload: bytes,
    products_by_id: dict[str, _Product],
) -> dict[str, bytes]:
    extracted = {}
    if zipfile.is_zipfile(BytesIO(payload)):
        try:
            with zipfile.ZipFile(BytesIO(payload)) as archive:
                for member in archive.infolist():
                    suffix = _suffix_from_name(member.filename)
                    if suffix and not member.is_dir():
                        if member.file_size > MAX_BAND_BYTES:
                            raise LandsatDownloadError(
                                "An extracted Landsat band exceeded the 300 MB safety limit."
                            )
                        with archive.open(member) as band:
                            extracted[suffix] = band.read()
        except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
            raise LandsatDownloadError(
                "USGS returned a corrupt ZIP product."
            ) from exc
        return extracted

    suffix = _suffix_from_name(filename)
    if suffix is None:
        product = products_by_id.get(filename)
        if product is not None and len(product.matching_files) == 1:
            suffix = product.matching_files[0]
    if suffix:
        extracted[suffix] = payload
    return extracted


def download_landsat_scene_bands(
    username: str,
    m2m_token: str,
    scene_id: str,
) -> dict[str, bytes]:
    """Download Landsat 8/9 bands for ST, NDVI, and true-color previews."""
    if not username.strip() or not m2m_token.strip():
        raise LandsatDownloadError("USGS username and M2M token are required.")
    if not scene_id.startswith(("LC08_", "LC09_")):
        raise LandsatDownloadError("Only Landsat 8 and Landsat 9 scenes are supported.")

    session = requests.Session()
    download_session = requests.Session()
    try:
        try:
            login_response = session.post(
                f"{M2M_API_URL}login-token",
                json={"username": username, "token": m2m_token},
                timeout=REQUEST_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise LandsatDownloadError(
                "Unable to authenticate with the USGS M2M service."
            ) from exc
        api_token = _response_data(login_response, "login-token")
        if not isinstance(api_token, str) or not api_token:
            raise LandsatDownloadError(
                "USGS authentication did not return an API session token."
            )
        session.headers.update({"X-Auth-Token": api_token})

        try:
            options_response = session.post(
                f"{M2M_API_URL}download-options",
                json={
                    "datasetName": M2M_DATASET,
                    "entityIds": [scene_id],
                },
                timeout=REQUEST_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise LandsatDownloadError(
                "Unable to retrieve download options from USGS."
            ) from exc
        products = _products_for_scene(
            _response_data(options_response, "download-options"),
            scene_id,
        )
        products_by_id = {product.product_id: product for product in products}
        selected = {
            product.product_id: product
            for product in products
            if product.matching_files
        }
        covered = {
            suffix
            for product in selected.values()
            for suffix in product.matching_files
        }
        missing_options = set(REQUIRED_FILES) - covered
        if missing_options:
            missing_list = ", ".join(sorted(missing_options))
            raise LandsatDownloadError(
                "USGS did not expose download options for: "
                f"{missing_list}. The scene may not be fully processed yet."
            )

        try:
            request_response = session.post(
                f"{M2M_API_URL}download-request",
                json={
                    "downloads": [
                        {
                            "entityId": product.entity_id,
                            "productId": product.product_id,
                        }
                        for product in selected.values()
                    ],
                    "label": f"tehran-green-intelligence-{scene_id}",
                },
                timeout=REQUEST_TIMEOUT_SECONDS,
                allow_redirects=False,
            )
        except requests.RequestException as exc:
            raise LandsatDownloadError(
                "Unable to request scene downloads from USGS."
            ) from exc
        request_data = _response_data(request_response, "download-request")
        download_entries = _extract_download_entries(request_data)

        label = request_data.get("label") if isinstance(request_data, dict) else None
        if label and (
            not download_entries
            or any(not (entry.get("url") or entry.get("downloadUrl")) for entry in download_entries)
        ):
            try:
                retrieve_response = session.post(
                    f"{M2M_API_URL}download-retrieve",
                    json={"label": label},
                    timeout=REQUEST_TIMEOUT_SECONDS,
                    allow_redirects=False,
                )
            except requests.RequestException as exc:
                raise LandsatDownloadError(
                    "Unable to retrieve the requested USGS downloads."
                ) from exc
            retrieved = _extract_download_entries(
                _response_data(retrieve_response, "download-retrieve")
            )
            if retrieved:
                download_entries = retrieved

        if not download_entries:
            raise LandsatDownloadError(
                "USGS did not return any downloadable files for this scene."
            )

        bands = {}
        for entry in download_entries:
            url = entry.get("url") or entry.get("downloadUrl")
            if not isinstance(url, str) or not url.startswith("https://"):
                continue
            filename = (
                entry.get("fileName")
                or entry.get("productName")
                or entry.get("productId")
                or url.rsplit("/", 1)[-1]
            )
            payload = _read_limited_download(download_session, url)
            bands.update(_band_files_from_download(str(filename), payload, products_by_id))

        missing_files = set(REQUIRED_FILES) - set(bands)
        if missing_files:
            missing_list = ", ".join(sorted(missing_files))
            raise LandsatDownloadError(
                f"USGS downloads did not contain the required bands: {missing_list}."
            )
        return bands
    finally:
        session.close()
        download_session.close()
