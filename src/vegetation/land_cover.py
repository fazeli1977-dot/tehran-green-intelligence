import math
import random

import demo_data

CLASS_KEYS = (
    "land_class_tall_trees",
    "land_class_shrubs",
    "land_class_grass",
    "land_class_sparse_vegetation",
    "land_class_dense_green",
    "land_class_gardens",
    "land_class_agriculture",
    "land_class_bare_soil",
    "land_class_asphalt",
    "land_class_concrete",
    "land_class_paving",
    "land_class_roofs",
    "land_class_water",
    "land_class_mixed",
)

VEGETATION_CLASSES = CLASS_KEYS[:7]
IMPERVIOUS_CLASSES = CLASS_KEYS[8:12]
RESIDUAL_CLASSES = (CLASS_KEYS[7], CLASS_KEYS[12], CLASS_KEYS[13])

def _allocate_tenths(total_pct: float, class_keys: tuple[str, ...], seed: int) -> dict:
    total_tenths = round(total_pct * 10)
    rng = random.Random(seed)
    weights = [rng.uniform(0.2, 1.0) for _ in class_keys]
    weight_sum = sum(weights)
    exact = [total_tenths * weight / weight_sum for weight in weights]
    allocated = [math.floor(value) for value in exact]
    remaining = total_tenths - sum(allocated)
    order = sorted(
        range(len(class_keys)),
        key=lambda index: exact[index] - allocated[index],
        reverse=True,
    )
    for index in order[:remaining]:
        allocated[index] += 1
    return {
        class_key: tenths / 10
        for class_key, tenths in zip(class_keys, allocated)
    }


def classify_demo_records(records: list[dict] | None = None) -> list[dict]:
    """Create reproducible synthetic class shares, not a satellite classifier."""
    source = demo_data.get_districts() if records is None else records
    if not source:
        raise ValueError("Land-cover demo classification requires records.")

    classified = []
    seen_districts = set()
    for row in source:
        try:
            district_no = int(row["district_no"])
            vegetation_pct = float(row["vegetation_pct"])
            impervious_pct = float(row["impervious_pct"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("Record is missing valid land-cover percentages.") from exc
        if district_no in seen_districts:
            raise ValueError(f"Duplicate demo district number: {district_no}.")
        seen_districts.add(district_no)
        if (
            not math.isfinite(vegetation_pct)
            or not math.isfinite(impervious_pct)
            or vegetation_pct < 0
            or impervious_pct < 0
            or vegetation_pct + impervious_pct > 100.0001
        ):
            raise ValueError(f"Invalid cover percentages for demo district {district_no}.")

        residual_pct = max(0.0, 100.0 - vegetation_pct - impervious_pct)
        class_shares = {}
        class_shares.update(
            _allocate_tenths(vegetation_pct, VEGETATION_CLASSES, demo_data.DEMO_SEED + district_no * 17)
        )
        class_shares.update(
            _allocate_tenths(impervious_pct, IMPERVIOUS_CLASSES, demo_data.DEMO_SEED + district_no * 31)
        )
        class_shares.update(
            _allocate_tenths(residual_pct, RESIDUAL_CLASSES, demo_data.DEMO_SEED + district_no * 47)
        )
        classified.append(
            {
                "district_no": district_no,
                "name_fa": row.get("name_fa", f"منطقه {district_no} (نمونه)"),
                "name_en": row.get("name_en", f"District {district_no} (Demo)"),
                **class_shares,
                "total_pct": round(sum(class_shares.values()), 1),
                "vegetation_pct": vegetation_pct,
                "impervious_pct": impervious_pct,
                "data_status": demo_data.DATA_STATUS,
            }
        )
    return sorted(classified, key=lambda row: row["district_no"])


def mean_composition(records: list[dict]) -> dict[str, float]:
    if not records:
        raise ValueError("Cannot summarize empty land-cover records.")
    return {
        key: round(sum(float(row[key]) for row in records) / len(records), 1)
        for key in CLASS_KEYS
    }


def validate_classified_records(records: list[dict]) -> list[str]:
    errors = []
    if not isinstance(records, list) or not records:
        return ["records must be a non-empty list"]
    district_numbers = []
    for index, row in enumerate(records):
        missing = [key for key in CLASS_KEYS if key not in row]
        if missing:
            errors.append(f"row[{index}] missing classes: {missing}")
            continue
        shares = [row[key] for key in CLASS_KEYS]
        if any(
            isinstance(value, bool)
            or not isinstance(value, (int, float))
            or not math.isfinite(float(value))
            or not 0 <= float(value) <= 100
            for value in shares
        ):
            errors.append(f"row[{index}] has an invalid class percentage")
            continue
        if abs(sum(float(value) for value in shares) - 100.0) > 0.01:
            errors.append(f"row[{index}] class percentages do not sum to 100")
        district_numbers.append(row.get("district_no"))
    if len(district_numbers) != len(set(district_numbers)):
        errors.append("district numbers must be unique")
    return errors
