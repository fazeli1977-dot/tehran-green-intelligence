from math import ceil, isfinite, sqrt


def _mean(rows: list[dict], field: str) -> float:
    return sum(float(row[field]) for row in rows) / len(rows)


def _pearson(rows: list[dict], x_field: str, y_field: str) -> float | None:
    if len(rows) < 2:
        return None
    xs = [float(row[x_field]) for row in rows]
    ys = [float(row[y_field]) for row in rows]
    x_mean = sum(xs) / len(xs)
    y_mean = sum(ys) / len(ys)
    x_delta = [value - x_mean for value in xs]
    y_delta = [value - y_mean for value in ys]
    x_sum = sum(value**2 for value in x_delta)
    y_sum = sum(value**2 for value in y_delta)
    denominator = sqrt(x_sum * y_sum)
    if denominator == 0:
        return None
    return sum(x * y for x, y in zip(x_delta, y_delta)) / denominator


def summarize_heat(rows: list[dict]) -> dict:
    """Describe one cross-section of heat demo data; it is not a time trend."""
    if not rows:
        raise ValueError("Heat analysis requires at least one record.")

    required = ("lst_c", "vegetation_pct", "impervious_pct", "centroid_lat")
    for index, row in enumerate(rows):
        for field in required:
            try:
                value = float(row[field])
            except (KeyError, TypeError, ValueError) as exc:
                raise ValueError(f"Record {index} has invalid {field}.") from exc
            if not isfinite(value):
                raise ValueError(f"Record {index} has non-finite {field}.")

    by_temperature = sorted(rows, key=lambda row: float(row["lst_c"]), reverse=True)
    hot_count = max(1, ceil(len(rows) / 4))
    hot_rows = by_temperature[:hot_count]
    by_vegetation = sorted(rows, key=lambda row: float(row["vegetation_pct"]))
    group_size = len(rows) // 2
    low_vegetation = by_vegetation[:group_size]
    high_vegetation = by_vegetation[len(rows) - group_size :]

    by_latitude = sorted(rows, key=lambda row: float(row["centroid_lat"]))
    region_size = ceil(len(rows) / 3)
    regions = []
    for label, start, end in (
        ("south", 0, region_size),
        ("center", region_size, 2 * region_size),
        ("north", 2 * region_size, len(rows)),
    ):
        group = by_latitude[start:end]
        if group:
            regions.append(
                {
                    "region": label,
                    "count": len(group),
                    "mean_lst_c": round(_mean(group, "lst_c"), 1),
                    "mean_vegetation_pct": round(_mean(group, "vegetation_pct"), 1),
                    "mean_impervious_pct": round(_mean(group, "impervious_pct"), 1),
                }
            )

    return {
        "count": len(rows),
        "mean_lst_c": round(_mean(rows, "lst_c"), 1),
        "max_lst_c": round(max(float(row["lst_c"]) for row in rows), 1),
        "mean_vegetation_pct": round(_mean(rows, "vegetation_pct"), 1),
        "mean_impervious_pct": round(_mean(rows, "impervious_pct"), 1),
        "hot_sample_count": len(hot_rows),
        "hot_sample_mean_lst_c": round(_mean(hot_rows, "lst_c"), 1),
        "hot_sample_districts": sorted(
            int(row["district_no"]) for row in hot_rows
        ),
        "low_vegetation_mean_lst_c": round(_mean(low_vegetation, "lst_c"), 1),
        "high_vegetation_mean_lst_c": round(_mean(high_vegetation, "lst_c"), 1),
        "vegetation_lst_correlation": _pearson(rows, "vegetation_pct", "lst_c"),
        "regions": regions,
        "districts_by_lst": sorted(
            rows, key=lambda row: float(row["lst_c"]), reverse=True
        ),
    }
