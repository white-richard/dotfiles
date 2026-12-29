"""Sent over SSH by ,gput --all so hosts need only the existing history helpers."""
import time

import __gput as gput
import __gpuu as gpuu


def report(days, users, me, indices):
    directory = gpuu.cache_directory()
    state = gpuu.read_state(directory)
    now = time.time()
    focus = set(users)
    if me:
        focus.add(gput.ME)

    current = "now unknown"
    if not state.get("stopped") and not state.get("error") and now - state.get("updated", 0) < 5:
        devices = [d for d in state["devices"] if not indices or d["index"] in indices]
        if devices:
            busy = [d for d in devices if d["processes"]]
            owners = {p["user"] for d in busy for p in d["processes"]}
            current = f"{len(busy)}/{len(devices)} occupied now"
            names = sorted(owners & focus if focus else owners)
            if names:
                current += " (" + ", ".join(names) + ")"

    periods = gput.recent_day_periods(days, now)
    start = periods[0][1]
    records = gput.load_usage(directory, state)
    gpus, totals = gput.aggregate(records, [(None, start, now)], set())
    rows = [totals[uuid][0] for uuid, (index, _) in gpus.items()
            if (not indices or index in indices) and totals[uuid][0]["observed"] > 0]
    total = gput.combine(rows)
    observed = total["observed"]
    history = "no data"
    if observed:
        used = sum(total["users"].values())
        coverage = observed / ((now - start) * len(rows))
        history = f"{used / 3600:.1f} GPU-h  {used / observed:.0%} used  {coverage:.0%} recorded"
        for user in sorted(focus):
            history += f"  {user} {total['users'].get(user, 0) / 3600:.1f}h"
    print(f"{current}  |  {history}")
