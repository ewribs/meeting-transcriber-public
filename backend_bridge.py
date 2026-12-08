#!/usr/bin/env python3
"""JSON command bridge for the native SwiftUI front end.

The meeting catalog command remains intentionally lightweight.
Richer artifacts are loaded lazily for a selected meeting.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import sys
from typing import Any, Iterable


def _clean_text(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _normalize_participants(value: Any) -> list[str]:
    if not value:
        return []

    raw: Iterable[Any]
    if isinstance(value, str):
        raw = [value]
    else:
        raw = value

    participants: list[str] = []
    seen: set[str] = set()

    for item in raw:
        name = _clean_text(item)
        if not name:
            continue

        key = name.casefold()
        if key in seen:
            continue

        seen.add(key)
        participants.append(name)

    return participants


def _meeting_status(meeting: dict[str, Any]) -> str:
    explicit = _clean_text(
        meeting.get("publish_status")
        or meeting.get("status")
    )

    if explicit:
        lower = explicit.casefold()

        if lower == "published":
            return "Published"

        if lower == "unpublished":
            return "Unpublished"

        return explicit

    published = meeting.get("is_published")

    if not isinstance(published, bool):
        published = meeting.get("published")

    if isinstance(published, bool):
        return "Published" if published else "Unpublished"

    return "Published"


def normalize_meeting(
    meeting: dict[str, Any],
) -> dict[str, Any]:
    run = _clean_text(
        meeting.get("meeting_run")
        or meeting.get("run")
        or meeting.get("run_name")
        or meeting.get("directory")
        or meeting.get("id")
    )

    title = _clean_text(
        meeting.get("display_title")
        or meeting.get("title")
        or meeting.get("meeting_title")
        or run
    )

    meeting_datetime = _clean_text(
        meeting.get("meeting_datetime")
        or meeting.get("date")
        or meeting.get("meeting_date")
    )

    date = (
        meeting_datetime[:10]
        if len(meeting_datetime) >= 10
        else meeting_datetime
    )

    status = _meeting_status(meeting)

    return {
        "id": run or title,
        "run": run,
        "title": title,
        "date": date,
        "status": status,
        "is_published": status == "Published",
        "can_publish": status == "Unpublished",
        "participants": _normalize_participants(
            meeting.get("participants")
        ),
    }


def load_meeting_catalog() -> list[dict[str, Any]]:
    from meeting_selector import load_meeting_index

    return load_meeting_index()


def meetings_payload() -> dict[str, Any]:
    return {
        "schema_version": 4,
        "meetings": [
            normalize_meeting(item)
            for item in load_meeting_catalog()
        ],
    }


def meeting_detail_payload(run: str) -> dict[str, Any]:
    from meeting_detail_service import load_meeting_detail

    for meeting in load_meeting_catalog():
        meeting_run = _clean_text(
            meeting.get("meeting_run")
            or meeting.get("run")
        )

        if meeting_run != run:
            continue

        detail = load_meeting_detail(meeting)

        return {
            "schema_version": 6,
            "run": run,
            "summary": _clean_text(
                detail.get("summary")
            ),
            "transcript": _clean_text(
                detail.get("transcript")
            ),
            "topics": detail.get("topics", []),
            "decisions": detail.get("decisions", []),
            "commitments": detail.get("commitments", []),
            "open_questions": detail.get("open_questions", []),
            "follow_ups": detail.get("follow_ups", []),
            "processing": detail.get("processing"),
            "speakers": detail.get("speakers"),
            "has_summary": bool(
                detail.get("has_summary")
            ),
            "has_memory": bool(
                detail.get("has_memory")
            ),
        }

    raise ValueError(
        f"Meeting run not found: {run}"
    )





def meeting_delete_plan_payload(run: str) -> dict[str, Any]:
    from meeting_delete_service import resolve_unpublished_meeting_delete_plan

    for meeting in load_meeting_catalog():
        meeting_run = _clean_text(meeting.get("meeting_run") or meeting.get("run"))
        if meeting_run != run:
            continue
        if _meeting_status(meeting) == "Published":
            raise ValueError("Published meetings cannot be deleted from the local unpublished cleanup action.")
        return resolve_unpublished_meeting_delete_plan(run)

    raise ValueError(f"Meeting run not found: {run}")


def finalize_meeting_delete_payload(run: str) -> dict[str, Any]:
    from meeting_delete_service import finalize_unpublished_meeting_delete

    return finalize_unpublished_meeting_delete(run)


def meeting_unpublish_plan_payload(run: str) -> dict[str, Any]:
    from meeting_delete_service import resolve_published_meeting_unpublish_plan

    for meeting in load_meeting_catalog():
        meeting_run = _clean_text(meeting.get("meeting_run") or meeting.get("run"))
        if meeting_run != run:
            continue
        if _meeting_status(meeting) != "Published":
            raise ValueError("Only published meetings can be unpublished.")
        return resolve_published_meeting_unpublish_plan(run)

    raise ValueError(f"Meeting run not found: {run}")


def finalize_meeting_unpublish_payload(run: str) -> dict[str, Any]:
    from meeting_delete_service import finalize_published_meeting_unpublish

    return finalize_published_meeting_unpublish(run)

def audio_contract_payload(path: str) -> dict[str, Any]:
    from audio_contract import inspect_audio_contract

    return inspect_audio_contract(path)


def finalize_audio_recording_payload(
    source_path: str,
    output_path: str,
    sample_rate: int,
    channels: int,
) -> dict[str, Any]:
    from audio_contract import finalize_recording_to_m4a

    return finalize_recording_to_m4a(
        source_path,
        output_path,
        sample_rate=sample_rate,
        channels=channels,
    )


def publish_meeting_payload(
    run: str,
    *,
    dry_run: bool = False,
) -> dict[str, Any]:
    from pathlib import Path

    for meeting in load_meeting_catalog():
        meeting_run = _clean_text(
            meeting.get("meeting_run")
            or meeting.get("run")
        )

        if meeting_run != run:
            continue

        status = _meeting_status(meeting)

        location = _clean_text(
            meeting.get("location")
        )

        if not location:
            raise ValueError(
                f"Meeting location is unavailable: {run}"
            )

        if dry_run:
            return {
                "schema_version": 4,
                "run": run,
                "dry_run": True,
                "current_status": status,
                "location": location,
                "would_publish": status != "Published",
                "message": (
                    "Meeting is eligible for Publish & Archive."
                    if status != "Published"
                    else "Meeting is already published; no publish action would be taken."
                ),
            }

        if status == "Published":
            raise ValueError(
                f"Meeting is already published: {run}"
            )

        # Import only when an unpublished meeting is actually being
        # published. This keeps read-only bridge commands lightweight.
        from publish_workflow import publish_and_archive_meeting

        result = publish_and_archive_meeting(
            Path(location)
        )

        archived_path = result.get(
            "archived_path",
            "",
        )

        return {
            "schema_version": 4,
            "run": run,
            "dry_run": False,
            "status": "Published",
            "archived_path": str(archived_path),
        }

    raise ValueError(
        f"Meeting run not found: {run}"
    )



def _read_json_object(path) -> dict[str, Any]:
    try:
        payload = json.loads(
            path.read_text(encoding="utf-8")
        )
    except (OSError, json.JSONDecodeError):
        return {}

    return payload if isinstance(payload, dict) else {}


def sessions_payload() -> dict[str, Any]:
    from config import ARCHIVE_DIR
    from session_browser import (
        format_session_criteria,
        load_session_browser_entries,
    )

    sessions_dir = (
        ARCHIVE_DIR / "query_sessions"
    )

    entries = load_session_browser_entries(
        sessions_dir
    )

    sessions = []

    for entry in entries:
        payload = _read_json_object(
            entry.path
        )

        criteria_lines = [
            line
            for line in format_session_criteria(
                payload.get("selection_criteria")
            )
            if line.strip()
            and line.strip().casefold() != "criteria"
            and set(line.strip()) != {"-"}
        ]

        sessions.append(
            {
                "id": entry.name,
                "name": entry.name,
                "label": entry.label,
                "tooltip": entry.tooltip,
                "session_type": entry.session_type,
                "meeting_count": entry.meeting_count,
                "turn_count": entry.turn_count,
                "criteria": criteria_lines,
                "meeting_runs": [
                    str(run)
                    for run in payload.get("meeting_runs", [])
                ],
                "path": str(entry.path),
            }
        )

    return {
        "schema_version": 5,
        "sessions": sessions,
    }



def rename_meeting_payload(run: str, title: str) -> dict[str, Any]:
    from config import ARCHIVE_DIR, OUTPUT_DIR
    from meeting_rename import rename_meeting

    return rename_meeting(
        run,
        title,
        archive_dir=ARCHIVE_DIR,
        output_dir=OUTPUT_DIR,
    )


def refresh_all_sessions_payload() -> dict[str, Any]:
    """Refresh the saved member list of every Dynamic session.

    Sessions that are already current, have no matches, or fail are
    skipped; one bad session never blocks the others.
    """
    from config import ARCHIVE_DIR
    from session_browser import load_session_browser_entries

    refreshed: list[dict[str, Any]] = []
    failed = 0

    entries = load_session_browser_entries(
        ARCHIVE_DIR / "query_sessions"
    )

    for entry in entries:
        if entry.session_type != "Dynamic":
            continue

        name = entry.name

        try:
            result = refresh_session_payload(name)
        except Exception:
            failed += 1
            continue

        if result.get("result") == "refreshed":
            refreshed.append(
                {
                    "session_name": name,
                    "added": int(result.get("added", 0)),
                    "removed": int(result.get("removed", 0)),
                }
            )

    return {
        "schema_version": 1,
        "refreshed": refreshed,
        "failed": failed,
    }


def refresh_session_payload(
    session_name: str,
) -> dict[str, Any]:
    from context_service import resume_saved_session
    from query.sessions import (
        load_chat_session,
        save_chat_session,
    )
    from session_actions import (
        SessionAlreadyCurrent,
        refresh_dynamic_session,
    )

    session = load_chat_session(session_name)

    try:
        summary = refresh_dynamic_session(
            session_name=session_name,
            session=session,
            resume_session=resume_saved_session,
            save_session=save_chat_session,
        )
    except SessionAlreadyCurrent as exc:
        return {
            "schema_version": 6,
            "session_name": session_name,
            "result": "already_current",
            "added": 0,
            "removed": 0,
            "unchanged": int(exc.unchanged),
            "meeting_count": len(
                session.get("meeting_runs", [])
            ),
        }

    return {
        "schema_version": 6,
        "session_name": session_name,
        "result": "refreshed",
        "added": int(summary.added),
        "removed": int(summary.removed),
        "unchanged": int(summary.unchanged),
        "meeting_count": int(summary.meeting_count),
    }



def rename_session_payload(
    old_name: str,
    new_name: str,
) -> dict[str, Any]:
    from config import ARCHIVE_DIR
    from query.sessions import rename_chat_session
    from session_actions import rename_session

    renamed = rename_session(
        old_name=old_name,
        new_name=new_name,
        sessions_dir=(
            ARCHIVE_DIR / "query_sessions"
        ),
        rename=rename_chat_session,
    )

    return {
        "schema_version": 7,
        "old_name": old_name,
        "new_name": renamed,
        "renamed": renamed != old_name,
    }



def delete_session_payload(
    session_name: str,
) -> dict[str, Any]:
    from query.sessions import delete_chat_session
    from session_actions import delete_session

    delete_session(
        session_name=session_name,
        delete=delete_chat_session,
    )

    return {
        "schema_version": 8,
        "session_name": session_name,
        "deleted": True,
    }



def session_editor_payload(
    session_name: str | None = None,
) -> dict[str, Any]:
    from session_criteria_ui import (
        DEFAULT_HISTORY_LABEL,
        HISTORY_OPTIONS,
        edit_history_state,
    )

    if not session_name:
        return {
            "schema_version": 9,
            "mode": "create",
            "session_name": "",
            "person": "",
            "title": "",
            "topic": "",
            "history_options": list(HISTORY_OPTIONS),
            "selected_history_label":
                DEFAULT_HISTORY_LABEL,
            "custom_range_label": None,
            "people": [],
            "status": "",
            "exclude_title": "",
            "exclude_topic": "",
            "match": "all",
        }

    from query.sessions import load_chat_session

    session = load_chat_session(session_name)
    criteria = dict(
        session.get("selection_criteria") or {}
    )

    if not criteria:
        raise ValueError(
            "This fixed/manual session does not "
            "have dynamic criteria to edit."
        )

    (
        history_options,
        selected_history_label,
        custom_range_label,
    ) = edit_history_state(criteria)

    return {
        "schema_version": 9,
        "mode": "edit",
        "session_name": session_name,
        "person": criteria.get("person") or "",
        "title": criteria.get("title") or "",
        "topic": criteria.get("topic") or "",
        "history_options": history_options,
        "selected_history_label":
            selected_history_label,
        "custom_range_label":
            custom_range_label,
        "people": list(criteria.get("people") or []),
        "status": criteria.get("status") or "",
        "exclude_title":
            criteria.get("exclude_title") or "",
        "exclude_topic":
            criteria.get("exclude_topic") or "",
        "match": criteria.get("match") or "all",
    }


def create_dynamic_session_payload(
    session_name: str,
    person_text: str,
    title_text: str,
    topic_text: str,
    history_label: str,
    rules_json: str = "",
) -> dict[str, Any]:
    from config import ARCHIVE_DIR
    from query.session_context import (
        select_session_meetings,
    )
    from query.sessions import save_chat_session
    from session_actions import (
        CriteriaRequiredError,
        create_dynamic_session,
    )
    from session_criteria_ui import (
        build_create_criteria,
        criteria_present,
    )

    criteria = build_create_criteria(
        person_text=person_text,
        title_text=title_text,
        topic_text=topic_text,
        history_label=history_label,
    )

    from session_rules import with_rules

    criteria = with_rules(
        criteria,
        _parse_rules_json(rules_json) or {},
    )

    if not criteria_present(criteria):
        raise CriteriaRequiredError(
            "Choose at least one criterion or "
            "a rolling history window."
        )

    summary = create_dynamic_session(
        session_name=session_name,
        criteria=criteria,
        sessions_dir=(
            ARCHIVE_DIR / "query_sessions"
        ),
        select_meetings=select_session_meetings,
        save_session=save_chat_session,
    )

    return {
        "schema_version": 9,
        "session_name": session_name.strip(),
        "added": int(summary.added),
        "removed": int(summary.removed),
        "unchanged": int(summary.unchanged),
        "meeting_count": int(summary.meeting_count),
    }


def edit_dynamic_session_payload(
    session_name: str,
    person_text: str,
    title_text: str,
    topic_text: str,
    history_label: str,
    rules_json: str | None = None,
) -> dict[str, Any]:
    from query.session_context import (
        select_session_meetings,
    )
    from query.sessions import (
        load_chat_session,
        save_chat_session,
    )
    from session_actions import (
        CriteriaRequiredError,
        edit_dynamic_session,
    )
    from session_criteria_ui import (
        build_edit_criteria,
        criteria_present,
        edit_history_state,
    )

    session = load_chat_session(session_name)
    saved_criteria = dict(
        session.get("selection_criteria") or {}
    )

    (
        _history_options,
        _selected_history_label,
        custom_range_label,
    ) = edit_history_state(saved_criteria)

    criteria = build_edit_criteria(
        person_text=person_text,
        title_text=title_text,
        topic_text=topic_text,
        selected_history_label=history_label,
        custom_range_label=custom_range_label,
        saved_start_date=(
            saved_criteria.get("start_date")
        ),
        saved_end_date=(
            saved_criteria.get("end_date")
        ),
    )

    from session_rules import saved_rules, with_rules

    new_rules = _parse_rules_json(rules_json)
    criteria = with_rules(
        criteria,
        saved_rules(saved_criteria)
        if new_rules is None
        else new_rules,
    )

    if not criteria_present(criteria):
        raise CriteriaRequiredError(
            "Choose at least one criterion or "
            "a rolling history window."
        )

    summary = edit_dynamic_session(
        session_name=session_name,
        session=session,
        criteria=criteria,
        select_meetings=select_session_meetings,
        save_session=save_chat_session,
    )

    return {
        "schema_version": 9,
        "session_name": session_name,
        "added": int(summary.added),
        "removed": int(summary.removed),
        "unchanged": int(summary.unchanged),
        "meeting_count": int(summary.meeting_count),
    }




def _parse_rules_json(
    rules_json: str | None,
) -> dict[str, Any] | None:
    """None when no rules were supplied; {} clears; else the raw rules."""
    if rules_json is None or not str(rules_json).strip():
        return None

    try:
        raw = json.loads(rules_json)
    except json.JSONDecodeError as exc:
        raise ValueError("Rules must be valid JSON.") from exc

    if not isinstance(raw, dict):
        raise ValueError("Rules must be a JSON object.")

    return raw


def preview_criteria_payload(
    person_text: str,
    title_text: str,
    topic_text: str,
    history_label: str,
    rules_json: str = "",
) -> dict[str, Any]:
    from query.session_context import (
        select_session_meetings,
    )
    from session_criteria_ui import (
        build_create_criteria,
        criteria_present,
    )
    from session_rules import with_rules

    criteria = with_rules(
        build_create_criteria(
            person_text=person_text,
            title_text=title_text,
            topic_text=topic_text,
            history_label=history_label,
        ),
        _parse_rules_json(rules_json) or {},
    )

    if not criteria_present(criteria):
        return {
            "schema_version": 12,
            "match_count": 0,
            "meetings": [],
            "has_criteria": False,
        }

    selected = list(select_session_meetings(criteria))
    selected.reverse()  # newest first

    return {
        "schema_version": 12,
        "match_count": len(selected),
        "has_criteria": True,
        "meetings": [
            {
                "run": str(item.get("meeting_run", "")),
                "title": str(item.get("display_title", "")),
                "participants": list(
                    item.get("participants", [])
                ),
            }
            for item in selected[:8]
        ],
    }


def _session_membership_payload(
    session_name: str,
    meeting_runs_json: str,
    *,
    adding: bool,
) -> dict[str, Any]:
    from config import ARCHIVE_DIR
    from query.sessions import (
        load_chat_session,
        save_chat_session,
    )
    from session_actions import (
        SessionAlreadyCurrent,
        add_meetings_to_fixed_session,
        remove_meetings_from_fixed_session,
    )

    try:
        raw_runs = json.loads(meeting_runs_json)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Meeting selection contains invalid JSON."
        ) from exc

    if not isinstance(raw_runs, list):
        raise ValueError("Meeting selection must be a list.")

    runs = [
        str(run).strip()
        for run in raw_runs
        if str(run).strip()
    ]

    if not runs:
        raise ValueError("Select at least one meeting.")

    session = load_chat_session(session_name)

    try:
        if adding:
            unavailable = [
                run
                for run in runs
                if not (
                    (ARCHIVE_DIR / run / "meeting_memory.json")
                    .exists()
                )
            ]

            if unavailable:
                preview = ", ".join(unavailable[:3])
                if len(unavailable) > 3:
                    preview += (
                        f" and {len(unavailable) - 3} more"
                    )
                raise ValueError(
                    "Sessions need published/archived meetings. "
                    f"Publish these first: {preview}"
                )

            summary = add_meetings_to_fixed_session(
                session_name=session_name,
                session=session,
                meeting_dirs=[ARCHIVE_DIR / run for run in runs],
                save_session=save_chat_session,
            )
        else:
            summary = remove_meetings_from_fixed_session(
                session_name=session_name,
                session=session,
                meeting_runs=runs,
                save_session=save_chat_session,
            )
    except SessionAlreadyCurrent as exc:
        return {
            "schema_version": 13,
            "session_name": session_name,
            "result": "already_current",
            "added": 0,
            "removed": 0,
            "unchanged": int(exc.unchanged),
            "meeting_count": len(session.get("meeting_runs", [])),
        }

    return {
        "schema_version": 13,
        "session_name": session_name,
        "result": "added" if adding else "removed",
        "added": int(summary.added),
        "removed": int(summary.removed),
        "unchanged": int(summary.unchanged),
        "meeting_count": int(summary.meeting_count),
    }


def add_session_meetings_payload(
    session_name: str,
    meeting_runs_json: str,
) -> dict[str, Any]:
    return _session_membership_payload(
        session_name, meeting_runs_json, adding=True
    )


def remove_session_meetings_payload(
    session_name: str,
    meeting_runs_json: str,
) -> dict[str, Any]:
    return _session_membership_payload(
        session_name, meeting_runs_json, adding=False
    )


def _folders_file():
    from config import ARCHIVE_DIR

    return ARCHIVE_DIR / "meeting_folders.json"


def _folders_result(folders: list[dict]) -> dict[str, Any]:
    return {
        "schema_version": 14,
        "folders": [
            {
                "name": folder["name"],
                "meeting_runs": list(folder["meeting_runs"]),
            }
            for folder in folders
        ],
    }


def _parse_runs_json(meeting_runs_json: str) -> list[str]:
    try:
        raw = json.loads(meeting_runs_json)
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Meeting selection contains invalid JSON."
        ) from exc

    if not isinstance(raw, list):
        raise ValueError("Meeting selection must be a list.")

    runs = [str(run).strip() for run in raw if str(run).strip()]

    if not runs:
        raise ValueError("Select at least one meeting.")

    return runs


def folders_payload() -> dict[str, Any]:
    from meeting_folders import load_folders

    return _folders_result(load_folders(_folders_file()))


def reorder_folders_payload(names_json: str) -> dict[str, Any]:
    from meeting_folders import reorder_folders

    try:
        names = json.loads(names_json)
    except json.JSONDecodeError as exc:
        raise ValueError("Folder order contains invalid JSON.") from exc

    if not isinstance(names, list):
        raise ValueError("Folder order must be a list.")

    return _folders_result(reorder_folders(_folders_file(), names))


def _session_order_file():
    from config import ARCHIVE_DIR

    return ARCHIVE_DIR / "sidebar_order.json"


def _session_order_result(order: dict[str, list[str]]) -> dict[str, Any]:
    return {
        "schema_version": 18,
        "dynamic": list(order.get("dynamic", [])),
        "fixed": list(order.get("fixed", [])),
    }


def session_order_payload() -> dict[str, Any]:
    from sidebar_order import load_order

    return _session_order_result(load_order(_session_order_file()))


def save_session_order_payload(
    kind: str,
    names_json: str,
) -> dict[str, Any]:
    from sidebar_order import save_order

    try:
        names = json.loads(names_json)
    except json.JSONDecodeError as exc:
        raise ValueError("Session order contains invalid JSON.") from exc

    if not isinstance(names, list):
        raise ValueError("Session order must be a list.")

    return _session_order_result(
        save_order(_session_order_file(), kind, names)
    )


def create_folder_payload(name: str) -> dict[str, Any]:
    from meeting_folders import create_folder

    return _folders_result(create_folder(_folders_file(), name))


def rename_folder_payload(
    old_name: str,
    new_name: str,
) -> dict[str, Any]:
    from meeting_folders import rename_folder

    return _folders_result(
        rename_folder(_folders_file(), old_name, new_name)
    )


def delete_folder_payload(name: str) -> dict[str, Any]:
    from meeting_folders import delete_folder

    return _folders_result(delete_folder(_folders_file(), name))


def add_folder_meetings_payload(
    name: str,
    meeting_runs_json: str,
) -> dict[str, Any]:
    from meeting_folders import add_meetings

    return _folders_result(
        add_meetings(
            _folders_file(),
            name,
            _parse_runs_json(meeting_runs_json),
        )
    )


def remove_folder_meetings_payload(
    name: str,
    meeting_runs_json: str,
) -> dict[str, Any]:
    from meeting_folders import remove_meetings

    return _folders_result(
        remove_meetings(
            _folders_file(),
            name,
            _parse_runs_json(meeting_runs_json),
        )
    )


def meeting_context_payload(
    meeting_runs_json: str,
) -> dict[str, Any]:
    from context_service import (
        build_ad_hoc_context,
    )
    from meeting_selector import (
        load_meeting_index,
    )
    from query_presentation import (
        format_session_prep,
    )

    try:
        raw_runs = json.loads(
            meeting_runs_json
        )
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Meeting selection is not valid JSON."
        ) from exc

    if not isinstance(raw_runs, list):
        raise ValueError(
            "Meeting selection must be a list."
        )

    meeting_runs = [
        str(run).strip()
        for run in raw_runs
        if str(run).strip()
    ]

    bundle = build_ad_hoc_context(
        meeting_runs,
        load_meeting_index(),
    )

    prep = dict(
        bundle["prep"]
    )

    prep_text = format_session_prep(
        prep,
        "MEETING CONTEXT",
    )

    selected = list(
        bundle["selected"]
    )

    return {
        "schema_version": 14,
        "meeting_count": int(
            prep.get(
                "meeting_count",
                len(selected),
            )
        ),
        "meeting_runs": [
            item["meeting_run"]
            for item in selected
        ],
        "meeting_labels": [
            (
                f"{item['meeting_run'][:10]} | "
                f"{item.get('display_title', item['meeting_run'])}"
            )
            for item in selected
        ],
        "prep_text": prep_text,
    }



def save_meeting_context_session_payload(
    session_name: str,
    meeting_runs_json: str,
    conversation_json: str,
) -> dict[str, Any]:
    from pathlib import Path

    from config import ARCHIVE_DIR
    from query.sessions import save_chat_session
    from session_actions import save_fixed_session

    try:
        raw_runs = json.loads(
            meeting_runs_json
        )
        raw_history = json.loads(
            conversation_json
        )
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Meeting context session request contains invalid JSON."
        ) from exc

    if not isinstance(raw_runs, list):
        raise ValueError(
            "Meeting selection must be a list."
        )

    if not isinstance(raw_history, list):
        raise ValueError(
            "Conversation history must be a list."
        )

    meeting_runs = [
        str(run).strip()
        for run in raw_runs
        if str(run).strip()
    ]

    if not meeting_runs:
        raise ValueError(
            "Select at least one meeting before saving a session."
        )

    meeting_dirs = []
    unavailable_runs = []

    for meeting_run in meeting_runs:
        meeting_dir = (
            ARCHIVE_DIR
            / meeting_run
        )

        if not (
            meeting_dir.exists()
            and (
                meeting_dir
                / "meeting_memory.json"
            ).exists()
        ):
            unavailable_runs.append(
                meeting_run
            )
            continue

        meeting_dirs.append(
            meeting_dir
        )

    if unavailable_runs:
        preview = ", ".join(
            unavailable_runs[:3]
        )

        if len(unavailable_runs) > 3:
            preview += (
                f" and {len(unavailable_runs) - 3} more"
            )

        raise ValueError(
            "Save as Session requires published/archived meetings. "
            "Publish these meetings first: "
            f"{preview}"
        )

    history = []

    for item in raw_history:
        if not isinstance(item, dict):
            continue

        role = str(
            item.get("role", "")
        ).strip()
        content = str(
            item.get("content", "")
        ).strip()

        if (
            role in {"user", "assistant"}
            and content
        ):
            history.append(
                {
                    "role": role,
                    "content": content,
                }
            )

    saved_name = save_fixed_session(
        session_name=session_name,
        meeting_dirs=meeting_dirs,
        history=history,
        sessions_dir=(
            ARCHIVE_DIR
            / "query_sessions"
        ),
        save_session=save_chat_session,
    )

    return {
        "schema_version": 15,
        "session_name": saved_name,
        "meeting_count": len(
            meeting_dirs
        ),
        "turn_count": len(history) // 2,
    }



def meeting_context_query_plan_payload(
    meeting_runs_json: str,
    user_prompt: str,
    conversation_json: str,
    query_mode: str = "normal",
) -> dict[str, Any]:
    from app_settings import (
        load_app_settings,
    )
    from context_service import (
        build_ad_hoc_context,
    )
    from meeting_selector import (
        load_meeting_index,
    )
    from query.synthesis import (
        synthesis_plan_payload,
    )

    if query_mode != "synthesis":
        return {
            "schema_version": 17,
            "mode": "normal",
            "estimated_prompt_tokens": 0,
            "direct_token_budget": 0,
            "chunk_count": 0,
            "inference_calls": 1,
            "meeting_count": 0,
            "hardware_label": "",
            "profile": "",
            "status_text": "Qwen is working…",
        }

    prompt = user_prompt.strip()

    if not prompt:
        raise ValueError(
            "Enter a question for the selected meeting context."
        )

    try:
        raw_runs = json.loads(
            meeting_runs_json
        )
        raw_history = json.loads(
            conversation_json
        )
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Meeting context plan contains invalid JSON."
        ) from exc

    if not isinstance(raw_runs, list):
        raise ValueError(
            "Meeting selection must be a list."
        )

    if not isinstance(raw_history, list):
        raise ValueError(
            "Conversation history must be a list."
        )

    meeting_runs = [
        str(run).strip()
        for run in raw_runs
        if str(run).strip()
    ]

    history = []

    for item in raw_history:
        if not isinstance(item, dict):
            continue

        role = str(
            item.get("role", "")
        ).strip()
        content = str(
            item.get("content", "")
        ).strip()

        if (
            role in {"user", "assistant"}
            and content
        ):
            history.append(
                {
                    "role": role,
                    "content": content,
                }
            )

    bundle = build_ad_hoc_context(
        meeting_runs,
        load_meeting_index(),
    )

    context = bundle["context"]

    settings = load_app_settings()

    execution_profile = str(
        settings.get(
            "performance_profile",
            "Auto",
        )
        or "Auto"
    )

    plan = synthesis_plan_payload(
        prompt,
        context.get(
            "meeting_memories"
        )
        or [],
        context.get(
            "selected_meetings"
        )
        or [],
        history,
        execution_profile=execution_profile,
    )

    return {
        "schema_version": 17,
        **plan,
    }


def meeting_context_query_payload(
    meeting_runs_json: str,
    user_prompt: str,
    conversation_json: str,
    query_mode: str = "normal",
) -> dict[str, Any]:
    import time

    from app_settings import (
        load_app_settings,
    )
    from context_service import (
        build_ad_hoc_context,
    )
    from execution_telemetry import (
        record_execution_telemetry,
    )
    from meeting_selector import (
        load_meeting_index,
    )
    from query.chat import run_query
    from query.changes import (
        run_changes_query,
    )
    from query.synthesis import (
        run_synthesis_query,
    )
    from query_presentation import (
        format_query_finished_status,
    )

    prompt = user_prompt.strip()

    if not prompt:
        raise ValueError(
            "Enter a question for the selected meeting context."
        )

    try:
        raw_runs = json.loads(
            meeting_runs_json
        )
        raw_history = json.loads(
            conversation_json
        )
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Meeting context request contains invalid JSON."
        ) from exc

    if not isinstance(raw_runs, list):
        raise ValueError(
            "Meeting selection must be a list."
        )

    if not isinstance(raw_history, list):
        raise ValueError(
            "Conversation history must be a list."
        )

    meeting_runs = [
        str(run).strip()
        for run in raw_runs
        if str(run).strip()
    ]

    history = []

    for item in raw_history:
        if not isinstance(item, dict):
            continue

        role = str(
            item.get("role", "")
        ).strip()

        content = str(
            item.get("content", "")
        ).strip()

        if (
            role in {"user", "assistant"}
            and content
        ):
            history.append(
                {
                    "role": role,
                    "content": content,
                }
            )

    bundle = build_ad_hoc_context(
        meeting_runs,
        load_meeting_index(),
    )

    context = bundle["context"]

    settings = load_app_settings()

    execution_profile = str(
        settings.get(
            "performance_profile",
            "Auto",
        )
        or "Auto"
    )

    started_at = time.perf_counter()

    if query_mode == "synthesis":
        response, execution_metadata = (
            run_synthesis_query(
                prompt,
                context.get(
                    "meeting_memories"
                )
                or [],
                context.get(
                    "selected_meetings"
                )
                or [],
                history,
                return_execution_metadata=True,
                execution_profile=
                    execution_profile,
            )
        )
    elif query_mode == "changes":
        (
            response,
            execution_metadata,
            _changes_comparison,
        ) = run_changes_query(
            prompt,
            context.get(
                "meeting_memories"
            )
            or [],
            context.get(
                "selected_meetings"
            )
            or [],
            execution_profile=
                execution_profile,
        )
    else:
        response, execution_metadata = run_query(
            prompt,
            context["merged_memory"],
            history,
            include_grounded=True,
            print_output=False,
            meeting_memories=context.get(
                "meeting_memories"
            ),
            selected_meetings=context.get(
                "selected_meetings"
            ),
            topic_filter=context.get(
                "topic_filter"
            ),
            return_execution_metadata=True,
            execution_profile=execution_profile,
        )

    elapsed_seconds = (
        time.perf_counter()
        - started_at
    )

    record_execution_telemetry(
        execution_metadata,
        elapsed_seconds=elapsed_seconds,
    )

    return {
        "schema_version": 14,
        "assistant_response": response,
        "elapsed_seconds": round(
            elapsed_seconds,
            3,
        ),
        "status_text":
            format_query_finished_status(
                execution_metadata,
                execution_profile,
            ),
        "execution_mode":
            execution_metadata.get(
                "mode",
                "direct",
            ),
        "inference_calls": int(
            execution_metadata.get(
                "inference_calls",
                1,
            )
        ),
    }


def session_detail_payload(
    session_name: str,
) -> dict[str, Any]:
    from context_service import (
        build_saved_session_context,
    )
    from query_presentation import (
        format_session_prep,
    )

    bundle = build_saved_session_context(
        session_name
    )

    session = dict(bundle["session"])
    prep = dict(bundle["prep"])
    selection_criteria = (
        bundle.get("selection_criteria")
        or {}
    )

    history = []

    for item in session.get(
        "conversation_history",
        [],
    ):
        role = _clean_text(
            item.get("role")
        )
        content = _clean_text(
            item.get("content")
        )

        if (
            role not in {"user", "assistant"}
            or not content
        ):
            continue

        history.append(
            {
                "role": role,
                "content": content,
            }
        )

    prep_text = format_session_prep(
        prep,
        f"SESSION: {session_name}",
        selection_criteria=(
            selection_criteria
        ),
    )

    return {
        "schema_version": 10,
        "session_name": session_name,
        "meeting_count": int(
            prep.get("meeting_count", 0)
        ),
        "turn_count": len(history) // 2,
        "meeting_runs": list(
            session.get(
                "meeting_runs",
                [],
            )
        ),
        "prep_text": prep_text,
        "conversation": history,
    }



def session_query_payload(
    session_name: str,
    user_prompt: str,
    query_mode: str = "normal",
) -> dict[str, Any]:
    import time

    from app_settings import load_app_settings
    from context_service import (
        build_saved_session_context,
    )
    from conversation_service import (
        append_query_exchange,
    )
    from execution_telemetry import (
        record_execution_telemetry,
    )
    from query.chat import run_query
    from query.changes import (
        run_changes_query,
    )
    from query_presentation import (
        format_query_finished_status,
    )

    prompt = user_prompt.strip()
    if not prompt:
        raise ValueError(
            "Enter a question for the session."
        )

    bundle = build_saved_session_context(
        session_name
    )

    session = bundle["session"]
    context = bundle["context"]
    meeting_dirs = list(
        bundle["meeting_dirs"]
    )

    settings = load_app_settings()
    execution_profile = (
        settings.get(
            "performance_profile",
            "Auto",
        )
        or "Auto"
    )

    started_at = time.perf_counter()

    if query_mode == "changes":
        (
            response,
            execution_metadata,
            _changes_comparison,
        ) = run_changes_query(
            prompt,
            context.get(
                "meeting_memories"
            )
            or [],
            context.get(
                "selected_meetings"
            )
            or [],
            execution_profile=
                execution_profile,
        )
    else:
        (
            response,
            execution_metadata,
        ) = run_query(
            prompt,
            context["merged_memory"],
            session.get(
                "conversation_history",
                [],
            ),
            include_grounded=True,
            print_output=False,
            meeting_memories=context.get(
                "meeting_memories"
            ),
            selected_meetings=context.get(
                "selected_meetings"
            ),
            topic_filter=context.get(
                "topic_filter"
            ),
            return_execution_metadata=True,
            execution_profile=execution_profile,
        )

    elapsed_seconds = (
        time.perf_counter()
        - started_at
    )

    record_execution_telemetry(
        execution_metadata,
        elapsed_seconds=elapsed_seconds,
    )

    history = append_query_exchange(
        session,
        meeting_dirs,
        user_prompt=prompt,
        assistant_response=response,
    )

    return {
        "schema_version": 11,
        "session_name": session_name,
        "assistant_response": response,
        "turn_count": len(history) // 2,
        "elapsed_seconds": round(
            elapsed_seconds,
            3,
        ),
        "status_text":
            format_query_finished_status(
                execution_metadata,
                execution_profile,
            ),
        "execution_mode":
            execution_metadata.get(
                "mode",
                "direct",
            ),
        "inference_calls": int(
            execution_metadata.get(
                "inference_calls",
                1,
            )
        ),
    }




def session_changes_payload(
    session_name: str,
    force: bool = False,
) -> dict[str, Any]:
    import time
    from datetime import datetime

    from app_settings import load_app_settings
    from context_service import (
        build_saved_session_context,
    )
    from query.changes import (
        NotEnoughMeetingsForChangesError,
        prepare_changes_comparison,
        run_changes_query,
    )
    from query.sessions import (
        load_chat_session,
        save_session_changes_cache,
    )

    bundle = build_saved_session_context(
        session_name
    )
    context = bundle["context"]
    meeting_memories = (
        context.get("meeting_memories") or []
    )
    selected_meetings = (
        context.get("selected_meetings") or []
    )

    try:
        current_comparison = prepare_changes_comparison(
            meeting_memories,
            selected_meetings,
        )
    except NotEnoughMeetingsForChangesError:
        current_comparison = None

    session = load_chat_session(session_name)
    cached = session.get("changes_cache")
    if not isinstance(cached, dict):
        cached = None

    if cached is not None and not force:
        current_previous_run = (
            current_comparison.get("previous_run")
            if current_comparison
            else None
        )
        current_latest_run = (
            current_comparison.get("latest_run")
            if current_comparison
            else None
        )
        is_stale = (
            cached.get("previous_run")
            != current_previous_run
            or cached.get("latest_run")
            != current_latest_run
        )

        return {
            "schema_version": 14,
            "session_name": session_name,
            "available": bool(cached.get("available", True)),
            "previous_run": cached.get("previous_run"),
            "previous_label": cached.get("previous_label"),
            "latest_run": cached.get("latest_run"),
            "latest_label": cached.get("latest_label"),
            "markdown": str(cached.get("markdown") or ""),
            "elapsed_seconds": float(
                cached.get("elapsed_seconds") or 0.0
            ),
            "generated_at": cached.get("generated_at"),
            "is_cached": True,
            "is_stale": is_stale,
            "current_previous_run": current_previous_run,
            "current_previous_label": (
                current_comparison.get("previous_label")
                if current_comparison
                else None
            ),
            "current_latest_run": current_latest_run,
            "current_latest_label": (
                current_comparison.get("latest_label")
                if current_comparison
                else None
            ),
        }

    if current_comparison is None:
        return {
            "schema_version": 14,
            "session_name": session_name,
            "available": False,
            "previous_run": None,
            "previous_label": None,
            "latest_run": None,
            "latest_label": None,
            "markdown": (
                "At least two meetings are required "
                "to compare what changed."
            ),
            "elapsed_seconds": 0.0,
            "generated_at": None,
            "is_cached": False,
            "is_stale": False,
            "current_previous_run": None,
            "current_previous_label": None,
            "current_latest_run": None,
            "current_latest_label": None,
        }

    settings = load_app_settings()
    execution_profile = str(
        settings.get(
            "performance_profile",
            "Auto",
        )
        or "Auto"
    )

    started_at = time.perf_counter()
    response, _execution_metadata, comparison = (
        run_changes_query(
            "",
            meeting_memories,
            selected_meetings,
            execution_profile=execution_profile,
        )
    )
    elapsed_seconds = time.perf_counter() - started_at
    generated_at = datetime.now().astimezone().isoformat(
        timespec="seconds"
    )

    cache = {
        "available": True,
        "previous_run": comparison["previous_run"],
        "previous_label": comparison["previous_label"],
        "latest_run": comparison["latest_run"],
        "latest_label": comparison["latest_label"],
        "markdown": response,
        "elapsed_seconds": round(elapsed_seconds, 3),
        "generated_at": generated_at,
    }
    save_session_changes_cache(session_name, cache)

    return {
        "schema_version": 14,
        "session_name": session_name,
        **cache,
        "is_cached": False,
        "is_stale": False,
        "current_previous_run": comparison["previous_run"],
        "current_previous_label": comparison["previous_label"],
        "current_latest_run": comparison["latest_run"],
        "current_latest_label": comparison["latest_label"],
    }



def _search_scope_runs(
    folder_name: str,
    session_name: str,
) -> set[str] | None:
    """Meeting runs a scoped search may look at; None means everything."""
    folder_name = (folder_name or "").strip()
    session_name = (session_name or "").strip()

    if folder_name:
        from meeting_folders import load_folders

        for folder in load_folders(_folders_file()):
            if folder["name"] == folder_name:
                return set(folder["meeting_runs"])

        raise ValueError(f"No folder named {folder_name!r}.")

    if session_name:
        from query.sessions import load_chat_session

        session = load_chat_session(session_name)
        return {
            str(run) for run in session.get("meeting_runs", [])
        }

    return None


def global_search_payload(
    query: str,
    scope_folder: str = "",
    scope_session: str = "",
) -> dict[str, Any]:
    from config import ARCHIVE_DIR
    from global_search import global_search

    catalog = load_meeting_catalog()
    scope_runs = _search_scope_runs(scope_folder, scope_session)

    if scope_runs is not None:
        catalog = [
            meeting
            for meeting in catalog
            if str(
                meeting.get("meeting_run") or meeting.get("run") or ""
            ) in scope_runs
        ]

    results = global_search(
        query,
        catalog,
        ARCHIVE_DIR / "query_sessions",
    )

    # A scoped search looks inside meetings only; sessions are not
    # themselves members of a folder or another session.
    sessions = [] if scope_runs is not None else results["sessions"]

    return {
        "schema_version": 17,
        "query": query.strip(),
        "meetings": results["meetings"],
        "sessions": sessions,
    }


def favorite_prompts_payload() -> dict[str, Any]:
    from prompt_favorites import (
        load_prompt_favorites,
    )

    return {
        "schema_version": 16,
        "favorites": load_prompt_favorites(),
    }


def save_favorite_prompts_payload(
    favorites_json: str,
) -> dict[str, Any]:
    from prompt_favorites import (
        save_custom_prompt_favorites,
    )

    try:
        raw = json.loads(
            favorites_json
        )
    except json.JSONDecodeError as exc:
        raise ValueError(
            "Favorite prompts are not valid JSON."
        ) from exc

    if not isinstance(raw, list):
        raise ValueError(
            "Favorite prompts must be a list."
        )

    favorites = (
        save_custom_prompt_favorites(
            raw
        )
    )

    return {
        "schema_version": 16,
        "favorites": favorites,
    }



def backup_state_payload() -> dict[str, Any]:
    from state_backup import (
        backup_state,
        default_keeps,
        default_mirror,
        default_paths,
        default_project_dir,
    )

    archive_dir, backup_root = default_paths()
    keep_local, keep_mirror = default_keeps()
    return backup_state(
        archive_dir,
        backup_root,
        project_dir=default_project_dir(),
        mirror_dir=default_mirror(),
        keep=keep_local,
        mirror_keep=keep_mirror,
    )


def backup_settings_payload() -> dict[str, Any]:
    from state_backup import (
        backup_status,
        default_keeps,
        default_mirror,
        default_paths,
    )

    _archive_dir, backup_root = default_paths()
    mirror_dir = default_mirror()
    keep_local, keep_mirror = default_keeps()

    return {
        "schema_version": 1,
        "settings": {
            "mirror_dir": str(mirror_dir) if mirror_dir else "",
            "keep_local": keep_local,
            "keep_mirror": keep_mirror,
        },
        "status": backup_status(backup_root, mirror_dir),
    }


def save_backup_settings_payload(
    mirror_dir: str,
    keep_local: int,
    keep_mirror: int,
) -> dict[str, Any]:
    from pathlib import Path

    from app_settings import load_app_settings, save_app_settings
    from state_backup import default_paths

    text = str(mirror_dir or "").strip()

    if text:
        path = Path(text).expanduser()

        if not path.is_absolute():
            raise ValueError(
                "The second backup folder must be a full path, "
                "for example /Volumes/Transcribe/Backups."
            )

        _archive_dir, backup_root = default_paths()
        resolved = path.resolve()
        local_root = backup_root.resolve()

        if resolved == local_root or local_root in resolved.parents:
            raise ValueError(
                "The second backup folder cannot be inside the "
                "local backup folder."
            )

        text = str(path)

    for label, value in (
        ("On this Mac", keep_local),
        ("In the second folder", keep_mirror),
    ):
        if not 1 <= int(value) <= 500:
            raise ValueError(
                f"Backups to keep ({label}) must be between 1 and 500."
            )

    settings = load_app_settings()
    settings.update(
        {
            "backup_mirror_dir": text,
            "backup_keep_local": int(keep_local),
            "backup_keep_mirror": int(keep_mirror),
        }
    )
    save_app_settings(settings)

    return backup_settings_payload()


def _voice_readiness(settings: dict, people_count: int) -> tuple[bool, str]:
    """(ready, reason). Voice recognition needs the voice tools and at least
    one fingerprinted person."""
    if not settings.get("voice_python"):
        return False, (
            "The voice tools are not set up on this Mac yet. "
            "In Terminal, run: python3 voice_cli.py set-python PATH_TO_PYTHON"
        )
    if people_count < 1:
        return False, (
            "No voices are fingerprinted yet. Name a few people first "
            "(python3 voice_cli.py unknowns)."
        )
    return True, ""


def voice_settings_payload(
    store_path: Any = None,
    log_path: Any = None,
) -> dict[str, Any]:
    from app_settings import load_app_settings
    import voice_auto
    import voice_profiles
    import voice_service

    settings = load_app_settings()

    try:
        people_count = len(
            voice_profiles.VoiceStore.load(
                store_path or voice_service.STORE_PATH
            ).people()
        )
    except Exception:
        people_count = 0

    ready, reason = _voice_readiness(settings, people_count)

    return {
        "schema_version": 1,
        "settings": {
            "enabled": bool(settings.get("voice_recognition_enabled")),
            "update_participants": bool(
                settings.get("voice_update_participants", True)
            ),
            "pending_days": voice_service.pending_days_setting(settings),
        },
        "status": {
            "ready": ready,
            "reason": reason,
            "people_count": people_count,
            "recent": voice_auto.recent_log(
                5, log_path or voice_auto.LOG_PATH
            ),
        },
    }


def save_voice_settings_payload(
    enabled: str,
    update_participants: str,
    pending_days: str | None = None,
    store_path: Any = None,
    log_path: Any = None,
) -> dict[str, Any]:
    from app_settings import load_app_settings, save_app_settings

    values = {}

    for label, value in (
        ("enabled", enabled),
        ("update_participants", update_participants),
    ):
        text = str(value).strip().lower()

        if text not in ("on", "off"):
            raise ValueError(f"{label} must be on or off.")

        values[label] = text == "on"

    days = None

    if pending_days is not None:
        try:
            days = int(str(pending_days).strip())
        except ValueError:
            days = -1

        if not 0 <= days <= 3650:
            raise ValueError(
                "Keep time must be a number of days from 0 (never delete) to 3650."
            )

    current = voice_settings_payload(store_path, log_path)

    if values["enabled"] and not current["status"]["ready"]:
        raise ValueError(current["status"]["reason"])

    settings = load_app_settings()
    settings.update(
        {
            "voice_recognition_enabled": values["enabled"],
            "voice_update_participants": values["update_participants"],
        }
    )

    if days is not None:
        settings["voice_pending_days"] = days

    save_app_settings(settings)

    return voice_settings_payload(store_path, log_path)


def _voice_review_context():
    import config
    import voice_profiles
    import voice_service

    store = voice_profiles.VoiceStore.load(voice_service.STORE_PATH)
    return (
        config.OUTPUT_DIR,
        config.MEETINGS_DIR,
        config.ARCHIVE_DIR,
        voice_service.PENDING_DIR,
        store,
    )


def voice_groups_payload() -> dict[str, Any]:
    import voice_review

    output_dir, _meetings, archive_dir, pending_dir, store = (
        _voice_review_context()
    )
    _runs, groups = voice_review.build_groups(
        output_dir, archive_dir, pending_dir, store
    )
    state = voice_review.load_state()

    described = []
    for group in groups:
        info = voice_review.describe_group(group)
        info["status"] = voice_review.group_status(group, state)
        described.append(info)

    return {
        "schema_version": 1,
        "groups": described,
        "people": sorted(
            (person.name for person in store.people()),
            key=str.casefold,
        ),
    }


def voice_group_clips_payload(
    group_id: str,
    count: int = 3,
) -> dict[str, Any]:
    import voice_review

    output_dir, meetings_dir, archive_dir, pending_dir, store = (
        _voice_review_context()
    )
    runs, groups = voice_review.build_groups(
        output_dir, archive_dir, pending_dir, store
    )
    group = voice_review.find_group(groups, group_id)
    clips = voice_review.make_group_clips(
        group,
        runs,
        meetings_dir,
        archive_dir,
        voice_review.CLIPS_DIR,
        count=max(1, min(int(count), 6)),
    )

    return {"schema_version": 1, "clips": clips}


def voice_name_group_payload(
    group_id: str,
    name: str,
) -> dict[str, Any]:
    import voice_review
    import voice_service

    output_dir, _meetings, archive_dir, pending_dir, store = (
        _voice_review_context()
    )
    runs, groups = voice_review.build_groups(
        output_dir, archive_dir, pending_dir, store
    )
    group = voice_review.find_group(groups, group_id)
    result = voice_review.name_group(
        group, runs, name, store, pending_dir, archive_dir
    )
    store.save(voice_service.STORE_PATH)

    # Re-check every meeting against the new fingerprints, using the ones
    # already saved. Naming has succeeded either way, so a problem here is
    # reported but never undoes it.
    try:
        counts = voice_review.rematch_everything(
            output_dir, archive_dir, pending_dir, store
        )
        rematch = {**counts, "summary": voice_review.rematch_summary(counts)}
    except Exception as error:
        rematch = {"error": str(error)}

    return {"schema_version": 1, **result, "rematch": rematch}


def _meeting_run(run: str):
    import voice_review

    output_dir, meetings_dir, archive_dir, pending_dir, store = (
        _voice_review_context()
    )
    folder = voice_review.find_run(run, output_dir, archive_dir)
    return folder, output_dir, meetings_dir, archive_dir, pending_dir, store


def voice_meeting_payload(run: str) -> dict[str, Any]:
    import voice_review

    folder, _o, _m, _a, pending_dir, store = _meeting_run(run)
    payload = voice_review.meeting_voices(folder, pending_dir)
    payload["people"] = sorted(
        (person.name for person in store.people()), key=str.casefold)
    payload["schema_version"] = 1
    return payload


def voice_meeting_clips_payload(
    run: str,
    voice_id: str,
    count: int = 3,
) -> dict[str, Any]:
    import voice_review

    folder, _o, meetings_dir, archive_dir, _p, _s = _meeting_run(run)
    clips = voice_review.make_voice_clips(
        folder, voice_id, meetings_dir, archive_dir, voice_review.CLIPS_DIR,
        count=max(1, min(int(count), 6)))
    return {"schema_version": 1, "clips": clips}


def voice_meeting_name_payload(
    run: str,
    voice_id: str,
    name: str,
    also_similar: str = "no",
) -> dict[str, Any]:
    import voice_review
    import voice_service

    folder, output_dir, _m, archive_dir, pending_dir, store = _meeting_run(run)
    result = voice_review.name_meeting_voice(
        folder, voice_id, name, store, pending_dir, archive_dir,
        only_this=str(also_similar).strip().lower() != "yes")
    store.save(voice_service.STORE_PATH)

    try:
        counts = voice_review.rematch_everything(
            output_dir, archive_dir, pending_dir, store,
            refresh_index_anyway=True)
        rematch = {**counts, "summary": voice_review.rematch_summary(counts)}
    except Exception as error:
        rematch = {"error": str(error)}

    return {"schema_version": 1, **result, "rematch": rematch}


def voice_meeting_change_payload(
    run: str,
    voice_id: str,
    name: str,
) -> dict[str, Any]:
    import voice_review
    import voice_service

    folder, output_dir, _m, archive_dir, pending_dir, store = _meeting_run(run)
    result = voice_review.correct_meeting_voice(
        folder, voice_id, name, store, pending_dir, archive_dir)
    store.save(voice_service.STORE_PATH)

    try:
        counts = voice_review.rematch_everything(
            output_dir, archive_dir, pending_dir, store,
            refresh_index_anyway=True)
        rematch = {**counts, "summary": voice_review.rematch_summary(counts)}
    except Exception as error:
        rematch = {"error": str(error)}

    return {"schema_version": 1, **result, "rematch": rematch}


def _names_roots():
    from pathlib import Path

    from app_settings import APP_SUPPORT_DIR

    return (Path(APP_SUPPORT_DIR) / "catch_up",
            Path(APP_SUPPORT_DIR) / "catch_up_backups")


def meeting_names_status_payload(run: str) -> dict[str, Any]:
    import names_refresh

    folder, _o, _m, _a, _p, _s = _meeting_run(run)
    staging, backups = _names_roots()
    return {"schema_version": 1, **names_refresh.status(folder, staging, backups)}


def meeting_names_rebuild_payload(run: str) -> dict[str, Any]:
    """Rebuild the meeting with today's names in a staging folder (minutes)."""
    import catch_up
    import names_refresh

    folder, _o, _m, _a, _p, _s = _meeting_run(run)
    staging, backups = _names_roots()
    # The pipeline prints progress lines; the app reads stdout as JSON. They go
    # to stderr, and the latest step is kept in a file the app polls.
    progress_file = staging / folder.name / names_refresh.PROGRESS
    with contextlib.redirect_stdout(names_refresh.ProgressTee(sys.stderr, progress_file)):
        result = catch_up.rebuild(folder, staging)
    if result.get("state") != "built":
        raise RuntimeError(result.get("reason") or "the rebuild did not finish")
    return {"schema_version": 1, **names_refresh.status(folder, staging, backups)}


def meeting_names_apply_payload(run: str) -> dict[str, Any]:
    import catch_up
    import names_refresh

    folder, _o, _m, archive_dir, _p, _s = _meeting_run(run)
    staging, backups = _names_roots()
    with contextlib.redirect_stdout(sys.stderr):
        catch_up.apply(folder, staging, backups, archive_dir)
        catch_up.refresh_dashboard(archive_dir, folder)
    return {"schema_version": 1, **names_refresh.status(folder, staging, backups)}


def meeting_names_discard_payload(run: str) -> dict[str, Any]:
    import names_refresh

    folder, _o, _m, _a, _p, _s = _meeting_run(run)
    staging, backups = _names_roots()
    names_refresh.discard(folder, staging)
    return {"schema_version": 1, **names_refresh.status(folder, staging, backups)}


def meeting_names_preview_payload(run: str) -> dict[str, Any]:
    import names_refresh

    folder, _o, _m, _a, _p, _s = _meeting_run(run)
    staging, _backups = _names_roots()
    return {"schema_version": 1, **names_refresh.preview(folder, staging)}


def meeting_names_undo_payload(run: str) -> dict[str, Any]:
    import catch_up
    import names_refresh

    folder, _o, _m, archive_dir, _p, _s = _meeting_run(run)
    staging, backups = _names_roots()
    catch_up.undo(folder, backups, archive_dir)
    with contextlib.redirect_stdout(sys.stderr):
        catch_up.refresh_dashboard(archive_dir, folder)
    names_refresh.discard(folder, staging)
    return {"schema_version": 1, **names_refresh.status(folder, staging, backups)}


def voice_recent_meetings_payload() -> dict[str, Any]:
    import voice_review

    output_dir, _m, archive_dir, _p, _s = _voice_review_context()
    return {
        "schema_version": 1,
        "meetings": voice_review.recent_meetings(output_dir, archive_dir),
    }


def voice_clips_clear_payload() -> dict[str, Any]:
    import voice_review

    return {"schema_version": 1, "removed": voice_review.clear_clips()}


def voice_group_state_payload(
    group_id: str,
    action: str,
) -> dict[str, Any]:
    import voice_review

    output_dir, _meetings, archive_dir, pending_dir, store = (
        _voice_review_context()
    )
    _runs, groups = voice_review.build_groups(
        output_dir, archive_dir, pending_dir, store
    )
    group = voice_review.find_group(groups, group_id)
    state = voice_review.load_state()
    voice_review.set_group_status(group, action, state)
    voice_review.save_state(state)

    return {
        "schema_version": 1,
        "status": voice_review.group_status(group, state),
    }


def startup_retention_payload() -> dict[str, Any]:
    from startup_maintenance import run_startup_retention

    return run_startup_retention()

def preferences_payload() -> dict[str, Any]:
    from app_settings import load_app_settings
    from config import ARCHIVE_DIR, OUTPUT_DIR
    from hardware_profile import detect_hardware_profile
    from llm_backend import (
        backend_preference_options,
        resolve_backend_preference,
    )
    from ollama_models import (
        discover_installed_ollama_models,
    )
    from performance_profile import (
        PERFORMANCE_PROFILE_NAMES,
        performance_profile_options,
        resolve_performance_profile,
    )
    from preferences_ui import (
        CONTEXT_SIZE_OPTIONS,
        archive_status_text,
        merge_model_choices,
        model_status_text,
    )

    settings = load_app_settings()

    configured_model = str(
        settings.get("llm_model")
        or ""
    ).strip()

    configured_mlx_model = str(
        settings.get("mlx_model")
        or "Qwen/Qwen3-30B-A3B-MLX-6bit"
    ).strip()

    requested_backend = str(
        settings.get("llm_backend")
        or "auto"
    ).strip().lower()

    requested_profile = str(
        settings.get("performance_profile")
        or "Auto"
    ).strip()

    context_mode = str(
        settings.get("llm_context_mode")
        or "profile_default"
    ).strip()
    context_override = (
        int(settings.get("llm_context_size", 0) or 0)
        if context_mode == "override"
        else 0
    )

    hardware = detect_hardware_profile()
    resolved = resolve_performance_profile(
        requested_profile,
        context_size_override=context_override,
        hardware=hardware,
    )
    resolved_backend = resolve_backend_preference(
        requested_backend,
        hardware=hardware,
    )

    installed_models, discovery_error = (
        discover_installed_ollama_models()
    )

    model_choices = merge_model_choices(
        installed_models,
        configured_model,
    )

    # Downloaded MLX models for the dropdown. Never let a problem reading the
    # model cache break the preferences screen.
    try:
        from model_store import mlx_model_choices

        mlx_choices = mlx_model_choices(configured_mlx_model)
    except Exception:
        mlx_choices = []

    return {
        "schema_version": 16,
        "settings": {
            "performance_profile": requested_profile,
            "llm_backend": requested_backend,
            "output_dir": str(
                settings.get("output_dir")
                or OUTPUT_DIR
            ),
            "archive_dir": str(
                settings.get("archive_dir")
                or ARCHIVE_DIR
            ),
            "recordings_dir": str(
                settings.get("recordings_dir")
                or ""
            ),
            "llm_model": configured_model,
            "mlx_model": configured_mlx_model,
            "llm_context_size": context_override,
            "llm_context_mode": context_mode,
            "m4a_retention_days": int(
                settings.get(
                    "m4a_retention_days",
                    30,
                )
                or 30
            ),
            "archived_m4a_retention_days": int(
                settings.get(
                    "archived_m4a_retention_days",
                    365,
                )
                if settings.get(
                    "archived_m4a_retention_days"
                )
                is not None
                else 365
            ),
        },
        "backend_options": backend_preference_options(),
        "resolved_llm_backend": {
            "requested_name": resolved_backend.requested_name,
            "resolved_name": resolved_backend.resolved_name,
            "effective_model": (
                configured_mlx_model
                if resolved_backend.resolved_name == "mlx"
                else configured_model
            ),
            "reason": resolved_backend.reason,
            "mlx_available": resolved_backend.mlx_available,
            "auto_eligible": resolved_backend.auto_eligible,
        },
        "performance_profiles": list(
            PERFORMANCE_PROFILE_NAMES
        ),
        "performance_profile_options": performance_profile_options(),
        "hardware_profile": {
            "display_label": hardware.display_label,
            "chip_name": str(getattr(hardware, "chip_name", "") or ""),
            "memory_gb": int(getattr(hardware, "memory_gb", 0) or 0),
            "performance_class": str(
                getattr(hardware, "performance_class", "") or ""
            ),
        },
        "resolved_performance_profile": {
            "requested_name": resolved.requested_name,
            "resolved_name": resolved.resolved_name,
            "context_size_tokens": resolved.context_size_tokens,
            "direct_token_budget": resolved.direct_token_budget,
            "chunk_source_token_budget": resolved.chunk_source_token_budget,
            "chunk_overlap_tokens": resolved.chunk_overlap_tokens,
            "hardware_label": resolved.hardware_label,
            "reason": resolved.reason,
            "context_mode": context_mode,
            "context_override_tokens": context_override,
        },
        "context_size_options": [
            {
                "label": label,
                "value": int(value),
            }
            for label, value
            in CONTEXT_SIZE_OPTIONS
        ],
        "installed_models": model_choices,
        "installed_mlx_models": mlx_choices,
        "model_status": model_status_text(
            configured_model,
            installed_models,
            discovery_error,
        ),
        "archive_status": archive_status_text(
            str(
                settings.get("archive_dir")
                or ARCHIVE_DIR
            )
        ),
        "model_discovery_error":
            discovery_error,
    }


def llm_backend_preview_payload(llm_backend: str) -> dict[str, Any]:
    from app_settings import load_app_settings
    from hardware_profile import detect_hardware_profile
    from llm_backend import (
        BACKEND_PREFERENCE_VALUES,
        normalize_backend_preference,
        resolve_backend_preference,
    )

    normalized = normalize_backend_preference(llm_backend)
    if str(llm_backend or "").strip().lower() not in {
        "auto", "ollama", "mlx", "mlx-lm"
    }:
        raise ValueError(f"Unknown AI backend: {llm_backend}")
    if normalized not in BACKEND_PREFERENCE_VALUES:
        raise ValueError(f"Unknown AI backend: {llm_backend}")

    settings = load_app_settings()
    resolved = resolve_backend_preference(
        normalized,
        hardware=detect_hardware_profile(),
    )
    ollama_model = str(settings.get("llm_model") or "qwen3:8b").strip()
    mlx_model = str(
        settings.get("mlx_model")
        or "Qwen/Qwen3-30B-A3B-MLX-6bit"
    ).strip()

    return {
        "requested_name": resolved.requested_name,
        "resolved_name": resolved.resolved_name,
        "effective_model": (
            mlx_model if resolved.resolved_name == "mlx" else ollama_model
        ),
        "reason": resolved.reason,
        "mlx_available": resolved.mlx_available,
        "auto_eligible": resolved.auto_eligible,
    }


def performance_profile_preview_payload(
    performance_profile: str,
    llm_context_size: int,
) -> dict[str, Any]:
    from hardware_profile import detect_hardware_profile
    from performance_profile import (
        PERFORMANCE_PROFILE_NAMES,
        resolve_performance_profile,
    )

    if performance_profile not in PERFORMANCE_PROFILE_NAMES:
        raise ValueError(
            "Unknown performance profile: "
            f"{performance_profile}"
        )

    if llm_context_size < 0:
        raise ValueError(
            "Ollama context size must be zero or a positive integer."
        )

    resolved = resolve_performance_profile(
        performance_profile,
        context_size_override=int(llm_context_size),
        hardware=detect_hardware_profile(),
    )

    return {
        "requested_name": resolved.requested_name,
        "resolved_name": resolved.resolved_name,
        "context_size_tokens": resolved.context_size_tokens,
        "direct_token_budget": resolved.direct_token_budget,
        "chunk_source_token_budget": resolved.chunk_source_token_budget,
        "chunk_overlap_tokens": resolved.chunk_overlap_tokens,
        "hardware_label": resolved.hardware_label,
        "reason": resolved.reason,
        "context_mode": "override" if llm_context_size > 0 else "profile_default",
        "context_override_tokens": int(llm_context_size) if llm_context_size > 0 else 0,
    }


def save_preferences_payload(
    performance_profile: str,
    llm_backend: str,
    output_dir: str,
    archive_dir: str,
    recordings_dir: str,
    llm_model: str,
    llm_context_size: int,
    m4a_retention_days: int,
    archived_m4a_retention_days: int,
    mlx_model: str | None = None,
) -> dict[str, Any]:
    from pathlib import Path

    from app_settings import (
        load_app_settings,
        save_app_settings,
    )
    from preferences_ui import (
        validate_preferences,
    )
    from llm_backend import (
        BACKEND_PREFERENCE_VALUES,
        normalize_backend_preference,
    )
    from performance_profile import (
        PERFORMANCE_PROFILE_NAMES,
    )

    validation = validate_preferences(
        output_dir,
        archive_dir,
        llm_model,
    )

    if validation is not None:
        raise ValueError(
            f"{validation.title}: "
            f"{validation.message}"
        )

    raw_backend = str(llm_backend or "").strip().lower()
    if raw_backend not in {"auto", "ollama", "mlx", "mlx-lm"}:
        raise ValueError(f"Unknown AI backend: {llm_backend}")
    normalized_backend = normalize_backend_preference(raw_backend)
    if normalized_backend not in BACKEND_PREFERENCE_VALUES:
        raise ValueError(f"Unknown AI backend: {llm_backend}")

    if performance_profile not in PERFORMANCE_PROFILE_NAMES:
        raise ValueError(
            "Unknown performance profile: "
            f"{performance_profile}"
        )

    if llm_context_size < 0:
        raise ValueError(
            "Ollama context size must be "
            "zero or a positive integer."
        )

    if m4a_retention_days < 0:
        raise ValueError(
            "Local M4A retention cannot "
            "be negative."
        )

    if archived_m4a_retention_days < 0:
        raise ValueError(
            "Archived M4A retention cannot "
            "be negative."
        )

    new_mlx_model = (mlx_model or "").strip()
    if new_mlx_model and (
        any(ch.isspace() for ch in new_mlx_model)
        or len(new_mlx_model) > 200
    ):
        raise ValueError(
            f"Invalid MLX model name: {new_mlx_model!r}"
        )

    settings = load_app_settings()

    if new_mlx_model:
        # Only change it when a model was chosen; saving other preferences
        # leaves the MLX model as it was.
        settings["mlx_model"] = new_mlx_model

    settings.update(
        {
            "performance_profile":
                performance_profile,
            "llm_backend":
                normalized_backend,
            "output_dir":
                output_dir.strip(),
            "archive_dir":
                archive_dir.strip(),
            "recordings_dir":
                recordings_dir.strip(),
            "llm_model":
                llm_model.strip(),
            "llm_context_size":
                int(llm_context_size) if llm_context_size > 0 else 0,
            "llm_context_mode":
                "override" if llm_context_size > 0 else "profile_default",
            "m4a_retention_days":
                int(m4a_retention_days),
            "archived_m4a_retention_days":
                int(
                    archived_m4a_retention_days
                ),
        }
    )

    save_app_settings(settings)

    archive_path = Path(
        archive_dir
    ).expanduser()

    archive_message = (
        "Archive is currently available."
        if archive_path.exists()
        and archive_path.is_dir()
        else (
            "Archive is currently unavailable "
            "or not mounted. Publishing will "
            "require that location to be "
            "available."
        )
    )

    return {
        "schema_version": 12,
        "saved": True,
        "message": (
            "Preferences saved.\n\n"
            f"{archive_message}\n\n"
            "New settings will be used by "
            "subsequent Meeting Transcriber "
            "operations. Any operation already "
            "running will continue with the "
            "settings it started with."
        ),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Meeting Transcriber backend bridge"
    )

    subparsers = parser.add_subparsers(
        dest="command",
        required=True,
    )

    subparsers.add_parser(
        "meetings",
        help="Return the unified meeting catalog as JSON",
    )

    detail_parser = subparsers.add_parser(
        "meeting-detail",
        help="Return rich detail for one meeting run",
    )
    detail_parser.add_argument("run")

    publish_parser = subparsers.add_parser(
        "publish-meeting",
        help="Publish and archive one unpublished meeting run",
    )
    publish_parser.add_argument("run")
    publish_parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate the publish request without changing files",
    )

    delete_plan_parser = subparsers.add_parser(
        "meeting-delete-plan",
        help="Return the files associated with one unpublished meeting",
    )
    delete_plan_parser.add_argument("run")

    finalize_delete_parser = subparsers.add_parser(
        "finalize-meeting-delete",
        help="Finalize bookkeeping after an unpublished meeting has been moved to Trash",
    )
    finalize_delete_parser.add_argument("run")

    unpublish_plan_parser = subparsers.add_parser(
        "meeting-unpublish-plan",
        help="Return the archive path and references for one published meeting",
    )
    unpublish_plan_parser.add_argument("run")

    finalize_unpublish_parser = subparsers.add_parser(
        "finalize-meeting-unpublish",
        help="Refresh archive indexes after a published meeting has been moved to Trash",
    )
    finalize_unpublish_parser.add_argument("run")

    subparsers.add_parser(
        "sessions",
        help="Return saved query sessions as JSON",
    )

    rename_meeting_parser = subparsers.add_parser(
        "rename-meeting",
        help="Change how a meeting's title is displayed",
    )
    rename_meeting_parser.add_argument("run")
    rename_meeting_parser.add_argument("title")

    subparsers.add_parser(
        "backup-settings",
        help="Return backup settings and status as JSON",
    )

    save_backup_settings_parser = subparsers.add_parser(
        "save-backup-settings",
        help="Save backup settings",
    )
    save_backup_settings_parser.add_argument("mirror_dir")
    save_backup_settings_parser.add_argument("keep_local", type=int)
    save_backup_settings_parser.add_argument("keep_mirror", type=int)

    subparsers.add_parser(
        "voice-settings",
        help="Return voice recognition settings and status as JSON",
    )

    save_voice_settings_parser = subparsers.add_parser(
        "save-voice-settings",
        help="Save voice recognition settings",
    )
    save_voice_settings_parser.add_argument("enabled")
    save_voice_settings_parser.add_argument("update_participants")
    save_voice_settings_parser.add_argument(
        "pending_days",
        nargs="?",
        default=None,
    )

    subparsers.add_parser(
        "voice-groups",
        help="Return recurring unnamed voices as JSON",
    )

    voice_clips_parser = subparsers.add_parser(
        "voice-group-clips",
        help="Save short audio clips of a recurring unnamed voice",
    )
    voice_clips_parser.add_argument("group_id")
    voice_clips_parser.add_argument("count", type=int, nargs="?", default=3)

    voice_name_parser = subparsers.add_parser(
        "voice-name-group",
        help="Name every voice in a recurring unnamed group",
    )
    voice_name_parser.add_argument("group_id")
    voice_name_parser.add_argument("name")

    voice_meeting_parser = subparsers.add_parser(
        "voice-meeting",
        help="List the voices in one meeting as JSON",
    )
    voice_meeting_parser.add_argument("run")

    voice_meeting_clips_parser = subparsers.add_parser(
        "voice-meeting-clips",
        help="Save short clips of one voice in one meeting",
    )
    voice_meeting_clips_parser.add_argument("run")
    voice_meeting_clips_parser.add_argument("voice_id")
    voice_meeting_clips_parser.add_argument(
        "count", type=int, nargs="?", default=3)

    voice_meeting_name_parser = subparsers.add_parser(
        "voice-meeting-name",
        help="Name one voice in one meeting",
    )
    voice_meeting_name_parser.add_argument("run")
    voice_meeting_name_parser.add_argument("voice_id")
    voice_meeting_name_parser.add_argument("name")
    voice_meeting_name_parser.add_argument(
        "also_similar", nargs="?", default="no")

    voice_meeting_change_parser = subparsers.add_parser(
        "voice-meeting-change",
        help="Change the name of one voice in one meeting",
    )
    voice_meeting_change_parser.add_argument("run")
    voice_meeting_change_parser.add_argument("voice_id")
    voice_meeting_change_parser.add_argument("name")

    meeting_names_status_parser = subparsers.add_parser(
        "meeting-names-status",
        help="Say whether a meeting needs updating with newly named voices",
    )
    meeting_names_status_parser.add_argument("run")

    meeting_names_rebuild_parser = subparsers.add_parser(
        "meeting-names-rebuild",
        help="Rebuild a meeting with today's names in a staging folder",
    )
    meeting_names_rebuild_parser.add_argument("run")

    meeting_names_apply_parser = subparsers.add_parser(
        "meeting-names-apply",
        help="Apply the rebuilt meeting (originals are saved)",
    )
    meeting_names_apply_parser.add_argument("run")

    meeting_names_discard_parser = subparsers.add_parser(
        "meeting-names-discard",
        help="Throw away a rebuilt meeting that was not applied",
    )
    meeting_names_discard_parser.add_argument("run")

    meeting_names_preview_parser = subparsers.add_parser(
        "meeting-names-preview",
        help="Show the rebuilt summary and what changed, before applying",
    )
    meeting_names_preview_parser.add_argument("run")

    meeting_names_undo_parser = subparsers.add_parser(
        "meeting-names-undo",
        help="Put back the originals saved by the last apply",
    )
    meeting_names_undo_parser.add_argument("run")

    subparsers.add_parser(
        "voice-recent-meetings",
        help="List recent meetings that have voice information",
    )

    subparsers.add_parser(
        "voice-clips-clear",
        help="Delete saved listening clips",
    )

    voice_state_parser = subparsers.add_parser(
        "voice-group-state",
        help="Hide, ignore or restore a recurring unnamed group",
    )
    voice_state_parser.add_argument("group_id")
    voice_state_parser.add_argument(
        "action",
        choices=["hide", "ignore", "restore"],
    )

    subparsers.add_parser(
        "refresh-all-sessions",
        help="Refresh every saved dynamic session",
    )

    refresh_parser = subparsers.add_parser(
        "refresh-session",
        help="Refresh one saved dynamic session",
    )
    refresh_parser.add_argument("session_name")

    rename_parser = subparsers.add_parser(
        "rename-session",
        help="Rename one saved session",
    )
    rename_parser.add_argument("old_name")
    rename_parser.add_argument("new_name")

    delete_parser = subparsers.add_parser(
        "delete-session",
        help="Delete one saved session",
    )
    delete_parser.add_argument("session_name")

    editor_parser = subparsers.add_parser(
        "session-editor",
        help="Return create/edit metadata for a dynamic session",
    )
    editor_parser.add_argument(
        "session_name",
        nargs="?",
        default=None,
    )

    create_parser = subparsers.add_parser(
        "create-dynamic-session",
        help="Create a saved dynamic session",
    )
    create_parser.add_argument("session_name")
    create_parser.add_argument("person_text")
    create_parser.add_argument("title_text")
    create_parser.add_argument("topic_text")
    create_parser.add_argument("history_label")
    create_parser.add_argument("rules_json", nargs="?", default="")

    edit_parser = subparsers.add_parser(
        "edit-dynamic-session",
        help="Edit criteria for a saved dynamic session",
    )
    edit_parser.add_argument("session_name")
    edit_parser.add_argument("person_text")
    edit_parser.add_argument("title_text")
    edit_parser.add_argument("topic_text")
    edit_parser.add_argument("history_label")
    edit_parser.add_argument("rules_json", nargs="?", default=None)

    preview_parser = subparsers.add_parser(
        "preview-criteria",
        help="Preview which meetings a set of rules would match",
    )
    preview_parser.add_argument("person_text")
    preview_parser.add_argument("title_text")
    preview_parser.add_argument("topic_text")
    preview_parser.add_argument("history_label")
    preview_parser.add_argument("rules_json", nargs="?", default="")

    subparsers.add_parser(
        "folders",
        help="List meeting folders",
    )

    reorder_folders_parser = subparsers.add_parser(
        "reorder-folders",
        help="Save the order of the meeting folders",
    )
    reorder_folders_parser.add_argument("names_json")

    subparsers.add_parser(
        "session-order",
        help="Return the manual sidebar order of sessions",
    )

    save_session_order_parser = subparsers.add_parser(
        "save-session-order",
        help="Save the manual sidebar order of one kind of session",
    )
    save_session_order_parser.add_argument("kind")
    save_session_order_parser.add_argument("names_json")

    create_folder_parser = subparsers.add_parser(
        "create-folder", help="Create a meeting folder"
    )
    create_folder_parser.add_argument("name")

    rename_folder_parser = subparsers.add_parser(
        "rename-folder", help="Rename a meeting folder"
    )
    rename_folder_parser.add_argument("old_name")
    rename_folder_parser.add_argument("new_name")

    delete_folder_parser = subparsers.add_parser(
        "delete-folder",
        help="Delete a meeting folder (meetings are kept)",
    )
    delete_folder_parser.add_argument("name")

    for command_name, help_text in (
        ("add-folder-meetings", "Add meetings to a folder"),
        ("remove-folder-meetings", "Remove meetings from a folder"),
    ):
        folder_membership_parser = subparsers.add_parser(
            command_name, help=help_text
        )
        folder_membership_parser.add_argument("name")
        folder_membership_parser.add_argument("meeting_runs_json")

    for command_name, help_text in (
        ("add-session-meetings", "Add meetings to a fixed session"),
        ("remove-session-meetings", "Remove meetings from a fixed session"),
    ):
        membership_parser = subparsers.add_parser(
            command_name, help=help_text
        )
        membership_parser.add_argument("session_name")
        membership_parser.add_argument("meeting_runs_json")

    meeting_context_parser = subparsers.add_parser(
        "meeting-context",
        help="Build ad-hoc context for selected meetings",
    )
    meeting_context_parser.add_argument(
        "meeting_runs_json"
    )

    save_meeting_context_session_parser = subparsers.add_parser(
        "save-meeting-context-session",
        help="Save the current ad-hoc meeting context as a fixed session",
    )
    save_meeting_context_session_parser.add_argument(
        "session_name"
    )
    save_meeting_context_session_parser.add_argument(
        "meeting_runs_json"
    )
    save_meeting_context_session_parser.add_argument(
        "conversation_json"
    )

    meeting_context_query_plan_parser = subparsers.add_parser(
        "meeting-context-query-plan",
        help="Plan an ad-hoc meeting context query without running the model",
    )
    meeting_context_query_plan_parser.add_argument(
        "meeting_runs_json"
    )
    meeting_context_query_plan_parser.add_argument(
        "user_prompt"
    )
    meeting_context_query_plan_parser.add_argument(
        "conversation_json"
    )
    meeting_context_query_plan_parser.add_argument(
        "query_mode",
        nargs="?",
        default="normal",
    )

    meeting_context_query_parser = subparsers.add_parser(
        "meeting-context-query",
        help="Query an ad-hoc selected meeting context",
    )
    meeting_context_query_parser.add_argument(
        "meeting_runs_json"
    )
    meeting_context_query_parser.add_argument(
        "user_prompt"
    )
    meeting_context_query_parser.add_argument(
        "conversation_json"
    )
    meeting_context_query_parser.add_argument(
        "query_mode",
        nargs="?",
        default="normal",
    )

    session_detail_parser = subparsers.add_parser(
        "session-detail",
        help="Return resumed context and conversation for one saved session",
    )
    session_detail_parser.add_argument(
        "session_name"
    )

    session_query_parser = subparsers.add_parser(
        "session-query",
        help="Run and persist one query against a saved session",
    )
    session_query_parser.add_argument(
        "session_name"
    )
    session_query_parser.add_argument(
        "user_prompt"
    )
    session_query_parser.add_argument(
        "query_mode",
        nargs="?",
        default="normal",
    )



    session_changes_parser = subparsers.add_parser(
        "session-changes",
        help=(
            "Compare the two most recent meetings "
            "in a saved session"
        ),
    )
    session_changes_parser.add_argument(
        "session_name"
    )
    session_changes_parser.add_argument(
        "--force",
        action="store_true",
        help="Regenerate Changes instead of returning the saved comparison",
    )


    global_search_parser = subparsers.add_parser(
        "global-search",
        help="Search Meetings and Sessions without invoking the LLM",
    )
    global_search_parser.add_argument("query")
    global_search_parser.add_argument(
        "--scope-folder",
        default="",
        help="Only search meetings in this folder",
    )
    global_search_parser.add_argument(
        "--scope-session",
        default="",
        help="Only search meetings in this session",
    )

    audio_contract_parser = subparsers.add_parser(
        "audio-contract",
        help="Inspect a recording against the existing c0/c4 transcription channel contract",
    )
    audio_contract_parser.add_argument("path")

    finalize_audio_parser = subparsers.add_parser(
        "finalize-audio-recording",
        help="Finalize a captured 5-channel PCM recording into a compatible M4A",
    )
    finalize_audio_parser.add_argument("source_path")
    finalize_audio_parser.add_argument("output_path")
    finalize_audio_parser.add_argument("sample_rate", type=int)
    finalize_audio_parser.add_argument("channels", type=int)


    subparsers.add_parser(
        "favorite-prompts",
        help="Return built-in and custom prompt favorites",
    )

    save_favorites_parser = subparsers.add_parser(
        "save-favorite-prompts",
        help="Save the custom prompt favorites",
    )
    save_favorites_parser.add_argument(
        "favorites_json"
    )

    subparsers.add_parser(
        "backup-state",
        help="Back up folders and saved sessions to the local disk",
    )

    subparsers.add_parser(
        "startup-retention",
        help="Apply configured audio retention for app startup",
    )

    subparsers.add_parser(
        "preferences",
        help="Return current app preferences and model status",
    )

    preview_backend_parser = subparsers.add_parser(
        "preview-llm-backend",
        help="Resolve an AI backend without saving preferences",
    )
    preview_backend_parser.add_argument("llm_backend")

    preview_performance_parser = subparsers.add_parser(
        "preview-performance-profile",
        help="Resolve a performance profile without saving preferences",
    )
    preview_performance_parser.add_argument(
        "performance_profile"
    )
    preview_performance_parser.add_argument(
        "llm_context_size",
        type=int,
    )

    save_preferences_parser = subparsers.add_parser(
        "save-preferences",
        help="Validate and save app preferences",
    )
    save_preferences_parser.add_argument(
        "performance_profile"
    )
    save_preferences_parser.add_argument(
        "llm_backend"
    )
    save_preferences_parser.add_argument(
        "output_dir"
    )
    save_preferences_parser.add_argument(
        "archive_dir"
    )
    save_preferences_parser.add_argument(
        "recordings_dir"
    )
    save_preferences_parser.add_argument(
        "llm_model"
    )
    save_preferences_parser.add_argument(
        "llm_context_size",
        type=int,
    )
    save_preferences_parser.add_argument(
        "m4a_retention_days",
        type=int,
    )
    save_preferences_parser.add_argument(
        "archived_m4a_retention_days",
        type=int,
    )
    save_preferences_parser.add_argument(
        "--mlx-model",
        default="",
        help="MLX model to use (leave out to keep the current one)",
    )

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        if args.command == "meetings":
            payload = meetings_payload()

        elif args.command == "meeting-detail":
            payload = meeting_detail_payload(
                args.run
            )

        elif args.command == "publish-meeting":
            payload = publish_meeting_payload(
                args.run,
                dry_run=args.dry_run,
            )


        elif args.command == "meeting-delete-plan":
            payload = meeting_delete_plan_payload(
                args.run
            )

        elif args.command == "finalize-meeting-delete":
            payload = finalize_meeting_delete_payload(
                args.run
            )

        elif args.command == "meeting-unpublish-plan":
            payload = meeting_unpublish_plan_payload(
                args.run
            )

        elif args.command == "finalize-meeting-unpublish":
            payload = finalize_meeting_unpublish_payload(
                args.run
            )

        elif args.command == "sessions":
            payload = sessions_payload()

        elif args.command == "rename-meeting":
            payload = rename_meeting_payload(
                args.run,
                args.title,
            )

        elif args.command == "backup-settings":
            payload = backup_settings_payload()

        elif args.command == "save-backup-settings":
            payload = save_backup_settings_payload(
                args.mirror_dir,
                args.keep_local,
                args.keep_mirror,
            )

        elif args.command == "voice-settings":
            payload = voice_settings_payload()

        elif args.command == "save-voice-settings":
            payload = save_voice_settings_payload(
                args.enabled,
                args.update_participants,
                args.pending_days,
            )

        elif args.command == "voice-groups":
            payload = voice_groups_payload()

        elif args.command == "voice-group-clips":
            payload = voice_group_clips_payload(
                args.group_id,
                args.count,
            )

        elif args.command == "voice-name-group":
            payload = voice_name_group_payload(
                args.group_id,
                args.name,
            )

        elif args.command == "voice-meeting":
            payload = voice_meeting_payload(args.run)

        elif args.command == "voice-meeting-clips":
            payload = voice_meeting_clips_payload(
                args.run, args.voice_id, args.count)

        elif args.command == "voice-meeting-name":
            payload = voice_meeting_name_payload(
                args.run, args.voice_id, args.name, args.also_similar)

        elif args.command == "voice-meeting-change":
            payload = voice_meeting_change_payload(
                args.run, args.voice_id, args.name)

        elif args.command == "meeting-names-status":
            payload = meeting_names_status_payload(args.run)

        elif args.command == "meeting-names-rebuild":
            payload = meeting_names_rebuild_payload(args.run)

        elif args.command == "meeting-names-apply":
            payload = meeting_names_apply_payload(args.run)

        elif args.command == "meeting-names-discard":
            payload = meeting_names_discard_payload(args.run)

        elif args.command == "meeting-names-preview":
            payload = meeting_names_preview_payload(args.run)

        elif args.command == "meeting-names-undo":
            payload = meeting_names_undo_payload(args.run)

        elif args.command == "voice-recent-meetings":
            payload = voice_recent_meetings_payload()

        elif args.command == "voice-clips-clear":
            payload = voice_clips_clear_payload()

        elif args.command == "voice-group-state":
            payload = voice_group_state_payload(
                args.group_id,
                args.action,
            )

        elif args.command == "refresh-all-sessions":
            payload = refresh_all_sessions_payload()

        elif args.command == "refresh-session":
            payload = refresh_session_payload(
                args.session_name
            )

        elif args.command == "rename-session":
            payload = rename_session_payload(
                args.old_name,
                args.new_name,
            )

        elif args.command == "delete-session":
            payload = delete_session_payload(
                args.session_name
            )

        elif args.command == "session-editor":
            payload = session_editor_payload(
                args.session_name
            )

        elif args.command == "create-dynamic-session":
            payload = create_dynamic_session_payload(
                args.session_name,
                args.person_text,
                args.title_text,
                args.topic_text,
                args.history_label,
                args.rules_json,
            )

        elif args.command == "edit-dynamic-session":
            payload = edit_dynamic_session_payload(
                args.session_name,
                args.person_text,
                args.title_text,
                args.topic_text,
                args.history_label,
                args.rules_json,
            )

        elif args.command == "preview-criteria":
            payload = preview_criteria_payload(
                args.person_text,
                args.title_text,
                args.topic_text,
                args.history_label,
                args.rules_json,
            )

        elif args.command == "folders":
            payload = folders_payload()

        elif args.command == "reorder-folders":
            payload = reorder_folders_payload(args.names_json)

        elif args.command == "session-order":
            payload = session_order_payload()

        elif args.command == "save-session-order":
            payload = save_session_order_payload(
                args.kind,
                args.names_json,
            )

        elif args.command == "create-folder":
            payload = create_folder_payload(args.name)

        elif args.command == "rename-folder":
            payload = rename_folder_payload(
                args.old_name, args.new_name
            )

        elif args.command == "delete-folder":
            payload = delete_folder_payload(args.name)

        elif args.command == "add-folder-meetings":
            payload = add_folder_meetings_payload(
                args.name, args.meeting_runs_json
            )

        elif args.command == "remove-folder-meetings":
            payload = remove_folder_meetings_payload(
                args.name, args.meeting_runs_json
            )

        elif args.command == "add-session-meetings":
            payload = add_session_meetings_payload(
                args.session_name,
                args.meeting_runs_json,
            )

        elif args.command == "remove-session-meetings":
            payload = remove_session_meetings_payload(
                args.session_name,
                args.meeting_runs_json,
            )

        elif args.command == "meeting-context":
            payload = meeting_context_payload(
                args.meeting_runs_json
            )

        elif args.command == "save-meeting-context-session":
            payload = save_meeting_context_session_payload(
                args.session_name,
                args.meeting_runs_json,
                args.conversation_json,
            )

        elif args.command == "meeting-context-query-plan":
            payload = meeting_context_query_plan_payload(
                args.meeting_runs_json,
                args.user_prompt,
                args.conversation_json,
                args.query_mode,
            )

        elif args.command == "meeting-context-query":
            payload = meeting_context_query_payload(
                args.meeting_runs_json,
                args.user_prompt,
                args.conversation_json,
                args.query_mode,
            )

        elif args.command == "session-detail":
            payload = session_detail_payload(
                args.session_name
            )

        elif args.command == "session-query":
            payload = session_query_payload(
                args.session_name,
                args.user_prompt,
                args.query_mode,
            )

        elif args.command == "session-changes":
            payload = session_changes_payload(
                args.session_name,
                force=args.force,
            )


        elif args.command == "global-search":
            payload = global_search_payload(
                args.query,
                args.scope_folder,
                args.scope_session,
            )

        elif args.command == "audio-contract":
            payload = audio_contract_payload(
                args.path
            )

        elif args.command == "finalize-audio-recording":
            payload = finalize_audio_recording_payload(
                args.source_path,
                args.output_path,
                args.sample_rate,
                args.channels,
            )

        elif args.command == "favorite-prompts":
            payload = favorite_prompts_payload()

        elif args.command == "save-favorite-prompts":
            payload = save_favorite_prompts_payload(
                args.favorites_json
            )

        elif args.command == "backup-state":
            payload = backup_state_payload()

        elif args.command == "startup-retention":
            payload = startup_retention_payload()

        elif args.command == "preferences":
            payload = preferences_payload()

        elif args.command == "preview-llm-backend":
            payload = llm_backend_preview_payload(
                args.llm_backend
            )

        elif args.command == "preview-performance-profile":
            payload = performance_profile_preview_payload(
                args.performance_profile,
                args.llm_context_size,
            )

        elif args.command == "save-preferences":
            payload = save_preferences_payload(
                args.performance_profile,
                args.llm_backend,
                args.output_dir,
                args.archive_dir,
                args.recordings_dir,
                args.llm_model,
                args.llm_context_size,
                args.m4a_retention_days,
                args.archived_m4a_retention_days,
                mlx_model=args.mlx_model,
            )

        else:  # pragma: no cover
            raise ValueError(
                f"Unsupported command: {args.command}"
            )

        json.dump(
            payload,
            sys.stdout,
            ensure_ascii=False,
        )
        sys.stdout.write("\n")
        return 0

    except Exception as exc:
        json.dump(
            {
                "schema_version": 12,
                "error": type(exc).__name__,
                "message": str(exc),
            },
            sys.stderr,
            ensure_ascii=False,
        )
        sys.stderr.write("\n")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
