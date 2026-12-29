#!/usr/bin/env python3
"""Show GPU usage totals and hourly activity from ,gpuu history."""
import argparse
import datetime as dt
import json
import os
import pwd
import shlex
import shutil
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import __gpuu as gpuu  # Sibling helper; the script's directory is on sys.path.

ME = pwd.getpwuid(os.getuid()).pw_name
MY_COLOR, MY_GLYPH = "1;38;5;46", "◆"
USER_GLYPH, OTHER_GLYPH, IDLE_GLYPH = "●", "○", "·"
PALETTE = ["38;5;39", "38;5;208", "38;5;170", "38;5;220", "38;5;51", "38;5;203",
           "38;5;141", "38;5;180", "38;5;75", "38;5;214", "38;5;121", "38;5;217"]
OTHER_COLOR, IDLE_COLOR, DIM = "38;5;245", "38;5;238", "2"
OTHERS = "\0others"  # Pseudo-user for everyone outside a --user filter.
ACTIVITY = ("measured", "active")  # Per-user seconds with SM utilization known / computing.
HELD_IDLE = 0.5  # An hour is "held idle" when under half the measured holding time computed.


def add_seconds(target, source, rename=lambda user: user):
    for user, seconds in source.items():
        user = rename(user)
        target[user] = target.get(user, 0.0) + seconds


def empty_row():
    return dict(observed=0.0, users={}, measured={}, active={})


def load_usage(directory, state):
    """Return {(hour, uuid): bucket}, summing restarts and skipping re-flushed buckets."""
    records, seen = {}, set()

    def add(entry):
        if (entry["id"], entry["gpu"]) in seen:
            return
        seen.add((entry["id"], entry["gpu"]))
        bucket = records.setdefault(
            (entry["hour"], entry["gpu"]),
            dict(index=entry["index"], name=entry["name"], observed=0.0, users={}, measured={}, active={}),
        )
        bucket["observed"] += entry["observed"]
        for key in ("users",) + ACTIVITY:
            add_seconds(bucket[key], entry.get(key, {}))

    try:
        with (directory / "usage.jsonl").open() as log:
            for line in log:
                try:
                    add(json.loads(line))
                except (ValueError, KeyError):
                    pass  # A line still being appended by the collector.
    except FileNotFoundError:
        pass
    current = state.get("usage")
    if current:
        for uuid, gpu in current["gpus"].items():
            add(dict(gpu, id=current["id"], hour=current["hour"], gpu=uuid))
    return records


def week_periods(weeks, now):
    """Monday-to-Monday local weeks, oldest first; the current week ends now."""
    today = dt.datetime.fromtimestamp(now).date()
    monday = today - dt.timedelta(days=today.weekday())
    periods = []
    for back in range(weeks - 1, -1, -1):
        start = monday - dt.timedelta(weeks=back)
        periods.append((start, local_epoch(start), min(local_epoch(start + dt.timedelta(weeks=1)), now)))
    return periods


def day_periods(weeks, now):
    first = week_periods(weeks, now)[0][0]
    today = dt.datetime.fromtimestamp(now).date()
    days = (today - first).days + 1
    return [
        (day, local_epoch(day), min(local_epoch(day + dt.timedelta(days=1)), now))
        for day in (first + dt.timedelta(days=i) for i in range(days))
    ]


def local_epoch(day):
    return dt.datetime.combine(day, dt.time()).timestamp()


def hour_periods(day, now):
    """Local day's elapsed hours, including the current partial hour."""
    begin = local_epoch(day)
    end = min(local_epoch(day + dt.timedelta(days=1)), now)
    periods = []
    while begin < end:
        local = dt.datetime.fromtimestamp(begin)
        periods.append((local, begin, min(begin + 3600, end)))
        begin += 3600
    return periods


def aggregate(records, periods, focus):
    """Return ({uuid: (index, name)}, {uuid: [period totals]})."""
    gpus, totals = {}, {}
    for (hour, uuid), bucket in records.items():
        gpus[uuid] = (bucket["index"], bucket["name"])
        rows = totals.setdefault(uuid, [empty_row() for _ in periods])
        for i, (_, start, end) in enumerate(periods):
            if start <= hour < end:
                rows[i]["observed"] += bucket["observed"]
                for key in ("users",) + ACTIVITY:
                    add_seconds(rows[i][key], bucket.get(key, {}),
                                lambda user: OTHERS if focus and user not in focus else user)
                break
    return gpus, totals


def combine(rows):
    total = empty_row()
    for row in rows:
        total["observed"] += row["observed"]
        for key in ("users",) + ACTIVITY:
            add_seconds(total[key], row.get(key, {}))
    return total


def held_idle(row, user):
    """(idle seconds, measured seconds) of holding time; idle = measured but not computing."""
    measured = row.get("measured", {}).get(user, 0.0)
    return max(0.0, measured - row.get("active", {}).get(user, 0.0)), measured


def activity_note(row, user, share=True):
    idle, measured = held_idle(row, user)
    if measured < 60 or idle < 60:
        return ""
    if not share:
        return " idle %.1fh" % (idle / 3600)
    return "  idle %.1fh (%.0f%%)" % (idle / 3600, 100 * idle / measured)


def allocate(parts, width):
    """Split width cells across (key, seconds) parts by largest remainder."""
    total = sum(seconds for _, seconds in parts)
    if total <= 0:
        return []
    exact = [(key, seconds * width / total) for key, seconds in parts]
    cells = {key: int(share) for key, share in exact}
    spare = width - sum(cells.values())
    for key, share in sorted(exact, key=lambda item: item[1] - int(item[1]), reverse=True)[:spare]:
        cells[key] += 1
    return [(key, cells[key]) for key, _ in parts if cells[key]]


class Painter:
    def __init__(self, users, color):
        self.color = color
        self.styles = {ME: (MY_COLOR, MY_GLYPH), OTHERS: (OTHER_COLOR, OTHER_GLYPH),
                       None: (IDLE_COLOR, IDLE_GLYPH)}
        others = sorted(user for user in users if user not in self.styles)
        for i, user in enumerate(others):
            self.styles[user] = (PALETTE[i % len(PALETTE)], USER_GLYPH)

    def paint(self, text, style):
        return "\033[%sm%s\033[0m" % (style, text) if self.color and style else text

    def cells(self, key, count=1, glyph=None):
        style, default = self.styles[key]
        return self.paint((glyph or default) * count, style)

    def label(self, user):
        if user == OTHERS:
            return "other users"
        if user is None:
            return "idle"
        return user + " (you)" if user == ME else user

    def legend(self, users):
        keys = [ME] if ME in users else []
        keys += sorted(user for user in users if user not in (ME, OTHERS))
        keys += [OTHERS] if OTHERS in users else []
        return "  ".join("%s %s" % (self.cells(key), self.label(key)) for key in keys + [None])


def parts_of(row):
    """Ordered (user, seconds) segments with idle last; you always come first."""
    users = sorted(row["users"].items(), key=lambda item: (item[0] != ME, item[0] == OTHERS, -item[1]))
    idle = max(0.0, row["observed"] - sum(seconds for _, seconds in users))
    return [(user, seconds) for user, seconds in users if seconds > 0] + [(None, idle)]


def bar(painter, row, width):
    if row["observed"] <= 0:
        return painter.paint("no data".center(width), DIM)
    return "".join(painter.cells(key, count) for key, count in allocate(parts_of(row), width))


def summary(row, span):
    if row["observed"] <= 0:
        return ""
    used = sum(row["users"].values()) / row["observed"]
    text = "%3.0f%% used" % (100 * used)
    if span > 0 and row["observed"] < 0.995 * span:
        text += "  (observed %.0f%%)" % (100 * min(1, row["observed"] / span))
    return text


def breakdown(painter, row):
    if row["observed"] <= 0:
        return ""
    return "  ".join(
        "%s %s %.0f%%" % (painter.cells(user), painter.label(user), 100 * seconds / row["observed"])
        for user, seconds in parts_of(row)[:-1]
    )


def week_label(start, now):
    this_week = dt.datetime.fromtimestamp(now).date() - dt.timedelta(days=dt.datetime.fromtimestamp(now).weekday())
    return "this week" if start == this_week else "wk " + start.strftime("%b %d")


def render_weeks(painter, gpus, totals, periods, width, now):
    for uuid in sorted(gpus, key=lambda u: gpus[u][0]):
        print("GPU %s  %s" % gpus[uuid])
        for (start, begin, end), row in zip(periods, totals[uuid]):
            print("  %-10s │%s│ %s" % (week_label(start, now), bar(painter, row, width), summary(row, end - begin)))
        print()


def render_hourly(painter, gpus, totals, periods, width, day):
    print("Hourly usage for %s (local time)" % day.isoformat())
    # Include the UTC offset so repeated hours at the end of DST are distinct.
    labels = [local.astimezone().strftime("%H:%M %z") for local, _, _ in periods]
    for uuid in sorted(gpus, key=lambda u: gpus[u][0]):
        print("GPU %s  %s" % gpus[uuid])
        for label, (_, begin, end), row in zip(labels, periods, totals[uuid]):
            print("  %s │%s│ %s" % (label, bar(painter, row, width), summary(row, end - begin)))
        print()


def render_average(painter, gpus, totals, periods, width):
    span = sum(end - begin for _, begin, end in periods)
    rows = []
    for uuid in sorted(gpus, key=lambda u: gpus[u][0]):
        row = combine(totals[uuid])
        rows.append(row)
        print("GPU %s  %s" % gpus[uuid])
        print("  │%s│ %s" % (bar(painter, row, width), summary(row, span)))
        if breakdown(painter, row):
            print("   " + breakdown(painter, row))
        print()
    if len(rows) > 1:
        row = combine(rows)
        print("All GPUs")
        print("  │%s│ %s" % (bar(painter, row, width), summary(row, span * len(rows))))
        print("   " + breakdown(painter, row))
        print()


def render_daily(painter, gpus, totals, days, height, columns):
    weeks = (len(days) + 6) // 7
    step = 2 if 7 + len(days) * 2 + weeks <= columns else 1
    for uuid in sorted(gpus, key=lambda u: gpus[u][0]):
        stacks = []
        for row in totals[uuid]:
            stack = []
            if row["observed"] > 0:
                for key, count in allocate(parts_of(row), height):
                    stack += [key] * count
            stacks.append(stack)
        print("GPU %s  %s" % gpus[uuid])
        for level in range(height - 1, -1, -1):
            axis = {height - 1: "100%", (height - 1) // 2: " 50%", 0: "  0%"}.get(level, "")
            line = ""
            for i, stack in enumerate(stacks):
                if i and i % 7 == 0:
                    line += " "
                if not stack:
                    cell = painter.paint("-", DIM) if level == 0 else " "
                else:
                    cell = painter.cells(stack[level])
                line += cell + " " * (step - 1)
            print("%4s ┤%s" % (axis, line))
        names = ["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"] if step == 2 else "MTWTFSS"
        weekdays = dates = ""
        for i, (day, _, _) in enumerate(days):
            if i and i % 7 == 0:
                weekdays += " "
            weekdays += names[day.weekday()]
        for week in range(weeks):
            block = 7 * step + (1 if week else 0)
            text = days[week * 7][0].strftime("%m/%d")
            dates += (" " * (1 if week else 0) + text).ljust(block)[:block]
        print("      " + weekdays)
        print("      " + painter.paint(dates, DIM))
        print()


IDLE_HOUR = 0.05  # An hour counts as idle when under 5% of observed time was in use.


def hour_rows(records, uuids, begin, now, focus):
    """{hour: {uuid: bucket}} for complete-enough hours inside the window."""
    hours = {}
    for (hour, uuid), bucket in records.items():
        if uuid in uuids and begin <= hour < now and bucket["observed"] > 0:
            users = {}
            for user, seconds in bucket["users"].items():
                key = OTHERS if focus and user not in focus else user
                users[key] = users.get(key, 0.0) + seconds
            hours.setdefault(hour, {})[uuid] = dict(bucket, users=users)
    return hours


def heat(painter, fraction):
    """Green when mostly free, through yellow, to red when busy."""
    for limit, style in ((0.25, "38;5;46"), (0.5, "38;5;148"), (0.75, "38;5;214"), (2, "38;5;196")):
        if fraction <= limit:
            return style


def render_when(painter, gpus, records, begin, now, focus):
    hours = hour_rows(records, set(gpus), begin, now, focus)
    if not hours:
        print("No usage recorded in this window yet.")
        return
    cells = {}
    for hour, buckets in hours.items():
        local = dt.datetime.fromtimestamp(hour)
        cell = cells.setdefault((local.weekday(), local.hour), dict(observed=0.0, users={}))
        for bucket in buckets.values():
            cell["observed"] += bucket["observed"]
            for user, seconds in bucket["users"].items():
                cell["users"][user] = cell["users"].get(user, 0.0) + seconds
    days = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    header = "      " + "".join("%-2d" % h if h % 3 == 0 else "  " for h in range(24))

    print("Average free GPUs by hour (of %d; green = mostly free, red = busy)" % len(gpus))
    print(header)
    for day in range(7):
        line = ""
        for h in range(24):
            cell = cells.get((day, h))
            if not cell:
                line += painter.paint("- ", DIM)
                continue
            used = min(1.0, sum(cell["users"].values()) / cell["observed"])
            free = int(round((1 - used) * len(gpus)))
            line += painter.paint(("%d" % free if free < 10 else "+") + " ", heat(painter, used))
        print("  %s %s" % (days[day], line))
    print()

    print("Who is usually on (busiest user; %s ≥50%% of GPUs  • 15-50%%  · <15%%)" % USER_GLYPH)
    print(header)
    for day in range(7):
        line = ""
        for h in range(24):
            cell = cells.get((day, h))
            if not cell or not cell["users"]:
                line += painter.paint("- " if not cell else "  ", DIM)
                continue
            user, seconds = max(cell["users"].items(), key=lambda item: item[1])
            share = sum(cell["users"].values()) / cell["observed"]
            glyph = USER_GLYPH if share >= 0.5 else "•" if share >= 0.15 else "·"
            line += painter.cells(user, glyph=glyph) + " "
        print("  %s %s" % (days[day], line))
    print()

    def is_idle(bucket):
        return sum(bucket["users"].values()) < IDLE_HOUR * bucket["observed"]

    print("How often GPUs are free at once (share of observed hours)")
    counts = [sum(map(is_idle, buckets.values())) for buckets in hours.values()]
    line = "  ".join(
        "≥%d free %3.0f%%" % (k, 100 * sum(c >= k for c in counts) / len(counts))
        for k in range(1, len(gpus) + 1)
    )
    print("  " + line)
    print("  all busy %.0f%% of hours; typically %d free" % (
        100 * sum(c == 0 for c in counts) / len(counts), sorted(counts)[len(counts) // 2]))
    print()

    print("Most dependable free windows (GPUs idle in every observed week at that time)")
    slots = {}
    for hour, buckets in hours.items():
        local = dt.datetime.fromtimestamp(hour)
        slots.setdefault((local.weekday(), local.hour), []).append(sum(map(is_idle, buckets.values())))
    windows = []
    for day in range(7):
        run = []
        for h in range(25):
            free = slots.get((day, h)) if h < 24 else None
            if run and (not free or min(free) != run[0][1]):
                if len(run) >= 2 and run[0][1] > 0:
                    windows.append((day, run))
                run = []
            if free:
                run.append((h, min(free), sum(free) / len(free), len(free)))
    windows.sort(key=lambda w: (-w[1][0][1], -len(w[1])))
    for day, run in windows[:10]:
        print("  %s %02d:00-%02d:00  %d guaranteed free, avg %.1f  (%d weeks seen)" % (
            days[day], run[0][0], run[-1][0] + 1, run[0][1],
            sum(r[2] for r in run) / len(run), min(r[3] for r in run)))
    if not windows:
        print("  none yet (needs ≥2 consecutive hours with a GPU idle every week)")
    print()

    print("Per GPU (idle hour = under %d%% in use)" % (IDLE_HOUR * 100))
    for uuid in sorted(gpus, key=lambda u: gpus[u][0]):
        observed = idle_hours = streak = longest = long_gaps = 0
        used = total = 0.0
        last, owners = None, {}
        stretches = []
        for hour in sorted(hours):
            bucket = hours[hour].get(uuid)
            if not bucket:
                continue
            for user, seconds in bucket["users"].items():
                owners[user] = owners.get(user, 0.0) + seconds
            used += sum(bucket["users"].values())
            total += bucket["observed"]
            observed += 1
            if is_idle(bucket):
                idle_hours += 1
                streak = streak + 1 if last == hour - 3600 and streak else 1
            else:
                if streak:
                    stretches.append(streak)
                streak = 0
            last = hour
        if streak:
            stretches.append(streak)
        if not observed:
            continue
        longest = max(stretches or [0])
        long_gaps = sum(s >= 4 for s in stretches)
        main = sorted(owners.items(), key=lambda kv: -kv[1])[:2]
        print("  GPU %-2s idle %3.0f%%  %4d/%-4d idle h  longest idle %-7s  %2d idle stretches ≥4h  mostly %s"
              % (gpus[uuid][0], 100 * (1 - used / total), idle_hours, observed, duration(longest), long_gaps,
                 ", ".join("%s %.0f%%" % (painter.label(u), 100 * sec / max(used, 1)) for u, sec in main) or "nobody"))
    print()

    print("Per user (GPU-hours, share of capacity, habits)")
    stats = {}
    capacity = sum(b["observed"] for buckets in hours.values() for b in buckets.values())
    for hour, buckets in hours.items():
        local = dt.datetime.fromtimestamp(hour)
        for uuid, bucket in buckets.items():
            for user, seconds in bucket["users"].items():
                item = stats.setdefault(user, dict(seconds=0.0, hours={}, gpus={}, by_hour=[0.0] * 24, by_day=[0.0] * 7))
                item["seconds"] += seconds
                item["hours"][hour] = item["hours"].get(hour, 0.0) + seconds
                item["gpus"][gpus[uuid][0]] = item["gpus"].get(gpus[uuid][0], 0.0) + seconds
                item["by_hour"][local.hour] += seconds
                item["by_day"][local.weekday()] += seconds
    for user, item in sorted(stats.items(), key=lambda kv: -kv[1]["seconds"]):
        if item["seconds"] < 60:
            continue
        active = sorted(hour for hour, seconds in item["hours"].items() if seconds >= 60)
        sessions = []
        for hour in active:
            if sessions and sessions[-1][1] == hour - 3600:
                sessions[-1][1] = hour
            else:
                sessions.append([hour, hour])
        lengths = sorted((end - start) // 3600 + 1 for start, end in sessions) or [0]
        top_hours = sorted(range(24), key=lambda h: -item["by_hour"][h])[:3]
        top_days = [days[d] for d in sorted(range(7), key=lambda d: -item["by_day"][d]) if item["by_day"][d] > 0][:3]
        favorite = [str(i) for i, _ in sorted(item["gpus"].items(), key=lambda kv: -kv[1])[:3]]
        print("  %s %s" % (painter.cells(user), painter.label(user)))
        print("      %.1f GPU-h (%.0f%% of capacity)  avg %.1f GPUs when on, peak %.1f  favorite GPUs %s"
              % (item["seconds"] / 3600, 100 * item["seconds"] / capacity,
                 item["seconds"] / 3600 / max(1, len(active)), max(item["hours"].values()) / 3600,
                 ",".join(favorite)))
        print("      %d sessions, typical %s (longest %s)  mostly %s around %s"
              % (len(sessions), duration(lengths[len(lengths) // 2]), duration(lengths[-1]),
                 "/".join(top_days), " ".join("%02d:00" % h for h in sorted(top_hours))))
    print()


def duration(hours):
    return "%dd %dh" % divmod(hours, 24) if hours >= 24 else "%dh" % hours


def recent_day_periods(days, now):
    """Last N local calendar days, including today through now."""
    today = dt.datetime.fromtimestamp(now).date()
    first = today - dt.timedelta(days=days - 1)
    return [(day, local_epoch(day), min(local_epoch(day + dt.timedelta(days=1)), now))
            for day in (first + dt.timedelta(days=i) for i in range(days))]


def timeline(painter, rows, slots, end, user, cells):
    """One shade per hour: unknown, idle, or fraction of observed time used."""
    parts = []
    for i, (_, begin, _) in enumerate(slots):
        row = rows[i]
        if begin >= end:
            parts.append(" " * cells)
            continue
        observed = row["observed"]
        used = sum(row["users"].values()) if user is None else row["users"].get(user, 0)
        if observed <= 0:
            glyph, style = "?", DIM
        elif used <= 0:
            glyph, style = "·", IDLE_COLOR
        else:
            glyph = "░▒▓█"[min(3, int(4 * used / observed))]
            style = MY_COLOR if user is None else painter.styles[user][0]
            if user is not None:
                idle, measured = held_idle(row, user)
                if measured >= 60 and idle > (1 - HELD_IDLE) * measured:
                    glyph = "○"  # Holding the GPU but mostly not computing.
        parts.append(painter.paint(glyph * cells, style))
    return "".join(parts)


def render_report(records, periods, focus, indices, no_color=False):
    gpus, totals = aggregate(records, periods, set())
    gpus = {uuid: gpu for uuid, gpu in gpus.items()
            if (not indices or gpu[0] in indices) and combine(totals[uuid])["observed"] > 0}
    title = periods[0][0].isoformat()
    if len(periods) > 1:
        title += " → " + periods[-1][0].isoformat()
    if not gpus:
        print(title + "  No usage recorded.")
        return
    total = combine([row for uuid in gpus for row in totals[uuid]])
    observed = total["observed"]
    used = sum(total["users"].values())
    span = sum(end - begin for _, begin, end in periods) * len(gpus)
    users = {user for user, seconds in total["users"].items() if seconds > 0
             and (not focus or user in focus)}
    color = not no_color and sys.stdout.isatty() and "NO_COLOR" not in os.environ
    painter = Painter(users, color)
    print("%s  |  %.1f GPU-h  %.0f%% used  %.0f%% recorded" % (
        title, used / 3600, 100 * used / observed, 100 * observed / span if span else 0))
    if len(periods) > 1:
        for user in sorted(users, key=lambda u: -total["users"][u]):
            seconds = total["users"][user]
            filled = max(1, round(12 * seconds / observed))
            print("  %-14s %s%s %5.1fh%s" % (
                user, painter.paint("█" * filled, painter.styles[user][0]),
                "·" * (12 - filled), seconds / 3600, activity_note(total, user)))
    print("░▒▓█ low→high use  ○ held but mostly idle  · free  ? no data  (hourly, local; shared time split)")
    idlers = sorted(((held_idle(total, u)[0], u) for u in users if held_idle(total, u)[0] >= 360), reverse=True)
    if idlers:
        print("Held without computing (SM < %d%%): %s" % (gpuu.ACTIVE_SM, ", ".join(
            "%s %.1f GPU-h" % (user, idle / 3600) for idle, user in idlers)))
    if focus and not users:
        print("No activity recorded for selected users.")
    label_width = max(9, min(18, max((len(user) + 2 for user in users), default=9)))
    columns = shutil.get_terminal_size().columns
    for i, (day, _begin, end) in enumerate(periods):
        rows = [totals[uuid][i] for uuid in gpus]
        if not any(row["users"].get(user, 0) > 0 for row in rows for user in users):
            recorded = any(row["observed"] > 0 for row in rows)
            print("\n%s  %s" % (day.isoformat(), "no GPU use" if recorded else "no data"))
            continue
        slots = hour_periods(day, local_epoch(day + dt.timedelta(days=1)))
        cells = next(size for size in (3, 2, 1)
                     if size == 1 or label_width + len(slots) * size + 17 <= columns)
        # Stagger two-digit labels on narrow terminals so every hour remains legible.
        axis_rows = 1 if cells >= 3 else 2
        axes = [[" "] * (len(slots) * cells + (cells == 1)) for _ in range(axis_rows)]
        for j, (local, _, _) in enumerate(slots):
            axes[j % axis_rows][j * cells:j * cells + 2] = local.strftime("%H")
        print("\n%s  %s" % (day.isoformat(), "local time"))
        for axis in axes:
            print(" " * (label_width + 2) + "".join(axis))
        if len(slots) != 24:
            print(" " * (label_width + 2) + "%d hours (clock change)" % len(slots))
        _, hourly = aggregate(records, slots, set())
        for uuid in sorted(gpus, key=lambda u: gpus[u][0]):
            row = totals[uuid][i]
            active_users = sorted((user for user in users if row["users"].get(user, 0) > 0),
                                  key=lambda u: -row["users"][u])
            if not active_users:
                continue
            observed = row["observed"]
            used = sum(row["users"].values())
            print("GPU %s  %.1fh  %.0f%%" % (gpus[uuid][0], used / 3600, 100 * used / observed))
            for user in active_users:
                seconds = row["users"].get(user, 0)
                label = "  " + user
                if len(label) > label_width:
                    label = label[:label_width - 1] + "…"
                print("%s │%s│ %5.1fh%s" % (
                    painter.paint(label.ljust(label_width), painter.styles[user][0]),
                    timeline(painter, hourly[uuid], slots, end, user, cells), seconds / 3600,
                    activity_note(row, user, share=False)))


def set_up_start_at_boot(directory):
    try:
        gpuu.start_at_boot(directory)
    except (OSError, RuntimeError) as error:
        print("Could not set it up: %s" % error, file=sys.stderr)
        return False
    print("Done: GPU use on this machine is now recorded from every boot.")
    return True


def offer_start_at_boot(directory):
    """Ask once per machine; without it, history has a gap after every reboot."""
    declined = directory / "no-start-at-boot"
    if not (sys.stdin.isatty() and sys.stdout.isatty()) or declined.exists() or gpuu.starts_at_boot(directory):
        return
    print("GPU use is only recorded until this machine reboots, then stops until you run ,gput again.")
    try:
        answer = input("Record from every boot instead? [Y/n] ").strip().lower()
    except EOFError:
        print()
        return
    if answer in ("", "y", "yes"):
        set_up_start_at_boot(directory)
    else:
        declined.touch()
        print("Okay, won't ask again here. ,gput --setup does it later.")
    print()


def configured_hosts(path):
    for line in path.read_text().splitlines():
        if line.startswith("SSH_MACHINES="):
            hosts = " ".join(shlex.split(line.split("=", 1)[1], comments=True)).split()
            if hosts:
                return list(dict.fromkeys(hosts))
    raise ValueError(f"No SSH_MACHINES in {path}")


def report_all(hosts, days, args):
    # Keep arguments out of the remote shell and use the host's own local time.
    script = Path(__file__).with_name("__gput_host.py").read_text()
    script += f"\nreport({days}, {args.user!r}, {args.me!r}, {args.gpu!r})\n"

    def query(host):
        try:
            result = subprocess.run(
                ["ssh", "-T", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5", "--", host,
                 "cd ~/.config/fish/functions && python3 -B -"],
                input=script, capture_output=True, text=True, timeout=15,
            )
        except subprocess.TimeoutExpired:
            return host, False, "timed out"
        except OSError as error:
            return host, False, str(error)
        if result.returncode or not result.stdout.strip():
            reason = result.stderr.strip() or f"no report (exit {result.returncode})"
            return host, False, reason.splitlines()[-1]
        try:
            report = json.loads(result.stdout.strip().splitlines()[-1])
        except ValueError:
            return host, False, "invalid GPU report"
        if not isinstance(report, str):
            return host, False, "invalid GPU report"
        return host, True, report

    width = max(map(len, hosts))
    window = "today" if days == 1 else f"last {days} days including today"
    print(f"GPU usage for {window} (host local time)")
    failed = False
    with ThreadPoolExecutor(max_workers=8) as pool:
        for host, ok, message in pool.map(query, hosts):
            failed |= not ok
            print(f"{host:<{width}}  {'' if ok else 'error: '}{message}", flush=True)
    return int(failed)


def main():
    parser = argparse.ArgumentParser(
        prog=",gput",
        description="GPU activity timelines. Default: today.",
        epilog="Examples: ,gput | ,gput 7 | ,gput 7 --user alice | ,gput --me. "
        "Days include today through now. History begins the first time you run ,gput.",
    )
    parser.add_argument("--all", action="store_true",
                        help="show machine and GPU usage for SSH_MACHINES in dotfiles .env")
    parser.add_argument("days", nargs="?", type=int, metavar="N", help="last N calendar days, including today")
    parser.add_argument("--days", type=int, dest="day_count", metavar="N", help="same as positional N")
    charts = parser.add_argument_group("Optional legacy charts")
    charts.add_argument("-n", "--weeks", type=int, metavar="N", help="legacy weekly chart for N weeks")
    parser.add_argument("-u", "--user", action="append", default=[], metavar="USER",
                        help="show activity for USER; keep overall totals (repeatable)")
    parser.add_argument("-m", "--me", action="store_true", help="same as --user %s" % ME)
    parser.add_argument("-g", "--gpu", type=int, action="append", default=[], metavar="INDEX",
                        help="only show GPU INDEX (repeatable)")
    view = charts.add_mutually_exclusive_group()
    view.add_argument("-a", "--avg", action="store_true", help="one bar per GPU averaged over N weeks")
    view.add_argument("-d", "--daily", action="store_true", help="column chart with one column per day")
    view.add_argument("-H", "--hourly", nargs="?", const="today", metavar="DATE",
                      help="one bar per hour for local DATE (YYYY-MM-DD; default today)")
    view.add_argument("-W", "--when", action="store_true",
                      help="weekday x hour patterns: free GPUs, who is usually on, idle and per-user stats")
    charts.add_argument("-w", "--width", type=int, default=50, help="bar width in dots (default 50)")
    charts.add_argument("--height", type=int, default=10, help="daily chart height in dots (default 10)")
    parser.add_argument("--setup", action="store_true", help="record GPU use from every boot, then exit")
    parser.add_argument("--no-color", action="store_true", help="disable colors")
    args = parser.parse_args()
    if args.days is not None and args.day_count is not None:
        parser.error("choose N or --days N, not both")
    days = args.days if args.days is not None else args.day_count
    if days is not None and days < 1:
        parser.error("days must be positive")
    legacy = args.weeks is not None or args.avg or args.daily or args.hourly is not None or args.when
    if days is not None and legacy:
        parser.error("N/--days cannot be combined with legacy chart options")
    if args.all:
        if legacy or args.setup:
            parser.error("--all cannot be combined with --setup or legacy charts")
        try:
            hosts = configured_hosts(Path(__file__).resolve().parents[2] / ".env")
        except FileNotFoundError as error:
            parser.error(f'Create {error.filename} with SSH_MACHINES="host1 host2"')
        except (OSError, ValueError) as error:
            parser.error(str(error))
        return report_all(hosts, days or 1, args)
    args.weeks = args.weeks if args.weeks is not None else 4
    if args.weeks < 1 or args.width < 1 or args.height < 2:
        parser.error("--weeks and --width must be positive; --height at least 2")

    now = time.time()
    day = None
    if args.hourly is not None:
        try:
            day = dt.datetime.fromtimestamp(now).date() if args.hourly == "today" else dt.date.fromisoformat(args.hourly)
        except ValueError:
            parser.error("--hourly DATE must be YYYY-MM-DD")
        if day > dt.datetime.fromtimestamp(now).date():
            parser.error("--hourly DATE cannot be in the future")

    directory = gpuu.cache_directory()
    if args.setup:
        return 0 if set_up_start_at_boot(directory) else 1
    try:
        gpuu.ensure_running(directory)
        offer_start_at_boot(directory)
    except (OSError, RuntimeError) as error:
        print("Warning: no up-to-date collector (%s); showing recorded history." % error, file=sys.stderr)
    state = gpuu.read_state(directory)

    focus = set(args.user + ([ME] if args.me else []))
    if not legacy:
        render_report(load_usage(directory, state), recent_day_periods(days or 1, now), focus, args.gpu, args.no_color)
        return 0
    if day is not None:
        periods = hour_periods(day, now)
    else:
        periods = day_periods(args.weeks, now) if args.daily else week_periods(args.weeks, now)
    gpus, totals = aggregate(load_usage(directory, state), periods, focus)
    if args.gpu:
        gpus = {uuid: gpu for uuid, gpu in gpus.items() if gpu[0] in args.gpu}
    if not gpus:
        print("No usage recorded in the last %d week(s) yet." % args.weeks)
        return 0

    users = set()
    for uuid in gpus:
        for row in totals[uuid]:
            users.update(user for user, seconds in row["users"].items() if seconds > 0)
    color = not args.no_color and sys.stdout.isatty() and "NO_COLOR" not in os.environ
    painter = Painter(users, color)
    print(painter.legend(users))
    print()
    if day is not None:
        render_hourly(painter, gpus, totals, periods, args.width, day)
    elif args.when:
        render_when(painter, gpus, load_usage(directory, state), periods[0][1], now, focus)
    elif args.avg:
        render_average(painter, gpus, totals, periods, args.width)
    elif args.daily:
        columns = shutil.get_terminal_size().columns
        render_daily(painter, gpus, totals, periods, args.height, columns)
    else:
        render_weeks(painter, gpus, totals, periods, args.width, now)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        sys.exit(0)
    except (OSError, RuntimeError) as error:
        print("Error: %s" % error, file=sys.stderr)
        sys.exit(1)
