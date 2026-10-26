from dataclasses import dataclass
from io import BytesIO
import math

import numpy as np
from PIL import Image
import rasterio
from rasterio.mask import raster_geometry_mask
from rasterio.warp import transform_bounds, transform_geom


ST_SCALE = 0.00341802
ST_OFFSET_KELVIN = 149.0
KELVIN_TO_CELSIUS = 273.15
ST_PREVIEW_RANGE_C = (0.0, 60.0)
SR_SCALE = 0.0000275
SR_OFFSET = -0.2
SR_VALID_DN_RANGE = (7273, 43636)
NDVI_PREVIEW_RANGE = (-1.0, 1.0)
QA_PIXEL_EXCLUDED_BITS = (1 << 0) | (1 << 1) | (1 << 2) | (1 << 3) | (1 << 4) | (1 << 5)
QA_RADSAT_NDVI_BITS = (1 << 3) | (1 << 4)


class LandsatAnalysisError(ValueError):
    """Raised when uploaded Landsat rasters cannot be safely analyzed."""


@dataclass(frozen=True)
class LandsatAreaSummary:
    mean_c: float
    median_c: float
    percentile_95_c: float
    min_c: float
    max_c: float
    valid_pixels: int
    area_pixels: int
    valid_pixel_pct: float
    preview_png: bytes
    preview_bounds: tuple[float, float, float, float]


@dataclass(frozen=True)
class LandsatNdviSummary:
    mean: float
    median: float
    percentile_95: float
    min_value: float
    max_value: float
    valid_pixels: int
    area_pixels: int
    valid_pixel_pct: float
    preview_png: bytes
    preview_bounds: tuple[float, float, float, float]


@dataclass(frozen=True)
class LandsatImagePreview:
    preview_png: bytes
    preview_bounds: tuple[float, float, float, float]


def _area_geometry(bbox: tuple[float, float, float, float]) -> dict:
    if len(bbox) != 4 or not all(math.isfinite(value) for value in bbox):
        raise LandsatAnalysisError("The analysis bounding box is invalid.")
    west, south, east, north = bbox
    if not (-180 <= west < east <= 180 and -90 <= south < north <= 90):
        raise LandsatAnalysisError("The analysis bounding box is outside valid ranges.")
    return {
        "type": "Polygon",
        "coordinates": [
            [
                [west, south],
                [east, south],
                [east, north],
                [west, north],
                [west, south],
            ]
        ],
    }


def _load_raster(data: bytes, label: str):
    memory_file = None
    try:
        memory_file = rasterio.io.MemoryFile(data)
        dataset = memory_file.open()
    except (rasterio.errors.RasterioError, ValueError) as exc:
        if memory_file is not None:
            memory_file.close()
        raise LandsatAnalysisError(f"The {label} file is not a readable GeoTIFF.") from exc
    return memory_file, dataset


def _preview_png(
    values: np.ndarray,
    valid: np.ndarray,
    value_range: tuple[float, float],
) -> bytes:
    low, high = value_range
    normalized = np.clip((values - low) / (high - low), 0.0, 1.0)
    stops = np.array([0.0, 0.25, 0.5, 0.75, 1.0])
    if value_range == NDVI_PREVIEW_RANGE:
        colors = np.array(
            [
                [120, 72, 48],
                [186, 135, 82],
                [240, 230, 150],
                [134, 190, 112],
                [0, 104, 55],
            ],
            dtype=np.float32,
        )
    else:
        colors = np.array(
            [
                [49, 54, 149],
                [69, 117, 180],
                [116, 173, 209],
                [253, 174, 97],
                [165, 0, 38],
            ],
            dtype=np.float32,
        )
    rgb = np.stack(
        [
            np.interp(normalized, stops, colors[:, channel])
            for channel in range(3)
        ],
        axis=-1,
    ).astype(np.uint8)
    rgba = np.zeros((*rgb.shape[:2], 4), dtype=np.uint8)
    rgba[..., :3] = rgb
    rgba[..., 3] = np.where(valid, 255, 0)
    image = Image.fromarray(rgba, mode="RGBA")
    output = BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def _geographic_window_bounds(dataset, window) -> tuple[float, float, float, float]:
    try:
        bounds = transform_bounds(
            dataset.crs,
            "EPSG:4326",
            *dataset.window_bounds(window),
            densify_pts=21,
        )
    except (rasterio.errors.RasterioError, ValueError) as exc:
        raise LandsatAnalysisError(
            "The clipped raster bounds cannot be transformed to geographic coordinates."
        ) from exc
    if not all(math.isfinite(value) for value in bounds):
        raise LandsatAnalysisError("The clipped raster has invalid geographic bounds.")
    return tuple(float(value) for value in bounds)


def analyze_landsat_surface_temperature(
    st_geotiff: bytes,
    qa_geotiff: bytes,
    bbox: tuple[float, float, float, float],
) -> LandsatAreaSummary:
    """Calculate QA-masked Landsat Collection 2 ST statistics inside a lon/lat box."""
    geometry = _area_geometry(bbox)
    st_memory, st_dataset = _load_raster(st_geotiff, "ST_B10")
    try:
        qa_memory, qa_dataset = _load_raster(qa_geotiff, "QA_PIXEL")
    except LandsatAnalysisError:
        st_dataset.close()
        st_memory.close()
        raise

    try:
        if st_dataset.count != 1 or qa_dataset.count != 1:
            raise LandsatAnalysisError("Each upload must contain a single-band raster.")
        if st_dataset.crs is None or qa_dataset.crs is None:
            raise LandsatAnalysisError("Both rasters must include a coordinate reference system.")
        if not np.issubdtype(np.dtype(st_dataset.dtypes[0]), np.integer):
            raise LandsatAnalysisError("ST_B10 must contain integer Landsat digital numbers.")
        if not np.issubdtype(np.dtype(qa_dataset.dtypes[0]), np.integer):
            raise LandsatAnalysisError("QA_PIXEL must contain integer quality flags.")
        if (
            st_dataset.width != qa_dataset.width
            or st_dataset.height != qa_dataset.height
            or st_dataset.crs != qa_dataset.crs
            or not st_dataset.transform.almost_equals(qa_dataset.transform)
        ):
            raise LandsatAnalysisError(
                "ST_B10 and QA_PIXEL must belong to the same scene and share an exact grid."
            )

        try:
            projected_geometry = transform_geom(
                "EPSG:4326",
                st_dataset.crs,
                geometry,
                precision=-1,
            )
            projected_bounds = transform_bounds(
                "EPSG:4326",
                st_dataset.crs,
                *bbox,
                densify_pts=21,
            )
        except (rasterio.errors.RasterioError, ValueError) as exc:
            raise LandsatAnalysisError(
                "The selected area cannot be transformed to the uploaded raster CRS."
            ) from exc
        bounds = st_dataset.bounds
        if (
            bounds.left > projected_bounds[0]
            or bounds.bottom > projected_bounds[1]
            or bounds.right < projected_bounds[2]
            or bounds.top < projected_bounds[3]
        ):
            raise LandsatAnalysisError(
                "The uploaded scene must cover the full selected Tehran area."
            )
        try:
            outside_area, _, window = raster_geometry_mask(
                st_dataset,
                [projected_geometry],
                all_touched=False,
                crop=True,
            )
        except ValueError as exc:
            raise LandsatAnalysisError(
                "The uploaded scene does not overlap the selected Tehran area."
            ) from exc

        st_band = st_dataset.read(1, window=window, masked=True)
        qa_band = qa_dataset.read(1, window=window, masked=False)
        if st_band.shape != qa_band.shape or st_band.shape != outside_area.shape:
            raise LandsatAnalysisError("The uploaded rasters do not align within the selected area.")

        raw_dn = np.asarray(st_band.data)
        qa_values = np.asarray(qa_band.data, dtype=np.uint64)
        invalid_qa = (qa_values & QA_PIXEL_EXCLUDED_BITS) != 0
        valid = (
            ~outside_area
            & ~np.ma.getmaskarray(st_band)
            & (raw_dn > 0)
            & ~invalid_qa
        )
        area_pixels = int(np.count_nonzero(~outside_area))
        valid_pixels = int(np.count_nonzero(valid))
        if valid_pixels == 0:
            raise LandsatAnalysisError(
                "No valid clear-sky surface-temperature pixels overlap this area."
            )

        temperatures = (
            raw_dn.astype(np.float64) * ST_SCALE
            + ST_OFFSET_KELVIN
            - KELVIN_TO_CELSIUS
        )
        values = temperatures[valid]
        return LandsatAreaSummary(
            mean_c=float(np.mean(values)),
            median_c=float(np.median(values)),
            percentile_95_c=float(np.percentile(values, 95)),
            min_c=float(np.min(values)),
            max_c=float(np.max(values)),
            valid_pixels=valid_pixels,
            area_pixels=area_pixels,
            valid_pixel_pct=100.0 * valid_pixels / area_pixels,
            preview_png=_preview_png(temperatures, valid, ST_PREVIEW_RANGE_C),
            preview_bounds=_geographic_window_bounds(st_dataset, window),
        )
    finally:
        st_dataset.close()
        st_memory.close()
        qa_dataset.close()
        qa_memory.close()


def analyze_landsat_ndvi(
    red_geotiff: bytes,
    nir_geotiff: bytes,
    qa_pixel_geotiff: bytes,
    qa_radsat_geotiff: bytes,
    bbox: tuple[float, float, float, float],
) -> LandsatNdviSummary:
    """Calculate QA-masked Landsat 8/9 Collection 2 NDVI inside a lon/lat box."""
    geometry = _area_geometry(bbox)
    uploads = (
        ("SR_B4", red_geotiff),
        ("SR_B5", nir_geotiff),
        ("QA_PIXEL", qa_pixel_geotiff),
        ("QA_RADSAT", qa_radsat_geotiff),
    )
    memory_files = []
    datasets = []
    try:
        for label, upload in uploads:
            memory_file, dataset = _load_raster(upload, label)
            memory_files.append(memory_file)
            datasets.append(dataset)

        reference = datasets[0]
        for label, dataset in zip(("SR_B4", "SR_B5", "QA_PIXEL", "QA_RADSAT"), datasets):
            if dataset.count != 1:
                raise LandsatAnalysisError(f"{label} must be a single-band raster.")
            if dataset.crs is None:
                raise LandsatAnalysisError(f"{label} must include a coordinate reference system.")
            if (
                dataset.width != reference.width
                or dataset.height != reference.height
                or dataset.crs != reference.crs
                or not dataset.transform.almost_equals(reference.transform)
            ):
                raise LandsatAnalysisError(
                    "SR_B4, SR_B5, QA_PIXEL, and QA_RADSAT must share the same scene grid."
                )
        for label, dataset in zip(("SR_B4", "SR_B5", "QA_PIXEL", "QA_RADSAT"), datasets):
            if not np.issubdtype(np.dtype(dataset.dtypes[0]), np.integer):
                raise LandsatAnalysisError(f"{label} must contain integer Landsat values.")

        try:
            projected_geometry = transform_geom(
                "EPSG:4326",
                reference.crs,
                geometry,
                precision=-1,
            )
            projected_bounds = transform_bounds(
                "EPSG:4326",
                reference.crs,
                *bbox,
                densify_pts=21,
            )
        except (rasterio.errors.RasterioError, ValueError) as exc:
            raise LandsatAnalysisError(
                "The selected area cannot be transformed to the uploaded raster CRS."
            ) from exc

        bounds = reference.bounds
        if (
            bounds.left > projected_bounds[0]
            or bounds.bottom > projected_bounds[1]
            or bounds.right < projected_bounds[2]
            or bounds.top < projected_bounds[3]
        ):
            raise LandsatAnalysisError(
                "The uploaded scene must cover the full selected Tehran area."
            )
        try:
            outside_area, _, window = raster_geometry_mask(
                reference,
                [projected_geometry],
                all_touched=False,
                crop=True,
            )
        except ValueError as exc:
            raise LandsatAnalysisError(
                "The uploaded scene does not overlap the selected Tehran area."
            ) from exc

        red_band = datasets[0].read(1, window=window, masked=True)
        nir_band = datasets[1].read(1, window=window, masked=True)
        qa_pixel = datasets[2].read(1, window=window, masked=False)
        qa_radsat = datasets[3].read(1, window=window, masked=False)
        bands = (red_band, nir_band, qa_pixel, qa_radsat)
        if any(band.shape != outside_area.shape for band in bands):
            raise LandsatAnalysisError("The uploaded rasters do not align within the selected area.")
        red_dn = np.asarray(red_band.data)
        nir_dn = np.asarray(nir_band.data)
        qa_pixel = np.asarray(qa_pixel, dtype=np.uint64)
        qa_radsat = np.asarray(qa_radsat, dtype=np.uint64)

        reflectance_valid = (
            (red_dn >= SR_VALID_DN_RANGE[0])
            & (red_dn <= SR_VALID_DN_RANGE[1])
            & (nir_dn >= SR_VALID_DN_RANGE[0])
            & (nir_dn <= SR_VALID_DN_RANGE[1])
        )
        qa_clear = (
            (qa_pixel & QA_PIXEL_EXCLUDED_BITS) == 0
        ) & ((qa_radsat & QA_RADSAT_NDVI_BITS) == 0)
        masked_upload = np.ma.getmaskarray(red_band) | np.ma.getmaskarray(nir_band)
        valid = ~outside_area & ~masked_upload & reflectance_valid & qa_clear
        area_pixels = int(np.count_nonzero(~outside_area))
        valid_pixels = int(np.count_nonzero(valid))
        if valid_pixels == 0:
            raise LandsatAnalysisError(
                "No valid clear-sky red/NIR pixels overlap this area."
            )

        red_reflectance = red_dn.astype(np.float64) * SR_SCALE + SR_OFFSET
        nir_reflectance = nir_dn.astype(np.float64) * SR_SCALE + SR_OFFSET
        denominator = nir_reflectance + red_reflectance
        valid &= denominator != 0
        valid_pixels = int(np.count_nonzero(valid))
        if valid_pixels == 0:
            raise LandsatAnalysisError("No valid NDVI pixels remain after reflectance scaling.")
        ndvi = np.zeros(red_dn.shape, dtype=np.float64)
        np.divide(
            nir_reflectance - red_reflectance,
            denominator,
            out=ndvi,
            where=valid,
        )
        values = ndvi[valid]
        return LandsatNdviSummary(
            mean=float(np.mean(values)),
            median=float(np.median(values)),
            percentile_95=float(np.percentile(values, 95)),
            min_value=float(np.min(values)),
            max_value=float(np.max(values)),
            valid_pixels=valid_pixels,
            area_pixels=area_pixels,
            valid_pixel_pct=100.0 * valid_pixels / area_pixels,
            preview_png=_preview_png(ndvi, valid, NDVI_PREVIEW_RANGE),
            preview_bounds=_geographic_window_bounds(reference, window),
        )
    finally:
        for dataset in datasets:
            dataset.close()
        for memory_file in memory_files:
            memory_file.close()


def render_landsat_true_color(
    blue_geotiff: bytes,
    green_geotiff: bytes,
    red_geotiff: bytes,
    qa_pixel_geotiff: bytes,
    qa_radsat_geotiff: bytes,
    bbox: tuple[float, float, float, float],
) -> LandsatImagePreview:
    """Create a QA-masked natural-color preview from Landsat SR bands 2, 3, and 4."""
    geometry = _area_geometry(bbox)
    uploads = (
        ("SR_B2", blue_geotiff),
        ("SR_B3", green_geotiff),
        ("SR_B4", red_geotiff),
        ("QA_PIXEL", qa_pixel_geotiff),
        ("QA_RADSAT", qa_radsat_geotiff),
    )
    memory_files = []
    datasets = []
    try:
        for label, upload in uploads:
            memory_file, dataset = _load_raster(upload, label)
            memory_files.append(memory_file)
            datasets.append(dataset)

        reference = datasets[0]
        labels = ("SR_B2", "SR_B3", "SR_B4", "QA_PIXEL", "QA_RADSAT")
        for label, dataset in zip(labels, datasets):
            if dataset.count != 1:
                raise LandsatAnalysisError(f"{label} must be a single-band raster.")
            if dataset.crs is None:
                raise LandsatAnalysisError(f"{label} must include a coordinate reference system.")
            if (
                dataset.width != reference.width
                or dataset.height != reference.height
                or dataset.crs != reference.crs
                or not dataset.transform.almost_equals(reference.transform)
            ):
                raise LandsatAnalysisError(
                    "SR_B2, SR_B3, SR_B4, QA_PIXEL, and QA_RADSAT must share the same scene grid."
                )
            if not np.issubdtype(np.dtype(dataset.dtypes[0]), np.integer):
                raise LandsatAnalysisError(f"{label} must contain integer Landsat values.")

        try:
            projected_geometry = transform_geom(
                "EPSG:4326",
                reference.crs,
                geometry,
                precision=-1,
            )
            projected_bounds = transform_bounds(
                "EPSG:4326",
                reference.crs,
                *bbox,
                densify_pts=21,
            )
        except (rasterio.errors.RasterioError, ValueError) as exc:
            raise LandsatAnalysisError(
                "The selected area cannot be transformed to the uploaded raster CRS."
            ) from exc

        bounds = reference.bounds
        if (
            bounds.left > projected_bounds[0]
            or bounds.bottom > projected_bounds[1]
            or bounds.right < projected_bounds[2]
            or bounds.top < projected_bounds[3]
        ):
            raise LandsatAnalysisError(
                "The uploaded scene must cover the full selected Tehran area."
            )
        try:
            outside_area, _, window = raster_geometry_mask(
                reference,
                [projected_geometry],
                all_touched=False,
                crop=True,
            )
        except ValueError as exc:
            raise LandsatAnalysisError(
                "The uploaded scene does not overlap the selected Tehran area."
            ) from exc

        band_arrays = [
            dataset.read(1, window=window, masked=True)
            for dataset in datasets[:3]
        ]
        qa_pixel = datasets[3].read(1, window=window, masked=True)
        qa_radsat = datasets[4].read(1, window=window, masked=True)
        if any(band.shape != outside_area.shape for band in (*band_arrays, qa_pixel, qa_radsat)):
            raise LandsatAnalysisError("The uploaded rasters do not align within the selected area.")

        raw_bands = [np.asarray(band.data) for band in band_arrays]
        qa_values = np.asarray(qa_pixel.data, dtype=np.uint64)
        radsat_values = np.asarray(qa_radsat.data, dtype=np.uint64)
        reflectance_valid = np.logical_and.reduce(
            [
                (band >= SR_VALID_DN_RANGE[0]) & (band <= SR_VALID_DN_RANGE[1])
                for band in raw_bands
            ]
        )
        qa_clear = (
            (qa_values & QA_PIXEL_EXCLUDED_BITS) == 0
        ) & ((radsat_values & ((1 << 1) | (1 << 2) | (1 << 3))) == 0)
        masked_upload = np.logical_or.reduce(
            [np.ma.getmaskarray(band) for band in (*band_arrays, qa_pixel, qa_radsat)]
        )
        valid = ~outside_area & ~masked_upload & reflectance_valid & qa_clear
        if not np.any(valid):
            raise LandsatAnalysisError(
                "No valid clear-sky RGB pixels overlap this area."
            )

        reflectance = np.stack(
            [
                raw_bands[index].astype(np.float64) * SR_SCALE + SR_OFFSET
                for index in (2, 1, 0)
            ],
            axis=-1,
        )
        rgb = np.clip(reflectance / 0.3, 0.0, 1.0) ** (1.0 / 2.2)
        rgba = np.zeros((*valid.shape, 4), dtype=np.uint8)
        rgba[..., :3] = (rgb * 255).astype(np.uint8)
        rgba[..., 3] = np.where(valid, 255, 0)
        image = Image.fromarray(rgba, mode="RGBA")
        output = BytesIO()
        image.save(output, format="PNG")
        return LandsatImagePreview(
            preview_png=output.getvalue(),
            preview_bounds=_geographic_window_bounds(reference, window),
        )
    finally:
        for dataset in datasets:
            dataset.close()
        for memory_file in memory_files:
            memory_file.close()
