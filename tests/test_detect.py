"""Checks for the detection logic. Run from anywhere: python3 tests/test_detect.py (needs numpy)."""
import random
import sys
from collections import namedtuple
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from detect import (BAD, BAD_EXIT, MIN_VISIBLE, NAMES, PROBLEM, body_frame, chance, features, held_out, hint_for, judge, outline,
                    train)

P = namedtuple("P", "x y")
V = namedtuple("V", "x y visibility")
W = namedtuple("W", "x y z")


def seen_lm(nose=1.0, left=1.0, right=1.0, ears=1.0):
    pts = [V(0.5, 0.2, 1.0)] * 33
    pts[0], pts[7], pts[8], pts[11], pts[12] = V(0.5, 0.2, nose), V(0.45, 0.2, ears), V(0.55, 0.2, ears), V(0.4, 0.6, left), V(0.6, 0.6, right)
    return pts


def world(forward=0.0):
    """A person in metres, y down: hips at 0, shoulders 0.5 m up, ears 0.25 m above the shoulders and `forward` toward the camera (-z)."""
    pts = [W(0, -0.75, -forward)] * 33
    pts[11], pts[12], pts[23], pts[24] = W(-0.2, -0.5, 0), W(0.2, -0.5, 0), W(-0.15, 0, 0), W(0.15, 0, 0)
    return pts


# outline(): the head and shoulders, in 0-1 or in pixels. The figure in the window draws them.
lm = [P(0.5, 0.2)] * 11 + [P(0.4, 0.6), P(0.6, 0.6)]
assert outline(lm) == ((0.5, 0.2), (0.4, 0.6), (0.6, 0.6))
(hx, hy), left, right = outline(lm, 100, 100)
assert round(hx, 9) == 50 and round(hy, 9) == 20 and left == (40, 60) and right == (60, 60)
assert outline(seen_lm(nose=0.0)) is None

# features(): one number for each name. A landmark that MediaPipe is not sure about means nobody is seen.
f = features(seen_lm(), world(), 100, 100)
assert len(f) == len(NAMES) and all(np.isfinite(f))
assert f[:3] == [0.5, 0.6, 0.2]  # the middle of the shoulders and their span, in frame sizes
assert features(seen_lm(nose=MIN_VISIBLE - 0.01), world(), 100, 100) is None
assert features(seen_lm(left=MIN_VISIBLE - 0.01), world(), 100, 100) is None  # a shoulder off the frame
assert features(seen_lm(right=MIN_VISIBLE - 0.01), world(), 100, 100) is None
assert features(seen_lm(ears=0.0), world(), 100, 100) is not None  # at 45 degrees one ear is always hidden: not needed
assert features([P(0.5, 0.2)] * 11 + [P(0.5, 0.6)] * 2 + [P(0.5, 0.9)] * 20, world(), 100, 100) is None  # shoulders on top of each other

# body_frame(): the head straight above the shoulders, then forward. The numbers do not change when the camera turns.
fwd, side, up, angle = body_frame(world())
assert abs(fwd) < 1e-9 and abs(side) < 1e-9 and up == 0.5 and abs(angle) < 1e-9
ahead = body_frame(world(forward=0.2))
assert abs(abs(ahead[0]) - 0.4) < 1e-9 and ahead[3] > 0.6  # 0.2 m forward = 0.4 trunk lengths
c, s = np.cos(0.5), np.sin(0.5)
turned = [W(c * p.x + s * p.z, p.y, -s * p.x + c * p.z) for p in world(forward=0.2)]  # the camera 29 degrees to the side
assert np.allclose(body_frame(turned), ahead)
assert body_frame([W(0, 0, 0)] * 33) == [0.0] * 4  # no trunk: zeros, not NaN

# train() and chance(): learns which side is bad, also with numbers that never change and with many more numbers than samples
rng = np.random.default_rng(1)
X = rng.normal(size=(60, 200))
X[:, 5] = 7.0
y = X[:, 0] + 0.5 * X[:, 1] > 0
model = train(X, y)
assert ((chance(model, X) > 0.5) == y).mean() > 0.95
assert 0 <= chance(model, X[0]) <= 1 and np.ndim(chance(model, X[0])) == 0
assert np.isfinite(chance(model, X[0] * 1e6))  # no overflow
try:
    train(X, [True] * 60)
    raise AssertionError("train() must refuse one kind of sample")
except ValueError:
    pass

# held_out(): a group the model never saw, as in one calibration: good, bad, bad, good. Good on a real signal, poor on noise.
groups = np.repeat(np.arange(4), 20)
y = (groups == 1) | (groups == 2)
X = rng.normal(size=(80, len(NAMES)))
X[:, :20] += 1.5 * y[:, None]  # bad posture moves many numbers a little
assert held_out(X, y, groups) > 0.9
assert held_out(rng.normal(size=(80, len(NAMES))), y, groups) < 0.75
assert held_out(X[:40], y[:40], groups[:40]) is None  # one good and one bad group: the rest always has one kind only

# judge(): hysteresis. A problem ends only below BAD_EXIT, so a chance that hovers at the limit does not flicker
assert judge(BAD + 0.01) == PROBLEM and judge(BAD - 0.01) is None
mid = (BAD + BAD_EXIT) / 2
assert judge(mid) is None and judge(mid, PROBLEM) == PROBLEM and judge(BAD_EXIT - 0.01, PROBLEM) is None
assert BAD_EXIT < 0.5 < BAD < 1


def flips(use_memory):
    """How often the problem starts or ends for a chance that hovers around the limit."""
    rng, problem, count = random.Random(1), None, 0
    for _ in range(500):
        new = judge(rng.uniform(BAD - 0.05, BAD + 0.05), problem if use_memory else None)
        count += new != problem
        problem = new
    return count


assert flips(False) > 100 and flips(True) < 5  # without hysteresis the problem flickers; with it, it flips once

# hint_for(): why a frame could not be measured
assert hint_for(None) == "No person in view"
assert hint_for(seen_lm()) is None
assert hint_for(seen_lm(nose=0.0)) == "Not seen: nose"
assert hint_for(seen_lm(left=0.0, right=0.0)) == "Not seen: left shoulder, right shoulder"
assert hint_for(seen_lm(ears=0.0)) is None  # an ear is not needed
print("ok")
