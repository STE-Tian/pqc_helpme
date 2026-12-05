import polars as pl
def inspect(frame):
    ordered=frame.sort("open_time")
    gaps=ordered.with_columns(pl.col("open_time").diff().alias("delta")).filter(pl.col("delta")!=60000)
    bad=ordered.filter((pl.col("low")>pl.col("high"))|(pl.col("open")<pl.col("low"))|(pl.col("open")>pl.col("high"))|(pl.col("close")<pl.col("low"))|(pl.col("close")>pl.col("high"))|(pl.col("base_volume")<0)|(pl.col("available_at")<=pl.col("open_time")))
    return {"rows":ordered.height,"duplicate_timestamps":ordered.height-ordered["open_time"].n_unique(),"gap_count":gaps.height,"gaps":gaps.select("open_time","delta").to_dicts(),"invalid_rows":bad.height,"status":"OK" if not gaps.height and not bad.height else "BLOCKED"}
