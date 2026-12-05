import json
import os
from datetime import datetime
from typing import Any, Mapping


def load_review_events(path: str) -> list[dict[str, Any]]:
    if not os.path.exists(path):
        return []
    with open(path, "r", encoding="utf-8") as review_file:
        events = json.load(review_file)
    if not isinstance(events, list) or not all(isinstance(event, dict) for event in events):
        raise ValueError(f"Officer review log must contain a JSON list of objects: {path}")
    return events


def apply_review_events(observations, events: list[dict[str, Any]]):
    latest_by_id = {}
    for event in events:
        if "obs_id" not in event or "status" not in event:
            raise ValueError("Officer review event must include obs_id and status")
        latest_by_id[event["obs_id"]] = event

    for index, row in observations.iterrows():
        event = latest_by_id.get(row["obs_id"])
        if event is not None:
            observations.at[index, "review_status"] = event["status"]
            observations.at[index, "officer_remarks"] = event.get("remarks", "")
    return observations


def append_review_event(path: str, obs_id: str, status: str, remarks: str, row: Mapping[str, Any]) -> None:
    os.makedirs(os.path.dirname(path), exist_ok=True)
    events = load_review_events(path)
    events.append({
        "obs_id": obs_id,
        "status": status,
        "remarks": remarks,
        "severity": row.get("severity", ""),
        "category": row.get("category", ""),
        "chainage": row.get("chainage", ""),
        "source_a": row.get("source_a", ""),
        "source_b": row.get("source_b", ""),
        "reviewed_at": datetime.now().astimezone().isoformat(timespec="seconds"),
    })
    temporary_path = f"{path}.tmp"
    with open(temporary_path, "w", encoding="utf-8") as review_file:
        json.dump(events, review_file, indent=2)
    os.replace(temporary_path, path)
