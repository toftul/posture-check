"""Posture detection: MediaPipe pose landmarks in, the chance of bad posture out.

The landmarks are the 33 points of MediaPipe Pose: .x and .y in 0-1 of the frame with an optional .visibility, and the
same points in metres ("world"). A small model that you train on your own recordings turns them into a chance of bad
posture: logistic regression on all the numbers of features(). No camera, window, sound or timing here.
"""
import math

import numpy as np

BAD = 0.6           # chance of bad posture above this = bad
BAD_EXIT = 0.4      # once bad, the chance must fall below this to end it (stops flicker at the limit)
MIN_VISIBLE = 0.3   # the nose and both shoulders must be at least this visible, or nobody is seen
PROBLEM = "Bad posture"
L2 = 1.0            # penalty on large weights: many numbers and few samples, so the model must stay simple
KEY = {"nose": 0, "left shoulder": 11, "right shoulder": 12}  # the landmarks that must be seen
POINTS = (*range(15), 23, 24)  # face, shoulders, elbows, hips. Not the hands (they move as you type) or the legs (under the desk)
NAMES = (["shoulders_x", "shoulders_y", "shoulder_span"]
         + [f"{i}_{k}" for i in POINTS for k in ("x", "y", "visibility", "world_x", "world_y", "world_z")]
         + ["head_forward", "head_side", "head_up", "neck_angle"])  # what features() returns, in order


def seen(p):
    """True if MediaPipe is sure about this landmark. Points off the frame or hidden get a low visibility."""
    v = getattr(p, "visibility", None)
    return v is None or v >= MIN_VISIBLE


def outline(lm, w=1, h=1):
    """The points the window draws, scaled to w x h: (head, left shoulder, right shoulder).
    The head is the mean of the 11 face points, a steadier centre than the nose. None if a key point is not seen."""
    if not all(seen(lm[i]) for i in KEY.values()):
        return None
    px = [(p.x * w, p.y * h) for p in lm[:13]]
    return tuple(sum(c) / 11 for c in zip(*px[:11])), px[11], px[12]


def body_frame(world):
    """The head in a frame fixed to your trunk (after slouch_tracker): forward, sideways and up in trunk lengths,
    and the angle between neck and trunk. These numbers do not change when the camera turns."""
    def at(*ix):
        return np.mean([(world[i].x, world[i].y, world[i].z) for i in ix], axis=0)

    shoulders, trunk = at(11, 12), at(11, 12) - at(23, 24)
    side = at(12) - at(11)
    length = np.linalg.norm(trunk)
    if length < 1e-6:
        return [0.0] * 4
    up = trunk / length
    side = side - side @ up * up
    if np.linalg.norm(side) < 1e-6:
        return [0.0] * 4
    side /= np.linalg.norm(side)
    head = at(7, 8) - shoulders  # the middle of the ears
    return [head @ np.cross(up, side) / length, head @ side / length, head @ up / length,
            math.atan2(np.linalg.norm(np.cross(head, trunk)), head @ trunk)]


def features(lm, world, w, h):
    """All the numbers the model sees, in the order of NAMES. None if the nose or a shoulder is not seen
    or the shoulders collapse. The 2D points are relative to the middle of the shoulders, in shoulder widths."""
    points = outline(lm, w, h)
    if points is None:
        return None
    _, left, right = points
    span = math.dist(left, right)
    if span < 20:
        return None
    cx, cy = (left[0] + right[0]) / 2, (left[1] + right[1]) / 2
    f = [cx / w, cy / h, span / w]  # where you sit in the frame and how close to the camera
    for i in POINTS:
        p, q = lm[i], world[i]
        f += [(p.x * w - cx) / span, (p.y * h - cy) / span, getattr(p, "visibility", 1.0), q.x, q.y, q.z]
    return f + body_frame(world)


def train(X, y, steps=20):
    """Logistic regression with an L2 penalty, fitted by Newton steps. X: samples x numbers, y: True = bad posture."""
    X, y = np.asarray(X, float), np.asarray(y, float)
    if len(np.unique(y)) < 2:
        raise ValueError("training needs both good and bad samples")
    # A number that hardly moved in the recording must not swing the chance later. All numbers are on scales of 0.1 to 1.
    mean, std = X.mean(0), np.maximum(X.std(0), 0.01)
    Z = np.c_[(X - mean) / std, np.ones(len(X))]
    penalty = np.diag([L2] * X.shape[1] + [0])  # the bias is free
    s = np.where(y == 1, 0.5 / y.mean(), 0.5 / (1 - y.mean()))  # good and bad weigh the same, whatever their sample counts
    w = np.zeros(Z.shape[1])
    for _ in range(steps):
        p = 1 / (1 + np.exp(-np.clip(Z @ w, -30, 30)))
        w -= np.linalg.solve((Z.T * (s * p * (1 - p))) @ Z + penalty, Z.T @ (s * (p - y)) + penalty @ w)
    return {"mean": mean, "std": std, "w": w}


def chance(model, f):
    """The chance of bad posture for one list of numbers (a float), or for a matrix of them (one per row)."""
    z = (np.asarray(f, float) - model["mean"]) / model["std"]
    return 1 / (1 + np.exp(-np.clip(z @ model["w"][:-1] + model["w"][-1], -30, 30)))


def held_out(X, y, groups):
    """The share of samples the model gets right when their group (one step of one recording) is left out of training.
    None if no group can be left out with both good and bad samples in the rest."""
    X, y, groups = np.asarray(X, float), np.asarray(y, bool), np.asarray(groups)
    right = tried = 0
    for g in np.unique(groups):
        out = groups == g
        if len(np.unique(y[~out])) < 2:
            continue
        right += ((chance(train(X[~out], y[~out]), X[out]) > 0.5) == y[out]).sum()
        tried += out.sum()
    return right / tried if tried else None


def judge(p, prev=None):
    """The problem now, or None. p is the chance of bad posture, prev the problem a moment ago (hysteresis)."""
    return PROBLEM if p > (BAD_EXIT if prev else BAD) else None


def hint_for(lm):
    """What to tell you when the frame cannot be measured: a short text, or None."""
    if lm is None:
        return "No person in view"
    names = [name for name, i in KEY.items() if not seen(lm[i])]
    return f"Not seen: {', '.join(names)}" if names else None
