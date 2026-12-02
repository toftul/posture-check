"""Checks for the app: timing, sounds, log and window. Run from anywhere: python3 tests/test_posture.py (needs no install).
tests/test_detect.py checks the detection logic."""
import re
import sys
import tempfile
from datetime import datetime
from collections import namedtuple
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import posture
from posture import (BAR_H, BREAK_AFTER, BREAK_AWAY, BREAK_REPEAT, BUTTONS, CAM_H, CAM_W, CAMERA_RETRY, CRT, DIM, DOWN_DELAY,
                     EDGE, FIXED_IN, GRACE, GREEN, REPEAT, RED, SIDE_W, T_AWAY, T_DRIFT, T_NAG, T_OK, UP_DELAY, VERSION,
                     YELLOW, BG, Breaks, Camera, Cues, Timeline, View, aligned, button_at, button_rects, button_style, draw,
                     due, fmt_span, load_today, log_entries, nag_text, outcome)

assert not due(0, None, GRACE - 1)
assert due(0, None, GRACE)
assert not due(0, GRACE, GRACE + REPEAT - 1)
assert due(0, GRACE, GRACE + REPEAT)

V = namedtuple("V", "x y visibility")


def seen_lm(nose=1.0):
    """33 landmarks: the face at (0.5, 0.2), the shoulders at (0.4, 0.6) and (0.6, 0.6)."""
    pts = [V(0.5, 0.2, 1.0)] * 33
    pts[0], pts[11], pts[12] = V(0.5, 0.2, nose), V(0.4, 0.6, 1.0), V(0.6, 0.6, 1.0)
    return pts


# Cues: a sound plays only after the new state has lasted DOWN_DELAY (bad) or UP_DELAY (good) seconds
c = Cues()
assert c.update(None, 100) is None  # good at the start: silent
assert c.update("Bad posture", 101) is None  # turns bad
assert c.update("Bad posture", 101 + DOWN_DELAY - 0.1) is None
assert c.update("Bad posture", 101 + DOWN_DELAY) == "down"
assert c.update("Bad posture", 130) is None  # only once
assert c.update("Bad posture", 131) is None  # another kind of bad: no new sound
assert c.update(None, 140) is None  # turns good
assert c.update("Bad posture", 141) is None  # a flicker back to bad: no "up" ...
assert c.update("Bad posture", 150) is None  # ... and no second "down"
assert c.update(None, 160) is None
assert c.update(None, 160 + UP_DELAY - 0.1) is None
assert c.update(None, 160 + UP_DELAY) == "up"
assert c.update(None, 200) is None  # only once
c = Cues()  # a dip shorter than DOWN_DELAY makes no sound at all, not even "up"
c.update("Bad posture", 0)
c.update(None, 1)
assert c.update(None, 10) is None
c = Cues()  # reset forgets that "down" played
c.update("Bad posture", 0)
assert c.update("Bad posture", DOWN_DELAY) == "down"
c.reset()
assert c.update(None, 50) is None and c.update(None, 60) is None

# fmt_span, nag_text
assert [fmt_span(s) for s in (0, 40, 59.6, 60, 125, 3570, 3900)] == ["0 s", "40 s", "1 min", "1 min", "2 min", "1 h 00 min", "1 h 05 min"]
assert nag_text("Bad posture", 20) == f"Bad posture for 20 s. {posture.TIP}"
assert nag_text("Bad posture", 120).startswith("Bad posture for 2 min. ")

# Breaks: a reminder after BREAK_AFTER of sitting, then every BREAK_REPEAT
b = Breaks(0)
assert not b.update(False, BREAK_AFTER - 1)
assert b.update(False, BREAK_AFTER)
assert not b.update(False, BREAK_AFTER + 1)
assert not b.update(False, BREAK_AFTER + BREAK_REPEAT - 1)
assert b.update(False, BREAK_AFTER + BREAK_REPEAT)
b = Breaks(0)  # a short trip is not a break
assert not b.update(True, 100) and not b.update(True, 100 + BREAK_AWAY - 1)
assert not b.update(False, 100 + BREAK_AWAY)
assert b.update(False, BREAK_AFTER)
b = Breaks(0)  # a trip of BREAK_AWAY or more is a break: the count starts again when you sit down
b.update(True, 1000)
b.update(True, 1000 + BREAK_AWAY)
assert b.since is None
sat = 1000 + BREAK_AWAY + 10
assert not b.update(False, sat) and b.since == sat
assert not b.update(False, sat + BREAK_AFTER - 1)
assert b.update(False, sat + BREAK_AFTER)
assert not b.update(True, sat + BREAK_AFTER + 1)  # never a reminder while away


# Camera: opens again after failed reads
class Fake:
    def __init__(self, good):
        self.good, self.released = good, False

    def isOpened(self):
        return True

    def read(self):
        return (True, "frame") if self.good else (False, None)

    def release(self):
        self.released = True


made = []


def opener():
    made.append(Fake(good=bool(made)))  # the first camera is dead, the second one works
    return made[-1]


cam = Camera(opener)
assert cam.read(0) is None and cam.lost_for(1) == 1
assert cam.read(CAMERA_RETRY - 1) is None and len(made) == 1  # too early to open it again
assert cam.read(CAMERA_RETRY) is None and len(made) == 2 and made[0].released
assert cam.read(CAMERA_RETRY + 1) == "frame" and cam.lost_for(CAMERA_RETRY + 9) == 0
# Timeline: bins of 10 s. A bin keeps the most serious state in it. Old bins fall out.
tl = Timeline(span=100, width=10)
assert tl.row(5) == [0] * 10
tl.add(5, T_OK)
tl.add(7, T_NAG)
tl.add(8, T_OK)
assert tl.row(9) == [0] * 9 + [T_NAG]
tl.add(15, T_DRIFT)
assert tl.row(19) == [0] * 8 + [T_NAG, T_DRIFT]
assert tl.row(105) == [T_DRIFT] + [0] * 9  # the first bin is older than 100 s
assert tl.row(110) == [0] * 10
for n in range(30):
    tl.add(10 * n, T_OK)
assert len(tl.bins) <= 10
assert len(Timeline().row(5000)) == CAM_W + SIDE_W - 32 and T_AWAY < T_OK < T_DRIFT < T_NAG

# aligned(): the share of OK bins. Away and empty bins do not count.
assert aligned([0, T_AWAY, T_OK, T_OK, T_OK, T_DRIFT]) == 75
assert aligned([T_NAG]) == 0 and aligned([T_OK, T_OK]) == 100
assert aligned([]) is None and aligned([0, T_AWAY]) is None

# outcome(): how you answered the nag
assert outcome(GRACE) == "FIXED" and outcome(GRACE + FIXED_IN - 1) == "FIXED"
assert outcome(GRACE + FIXED_IN) == "SLOW" and outcome(GRACE + REPEAT - 1) == "SLOW"
assert outcome(GRACE + REPEAT) == "IGNORED"


# log_entries(): the log panel and the numbers of the day
def tm(minute, second=0):
    return datetime(2026, 1, 1, 10, minute, second)


items, stats = log_entries([
    (tm(0), "start", ""), (tm(0, 8), "calibrate", "94%"), (tm(0, 30), "label", "good 96%"),
    (tm(1), "bad_start", "Bad posture"), (tm(1, 20), "nag", "Bad posture"), (tm(1, 40), "bad_end", "Bad posture"),       # 40 s: FIXED
    (tm(5), "bad_start", "Bad posture"), (tm(5, 19), "bad_end", "Bad posture"),                                       # a dip: not shown
    (tm(10), "bad_start", "Bad posture"), (tm(13, 10), "bad_end", "Bad posture"),                                     # 190 s: IGNORED
    (tm(20), "bad_start", "Bad posture"), (tm(21, 15), "bad_end", "Bad posture"),                                   # 75 s: SLOW
    (tm(30), "break", "1800"), (tm(31), "away", ""), (tm(39), "back", ""),
    (tm(40), "snooze", "300"), (tm(45), "resume", ""), (tm(50), "pause", ""),                                     # pause: still going on
    (tm(55), "bad_start", "Bad posture"), (tm(55, 20), "nag", "Bad posture")], tm(58))                                # an episode in progress
assert [(label, seconds, result) for _, label, seconds, result in items] == [
    ("PAUSE", 480, None), ("SNOOZE", 300, None), ("AWAY", 480, None), ("BREAK", 1800, None), ("BAD POSTURE", 75, "SLOW"),
    ("BAD POSTURE", 190, "IGNORED"), ("BAD POSTURE", 40, "FIXED"), ("LABEL GOOD 96%", None, None), ("CALIBRATED 94%", None, None),
    ("START", None, None)]
assert items[0][0] == tm(50) and items[-1][0] == tm(0)
assert stats == {"episodes": 3, "ignored": 1, "bad": 305, "avg": 305 / 3, "peak": (10, 3)}

assert log_entries([]) == ([], {"episodes": 0, "ignored": 0, "bad": 0, "avg": None, "peak": None})
items, _ = log_entries([(tm(0), "bad_start", "Bad posture"), (tm(0, 30), "bad_start", "Bad posture"), (tm(1), "stop", "")])
assert [(label, seconds) for _, label, seconds, _ in items] == [("BAD POSTURE", 30), ("BAD POSTURE", 30)]  # a new start ends the old one
items, _ = log_entries([(tm(0), "bad_start", "Bad posture"), (tm(30), "away", ""), (tm(40), "start", ""), (tm(41), "stop", "")])
assert [label for _, label, _, _ in items] == ["START"]  # a run without a stop row: its open intervals are dropped
_, stats = log_entries([(tm(0), "bad_start", "Bad posture"), (tm(1), "bad_end", "Bad posture")])
assert stats["episodes"] == 1
items, _ = log_entries([(tm(0), "calibrate", ""), (tm(1), "label", "bad")])
assert [label for _, label, _, _ in items] == ["LABEL BAD", "CALIBRATED"]  # rows without the accuracy
_, stats = log_entries([(datetime(2026, 1, 1, h), "bad_start", "Bad posture") if i % 2 == 0 else (datetime(2026, 1, 1, h, 5), "bad_end", "Bad posture")
                        for i, h in enumerate((9, 9, 14, 14))])
assert stats["peak"] == (9, 1)  # two hours with one episode each: the earlier one

# load_today(): the rows of today from the file. log() writes a row and remembers it.
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / "log.csv"
    path.write_text("timestamp,event,detail\n2025-12-31T23:59:59,stop,\n2026-01-01T09:00:00,start,\nnot a time,start,\n"
                    "2026-01-01T09:05:00,stop\n2026-01-01T09:06:00,bad_start,Bad posture\n")
    assert [(e, d) for _, e, d in load_today(path, today=datetime(2026, 1, 1).date())] == [("start", ""), ("stop", ""), ("bad_start", "Bad posture")]
    assert load_today(Path(tmp) / "missing.csv") == []  # yesterday, a bad time and a missing file are skipped. A missing detail is empty.
    old_log, old_rows = posture.LOG, list(posture.ROWS)
    posture.LOG = Path(tmp) / "new" / "log.csv"
    posture.ROWS.clear()
    posture.log("nag", "Bad posture")
    assert posture.LOG.read_text().splitlines()[0] == "timestamp,event,detail" and posture.LOG.read_text().endswith(",nag,Bad posture\n")
    assert [(e, d) for _, e, d in posture.ROWS] == [("nag", "Bad posture")]
    # save_samples() and load_samples(): the calibrations add up. Rows from another version or broken rows are skipped.
    samples = Path(tmp) / "data" / "samples.csv"
    one = [0.5] * len(posture.NAMES)
    posture.save_samples([(0, "good", one), (1, "bad", one), (1, "bad", one)], samples)
    posture.save_samples([(0, "good", one)], samples)
    with samples.open("a") as f:
        f.write("2026-01-01T09:00:00,0,good,1,2\n2026-01-01T09:00:00,0,good," + ",".join(["x"] * len(one)) + "\n"
                "2026-01-01T09:00:00,0,good," + ",".join(["nan"] * len(one)) + "\n2026-01-01T09:00:00,0,maybe," + ",".join(["1"] * len(one)) + "\n")
    groups, X, y = posture.load_samples(samples)
    assert samples.read_text().splitlines()[0].startswith("session,step,label,shoulders_x,")
    assert X == [one] * 4 and y == [False, True, True, False] and groups[1] == groups[2] != groups[0] and groups[3].endswith("/0")
    assert posture.load_samples(Path(tmp) / "missing.csv") == ([], [], [])
    posture.LOG, posture.ROWS[:] = old_log, old_rows

# buttons: the layout is inside the controls, the buttons do not touch, a click on the middle of a button gives its key
rects = button_rects()
assert [r[0] for r in rects] == [b[0] for b in BUTTONS] == list("cgbpsmnfq")
assert all(y0 >= CAM_H and x1 <= CAM_W + SIDE_W and y1 <= CAM_H + BAR_H for _, _, x0, y0, x1, y1 in rects)
assert all(a[4] < b[2] for a, b in zip(rects, rects[1:]))
assert all(button_at((x0 + x1) // 2, (y0 + y1) // 2) == key for key, _, x0, y0, x1, y1 in rects)
assert all(button_at(x, y) == key for key, _, x0, y0, x1, y1 in rects for x, y in ((x0, y0), (x1, y0), (x0, y1), (x1, y1)))  # the corners count
assert all(button_at(x, y) is None for _, _, x0, y0, x1, y1 in rects for x, y in ((x0 - 1, y0), (x1 + 1, y0), (x0, y0 - 1), (x1, y1 + 1)))
assert button_at(5, 5) is None and button_at(CAM_W + 100, 100) is None and button_at(rects[0][2] - 1, rects[0][3]) is None
assert button_at(rects[1][4] + 3, rects[1][3] + 3) is None  # the gap between two buttons
assert button_style("p", "PAUSE", "run", []) == ("PAUSE", "plain") and button_style("p", "PAUSE", "pause", []) == ("RESUME", "active")
assert button_style("p", "PAUSE", "snooze", [])[0] == "RESUME" and button_style("p", "PAUSE", "calibrate", [])[1] == "disabled"
assert button_style("s", "SNOOZE", "run", [])[1] == "plain" and button_style("s", "SNOOZE", "snooze", [])[1] == "active"
assert button_style("s", "SNOOZE", "pause", [])[1] == "disabled" and button_style("c", "CALIBRATE", "calibrate", [])[1] == "active"
assert button_style("g", "GOOD", "run", [])[1] == "plain" and button_style("b", "BAD", "calibrate", [])[1] == "disabled"  # one recording at a time
assert button_style("m", "SOUND", "run", ["notifications"])[1] == "on" and button_style("m", "SOUND", "run", ["sound"])[1] == "off"
assert button_style("n", "NOTIFY", "run", ["sound"])[1] == "on" and button_style("n", "NOTIFY", "run", ["notifications"])[1] == "off"

# draw(): only if OpenCV is installed (uv run --with mediapipe tests/test_posture.py)
try:
    import cv2
    import numpy as np
except ImportError:
    print("skipped draw(): OpenCV is not installed")
else:
    video = np.full((CAM_H, CAM_W, 3), 120, np.uint8)
    lm = seen_lm()
    row = [T_OK] * 918 + [T_DRIFT] * 5 + [T_NAG] * 5
    items, stats = log_entries([(tm(1), "bad_start", "Bad posture"), (tm(1, 40), "bad_end", "Bad posture")])
    shown = draw(video.copy(), View("Bad posture  42s", RED, lm=lm, level="nag", stats=0.8, problem="Bad posture", off=["sound"],
                                    sitting=1520, row=row, aligned=aligned(row), items=items, today=stats, live=("Bad posture", 42),
                                    clock="2026-01-01 10:00:00"))
    assert shown.shape == (CAM_H + BAR_H, CAM_W + SIDE_W, 3)
    # the frame of the picture: red and thick after a nag, and only inside the picture
    assert [tuple(shown[y, x]) for y, x in ((2, 320), (CAM_H - 3, 320), (240, 2), (240, CAM_W - 3))] == [RED] * 4
    assert tuple(shown[CAM_H + 2, 320]) == BG and tuple(shown[240, CAM_W + 2]) == BG and tuple(shown[8, 320]) != RED
    assert tuple(draw(video.copy(), View("x", YELLOW, level="drift"))[1, 320]) == YELLOW
    assert tuple(draw(video.copy(), View("OK", GREEN))[1, 320]) == GREEN
    assert tuple(draw(video.copy(), View("PAUSED", DIM, mode="pause"))[1, 320]) == EDGE
    assert tuple(draw(video.copy(), View("CAL", YELLOW, mode="calibrate"))[1, 320]) == YELLOW
    # the timeline in the controls
    y, x = CAM_H + 120 + 13, 16
    assert [tuple(shown[y, x + i]) for i in (0, 922, 927)] == [GREEN, YELLOW, RED]
    # the figure: a line for the shoulders and one dot for the head, mirrored or not
    assert tuple(shown[round(0.6 * CAM_H), 320]) == RED and tuple(shown[round(0.2 * CAM_H), 320]) == RED
    left = [V(0.3, p.y, p.visibility) if i < 11 else p for i, p in enumerate(lm)]  # the head on the left of the picture
    assert tuple(draw(video.copy(), View("OK", GREEN, lm=left))[round(0.2 * CAM_H), round(0.3 * CAM_W)]) == GREEN
    assert tuple(draw(video.copy(), View("OK", GREEN, lm=left, mirror=True))[round(0.2 * CAM_H), round(0.7 * CAM_W)]) == GREEN
    assert tuple(draw(video.copy(), View("OK", GREEN, lm=seen_lm(nose=0.0)))[round(0.2 * CAM_H), 320]) != GREEN  # not seen: no figure
    # the scanlines
    flat = draw(video.copy(), View("OK", GREEN))
    assert (flat[242, 320] < flat[241, 320]).all() == CRT
    # the log: the outcome has its colour, and an empty log says so
    assert (shown[200:CAM_H, CAM_W:] == GREEN).all(axis=2).any() and not (draw(video.copy(), View("OK", GREEN))[200:CAM_H, CAM_W:] == GREEN).all(axis=2).any()
    now_row = lambda img: (img[190:212, CAM_W + 16:CAM_W + 60] == RED).all(axis=2).any()  # "NOW" in red, the first row of the log
    assert now_row(shown) and not now_row(draw(video.copy(), View("OK", GREEN, items=items, today=stats)))
    # the buttons: a switched on toggle has a green border, a switched off one a grey border
    by_key = {r[0]: r for r in button_rects()}
    mid = lambda key: (by_key[key][3] + by_key[key][5]) // 2
    assert tuple(shown[mid("n"), by_key["n"][2]]) == GREEN and tuple(shown[mid("m"), by_key["m"][2]]) == EDGE
    # the hint, the countdown and the calibration bar
    hinted = draw(video.copy(), View("OK", GREEN, hint="No person in view"))
    assert tuple(hinted[CAM_H - 5, 5]) == BG and tuple(flat[CAM_H - 5, 5]) != BG
    assert draw(video.copy(), View("Sit straight: 3", YELLOW, mode="calibrate", big="3"))[200:300, 250:390].max() == 235
    bar = draw(video.copy(), View("Calibrating...", YELLOW, mode="calibrate", progress=0.5))
    assert tuple(bar[CAM_H + 133, 16 + 300]) == YELLOW and tuple(bar[CAM_H + 133, 16 + 600]) != YELLOW
    # mirror: a lit point on the left of the picture appears on the right
    dot = np.zeros((CAM_H, CAM_W, 3), np.uint8)
    dot[100, 50] = (255, 255, 255)
    mirrored, unflipped = draw(dot.copy(), View("OK", GREEN, mirror=True)), draw(dot.copy(), View("OK", GREEN))
    assert mirrored[100, CAM_W - 1 - 50].all() and not mirrored[100, 50].any()
    assert unflipped[100, 50].all() and not unflipped[100, CAM_W - 1 - 50].any()
    # the log and the controls are kept between frames, but never stale and never shared with the caller
    base = View("OK", GREEN, row=row, sitting=100)
    assert posture.panels(base) is posture.panels(View("OK", GREEN, row=row, sitting=100.4, lm=lm, mirror=True, hint="x", clock="t"))
    assert posture.panels(View("OK", GREEN, row=row, sitting=161)) is not posture.panels(base)
    assert not np.array_equal(draw(video.copy(), View("OK", GREEN))[CAM_H:], draw(video.copy(), View("AWAY", GREEN))[CAM_H:])
    assert not np.array_equal(draw(video.copy(), View("OK", GREEN, stats=0.1))[CAM_H:], draw(video.copy(), View("OK", GREEN, stats=0.9))[CAM_H:])
    first = draw(video.copy(), base)
    first[:] = 0  # the caller may do anything with the image
    assert draw(video.copy(), base)[CAM_H:].any()
    for v in (View("SNOOZED 4:32", DIM, mode="snooze", row=[0] * 928), View("PAUSED", DIM, mode="pause"), View("AWAY", DIM, hint="No person in view")):
        assert draw(video.copy(), v).shape == (CAM_H + BAR_H, CAM_W + SIDE_W, 3)

# The version in posture.py is the newest version in CHANGELOG.md
changelog = (Path(__file__).resolve().parent.parent / "CHANGELOG.md").read_text()
assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION)
assert re.search(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.M).group(1) == VERSION
print("ok")
