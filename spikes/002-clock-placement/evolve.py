"""Two-gene specialization of pack_demo/evolve_pack.py, in KiCad's screen coordinates.
Replace the airwire objective with clearance-tested tracks between ordered BOOT contacts.
"""

import math, random
from functools import lru_cache
import shapely as s
from shapely import affinity
import pcbnew as k
from rim import courts


def transform(ref, pose):
    x, y, a = pose
    return affinity.translate(affinity.rotate(ref, -a, origin=(0, 0)), x, y)


def lands(pose):
    x, y, a = pose
    th = math.radians(a)
    return tuple((round(x + i * math.cos(th), 6), round(y - i * math.sin(th), 6)) for i in (-0.825, 0.825))


class Cell:
    def __init__(self, board, poses, tr, vi):
        self.poses = poses
        b = k.LoadBoard(str(board))
        ct = dict(courts(b))
        assert len(ct) == 98
        assert not any(b.FindFootprintByReference(r).IsLocked() for r in ("R2", "TP5"))
        self.shape = {}
        for r in ("R2", "TP5"):
            x, y, a = poses[r]
            assert a == 0
            self.shape[r] = affinity.translate(ct.pop(r), -x, -y)
        self.fixed = s.union_all(list(ct.values()))
        self.u1 = ct["U1"]
        self.old_u1 = transform(self.shape["R2"], poses["R2"]).distance(ct["U1"])
        self.holes = s.MultiPoint([(x, y) for _, x, y in vi if 32 < x < 40 and 33.5 < y < 41])
        # Fixed front pads outside the two movable courtyards. Use conservative rectangles.
        obs = []
        for f in b.GetFootprints():
            if f.GetReference() in self.shape:
                continue
            for p in f.Pads():
                bb = p.GetBoundingBox()
                x, y = k.ToMM(bb.GetPosition())
                u, v = k.ToMM(bb.GetEnd())
                if 31 < x - 100 < 41 and 31 < y - 50 < 41:
                    obs.append((p.GetNetname(), s.box(x - 100, y - 50, u - 100, v - 50)))
        for net, x, y in vi:
            if 31 < x < 41 and 31 < y < 41:
                obs.append((net, s.Point(x, y).buffer(0.225)))
        for net, layer, width, p, z in tr:
            if (
                layer == "F"
                and net != "BOOT"
                and 31 <= max(p[0], z[0])
                and min(p[0], z[0]) <= 40
                and max(p[1], z[1]) >= 33
                and min(p[1], z[1]) < 41
            ):
                obs.append((net, s.LineString([p, z]).buffer(width / 2)))
        self.obstacle = {net: s.union_all([g for tag, g in obs if tag != net]) for net in ("V33", "BOOT")}
        fp = b.FindFootprintByReference("R2")
        pad = next(iter(fp.Pads()))
        w, h = k.ToMM(pad.GetSize())
        rad = k.ToMM(pad.GetRoundRectCornerRadius())
        self.pad = s.box(-w / 2 + rad, -h / 2 + rad, w / 2 - rad, h / 2 - rad).buffer(rad)
        self.test_radius = k.ToMM(next(iter(b.FindFootprintByReference("TP5").Pads())).GetSize())[0] / 2
        assert abs(self.test_radius - 0.725) < 1e-7
        self.gap = 0.08

    @lru_cache(None)
    def geom(self, r, t):
        a = transform(self.shape["R2"], r)
        b = transform(self.shape["TP5"], t)
        return (
            min(a.distance(b), self.fixed.distance(a), self.fixed.distance(b)),
            a.distance(self.u1),
            a.union(b).convex_hull.area,
        )

    def validate(self, p):
        if set(p) != set(self.poses) or any(self.poses[k] != v for k, v in p.items() if k not in self.shape):
            raise ValueError("anchor")
        r, t = tuple(p["R2"]), tuple(p["TP5"])
        if not (34 < r[0] < 37 and 35 < r[1] < 39 and 35 < t[0] < 38 and 35 < t[1] < 39 and t[2] == 0):
            raise ValueError("pocket")
        g, radio, _ = self.geom(r, t)
        if g < self.gap - 1e-6 or radio < self.old_u1 - 1e-6:
            raise ValueError("courtyards")

    @lru_cache(None)
    def evaluate(self, r, t):
        if not (
            35.35 <= r[0] <= 36.3
            and 36.15 <= r[1] <= 37.15
            and 36.71 <= t[0] <= 36.73
            and 37.7 <= t[1] <= 38.53
        ):
            return
        g, radio, hull = self.geom(r, t)
        if g < self.gap - 1e-6 or radio < self.old_u1 - 1e-6:
            return
        supply, strap = lands(r)
        if not (36.1 <= supply[1] <= 39.1 and 36.55 <= strap[0] <= 37.15 and strap[1] > 35.75):
            return
        vs = transform(self.pad, (*supply, r[2]))
        sig = transform(self.pad, (*strap, r[2]))
        tp = s.Point(*t[:2]).buffer(self.test_radius, 64)
        if min(vs.distance(self.holes), sig.distance(self.holes), tp.distance(self.holes)) < 0.265:
            return
        fanout = [
            (38.6, 32.4),
            (38, 33),
            (38, 34.1),
            (strap[0], round(34.1 + 38 - strap[0], 6)),
            strap,
            tuple(t[:2]),
        ]
        boot = s.LineString(fanout)
        if not boot.is_simple:
            return
        # Feed the left land from the existing rail, not a via in a pad.
        feed = [(35.15, supply[1]), supply]
        rail = s.LineString(feed).buffer(0.105)
        if rail.is_empty:
            rail = s.Point(supply).buffer(0.105)
        hot = boot.buffer(0.08).union(tp).union(sig)
        cold = rail.union(vs)
        if (
            min(hot.distance(self.obstacle["BOOT"]), cold.distance(self.obstacle["V33"]), hot.distance(cold))
            < 0.157
        ):
            return
        # Avoid giving credit to a pad hanging off a tangent: use both pad centres.
        score = (
            boot.length
            + 0.18 * math.dist(*feed)
            + 0.03 * hull
            + 0.2 * abs(strap[0] - t[0])
            + 0.06 * math.dist(r[:2], self.poses["R2"][:2])
        )
        return dict(
            score=round(score, 8),
            length=round(boot.length, 6),
            R2=r,
            TP5=t,
            path=fanout,
            feed=feed,
            gap=round(g, 6),
            hull=round(hull, 5),
        )

    def solve(self, mode, seed):
        assert mode in ("ortho", "free")
        rng = random.Random(seed)
        pool = {}
        calls = valid = 0

        def visit(r, t):
            nonlocal valid, calls
            calls += 1
            a = round((r[2] + 180) % 360 - 180, 1)
            if mode != "free":
                a = round(a / 90) * 90
            r = (round(r[0], 2), round(r[1], 2), a)
            t = (round(t[0], 2), round(t[1], 2), 0)
            d = self.evaluate(r, t)
            if d:
                pool[(r, t)] = d
                valid += 1

        # Common seeds; include the starting resistor and the four cardinal directions.
        for x in (36, 36.1):
            for y in (36.3, 36.5, 36.8, 37.1):
                for a in (0, 90, 180, 270):
                    for ty in (38.1, 38.5):
                        visit((x, y, a), (36.72, ty, 0))
        if not pool:
            raise RuntimeError("no legal seed")
        for gen in range(28):
            elite = sorted(pool.values(), key=lambda d: d["score"])[:12]
            strength = 1 - gen / 32
            for j in range(32):
                # Recombine complete poses; no swapping unlike packages or rotating a probe.
                r = rng.choice(elite)["R2"]
                t = rng.choice(elite)["TP5"]
                roll = rng.random()
                jitter = rng.gauss(0, 18 * strength)
                jump = rng.uniform(-180, 180)
                angle = (
                    r[2] + jitter
                    if roll < 0.6
                    else jump
                    if roll < 0.75
                    else r[2] + 180 + jitter
                    if roll < 0.8
                    else r[2]
                )
                dx = rng.gauss(0, 0.13 * strength)
                dy = rng.gauss(0, 0.24 * strength)
                if j % 4 == 0:
                    dx = dy = 0
                    angle = r[2]
                visit(
                    (r[0] + dx, r[1] + dy, angle),
                    (t[0] + rng.gauss(0, 0.012), t[1] + rng.gauss(0, 0.21 * strength), 0),
                )
        best = min(pool.values(), key=lambda d: d["score"])
        self.validate(dict(self.poses, R2=best["R2"], TP5=best["TP5"]))
        tilted = [v for v in pool.values() if v["R2"][2] % 90]
        alt = min((z for z in tilted if abs(z["R2"][2]) >= 1), key=lambda z: z["score"], default=None)
        return dict(
            mode=mode,
            seed=seed,
            attempts=calls,
            legal=valid,
            unique=len(pool),
            unique_tilted=len(tilted),
            best_tilt=alt,
        ), best
