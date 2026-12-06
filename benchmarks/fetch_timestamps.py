"""Explicitly refresh the archived USGS historical earthquake timestamp input."""

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

URL = (
    "https://earthquake.usgs.gov/fdsnws/event/1/query?format=geojson"
    "&starttime=2024-01-01&endtime=2024-01-02&orderby=time-asc"
)
DESTINATION = Path(__file__).parent / "data" / "usgs-2024-01-01.geojson"


def main():
    with urlopen(URL, timeout=60) as response:
        raw = response.read()
    data = json.loads(raw)
    times = [feature["properties"]["time"] for feature in data["features"]]
    if not times or any(type(value) is not int for value in times):
        raise ValueError("Expected nonempty USGS integer millisecond timestamps")
    DESTINATION.parent.mkdir(parents=True, exist_ok=True)
    DESTINATION.write_bytes(raw)
    manifest = dict(
        source_url=URL,
        documentation="https://earthquake.usgs.gov/earthquakes/feed/v1.0/geojson.php",
        retrieved_at_utc=datetime.now(timezone.utc).isoformat(),
        sha256=hashlib.sha256(raw).hexdigest(),
        records=len(times),
        minimum_epoch_ms=min(times),
        maximum_epoch_ms=max(times),
        field="features[].properties.time",
        unit="milliseconds since Unix epoch",
    )
    DESTINATION.with_suffix(".provenance.json").write_text(
        json.dumps(manifest, indent=2) + "\n"
    )
    print(f"Saved {len(times)} records to {DESTINATION}")


if __name__ == "__main__":
    main()
