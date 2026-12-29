"""Sent over SSH by ,gput --all so hosts need only the existing history helpers."""
import json
import time

import __gput as gput
import __gpuu as gpuu


def history(row, span, focus):
    if not row or not row["observed"]:
        return "no data"
    observed = row["observed"]
    used = sum(row["users"].values())
    text = f"{used / 3600:.1f} GPU-h  {used / observed:.0%} used  {observed / span:.0%} recorded"
    for user in sorted(focus):
        text += f"  {user} {row['users'].get(user, 0) / 3600:.1f}h"
    return text


def occupancy(devices, focus, *, machine=False):
    if not devices:
        return "now unknown"
    busy = [d for d in devices if d["processes"]]
    owners = {p["user"] for d in busy for p in d["processes"]}
    names = sorted(owners & focus if focus else owners)
    status = "occupied" if busy else "free"
    if machine:
        status = f"{len(busy)}/{len(devices)} occupied now"
    return status + (" (" + ", ".join(names) + ")" if names else "")


def report(days, users, me, indices):
    directory = gpuu.cache_directory()
    state = gpuu.read_state(directory)
    now = time.time()
    focus = set(users)
    if me:
        focus.add(gput.ME)

    devices = {}
    if not state.get("stopped") and not state.get("error") and now - state.get("updated", 0) < 5:
        devices = {d["uuid"]: d for d in state["devices"] if not indices or d["index"] in indices}

    start = gput.recent_day_periods(days, now)[0][1]
    span = now - start
    records = gput.load_usage(directory, state)
    gpus, totals = gput.aggregate(records, [(None, start, now)], set())
    rows = {uuid: totals[uuid][0] for uuid, (index, _) in gpus.items()
            if (not indices or index in indices) and totals[uuid][0]["observed"] > 0}
    current = occupancy(devices.values(), focus, machine=True)
    summary = history(gput.combine(rows.values()), span * len(rows), focus)
    lines = [f"{current}  |  {summary}"]

    # A newly seen GPU may have no history, and past usage survives a stale snapshot.
    labels = {uuid: gpus[uuid][0] for uuid in rows}
    labels.update({uuid: device["index"] for uuid, device in devices.items()})
    for uuid, index in sorted(labels.items(), key=lambda item: item[1]):
        status = occupancy([devices[uuid]] if uuid in devices else [], focus)
        lines.append(f"  GPU {index}  {status}  |  {history(rows.get(uuid), span, focus)}")
    # Keep the report on the last SSH output line even when login scripts print messages.
    print(json.dumps("\n".join(lines)))
