#!/usr/bin/env python3
"""Parametric GT2 pulley (2 mm pitch) -> STEP.

Install once:   pip install cadquery

Examples:
  python polea_gt2.py                                   (20 teeth, 5 mm shaft, 6 mm belt)
  python polea_gt2.py --teeth 100 --shaft 12 --belt-width 9
  python polea_gt2.py --teeth 20 40 60 --shaft 5 8      (generates every combination)
  python polea_gt2.py --shaft-clearance 0 --tooth-clearance 0   (for machining)

All dimensions are in mm.
"""
import argparse
import itertools
import math
import sys
from pathlib import Path

# ---------------------------------------------------------------- GT2 profile
PITCH = 2.0               # distance between teeth
PITCH_LINE_OFFSET = 0.254 # from the pitch line to the outside diameter
GROOVE_DEPTH = 0.75       # tooth groove depth
FLANK_CENTER = 0.4        # flank arc center, on each side of the groove's axis
FLANK_RADIUS = 1.0
ROOT_RADIUS = 0.555
TIP_ROUNDING = 0.15       # tooth tip rounding

# ---------------------------------------------------------------- Pulley
MIN_WALL = 1.0            # minimum material between the bore and the bottom of the teeth
FLANGE_EDGE = 1.0         # straight thickness of each flange
BELT_PLAY = 1.0           # extra width between flanges
M3_TAP_DRILL = 2.5        # hole to be tapped M3
BORE_CHAMFER = 0.4
BASE_CHAMFER = 0.3


def max_shaft(teeth, shaft_clearance=0.15, tooth_clearance=0.05):
    """Largest shaft diameter that leaves MIN_WALL under the teeth."""
    r_out = teeth * PITCH / math.pi / 2 - PITCH_LINE_OFFSET
    return 2 * (r_out - GROOVE_DEPTH - tooth_clearance - MIN_WALL) - shaft_clearance


def validate(teeth, shaft, belt_width, hub_height, hub_wall, shaft_clearance, tooth_clearance):
    if not 16 <= teeth <= 1000:
        raise ValueError("the number of teeth must be between 16 and 1000")
    if shaft <= 0 or belt_width <= 0:
        raise ValueError("shaft diameter and belt width must be greater than 0")
    if hub_height < 5 or hub_wall < 4:
        raise ValueError("the hub needs a height of at least 5 mm and a wall of at least 4 mm for the set screws")
    if not 0 <= shaft_clearance <= 0.4 or not 0 <= tooth_clearance <= 0.15:
        raise ValueError("shaft clearance: 0 to 0.4 mm; tooth clearance: 0 to 0.15 mm")
    maximum = max_shaft(teeth, shaft_clearance, tooth_clearance)
    if shaft > maximum:
        raise ValueError(f"with {teeth} teeth the shaft can be up to {maximum:.2f} mm "
                         f"(you asked for {shaft:g}); reduce the shaft or add teeth")


def toothed_outline(cq, teeth, h):
    """Closed outline of the toothed ring: three arcs per groove and rounded tips."""
    V = cq.Vector
    r = teeth * PITCH / math.pi / 2 - PITCH_LINE_OFFSET
    c, a, f = FLANK_CENTER, FLANK_RADIUS + h, TIP_ROUNDING
    center_gap = FLANK_RADIUS - ROOT_RADIUS                # distance between arc centers
    drop = math.sqrt(center_gap ** 2 - c ** 2)
    jx, jy = c / center_gap * a - c, r - drop / center_gap * a  # flank-root junction
    # Rounding center: tangent to the outside circle from inside and to the flank from outside
    d = math.hypot(r, c)
    s = ((r - f) ** 2 - (a + f) ** 2 + d ** 2) / (2 * d)
    t = math.sqrt((r - f) ** 2 - s ** 2)
    fx, fy = (t * r - s * c) / d, (s * r + t * c) / d
    tx, ty = fx * r / (r - f), fy * r / (r - f)               # rounding-outside
    kx, ky = -c + (fx + c) * a / (a + f), r + (fy - r) * a / (a + f)  # rounding-flank

    def arc_mid(p, q, center, radius):
        mx, my = (p[0] + q[0]) / 2 - center[0], (p[1] + q[1]) / 2 - center[1]
        k = radius / math.hypot(mx, my)
        return center[0] + mx * k, center[1] + my * k

    m_round = arc_mid((tx, ty), (kx, ky), (fx, fy), f)
    m_flank = arc_mid((kx, ky), (jx, jy), (-c, r), a)
    mirror = lambda p: (-p[0], p[1])
    T, K, J = (tx, ty), (kx, ky), (jx, jy)
    root = (0, r - GROOVE_DEPTH - h)
    arcs = [(T, m_round, K), (K, m_flank, J), (J, root, mirror(J)),
             (mirror(J), mirror(m_flank), mirror(K)), (mirror(K), mirror(m_round), mirror(T))]

    pitch_ang = 2 * math.pi / teeth
    half_ang = pitch_ang / 2

    def rotate(p, ang):
        co, se = math.cos(ang), math.sin(ang)
        return V(p[0] * co - p[1] * se, p[0] * se + p[1] * co, 0)

    edges = []
    for i in range(teeth):
        ang = i * pitch_ang
        end = rotate(T, ang + pitch_ang) if i < teeth - 1 else rotate(T, 0)
        for p, m, q in arcs:
            edges.append(cq.Edge.makeThreePointArc(rotate(p, ang), rotate(m, ang), rotate(q, ang)))
        crest = rotate((0, r), ang + half_ang)
        edges.append(cq.Edge.makeThreePointArc(rotate(mirror(T), ang), crest, end))
    return cq.Wire.assembleEdges(edges), r


def pulley(teeth=20, shaft=5.0, belt_width=6.0, hub_height=7.0, hub_wall=5.5,
          shaft_clearance=0.15, tooth_clearance=0.05):
    """Return the pulley as a CadQuery solid."""
    validate(teeth, shaft, belt_width, hub_height, hub_wall, shaft_clearance, tooth_clearance)
    import cadquery as cq

    outline, r_out = toothed_outline(cq, teeth, tooth_clearance)
    b = (shaft + shaft_clearance) / 2
    z_bottom = FLANGE_EDGE + 0.6
    z_top = z_bottom + belt_width + BELT_PLAY
    r_guide, r_flange = r_out + 0.6, r_out + 1.8
    r_hub = b + hub_wall
    r_upper = max(r_flange, r_hub + 0.5)
    z_hub = z_top + r_upper - r_guide + FLANGE_EDGE
    z_end = z_hub + hub_height

    def revolved(points):
        return cq.Workplane("XZ").polyline(points).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()

    # Lower flange; upper flange at 45 degrees (no supports) with the hub
    lower = revolved([(b + BORE_CHAMFER, 0), (r_flange - BASE_CHAMFER, 0), (r_flange, BASE_CHAMFER),
                    (r_flange, FLANGE_EDGE), (r_guide, z_bottom), (b, z_bottom), (b, BORE_CHAMFER)])
    upper = revolved([(b, z_top), (r_guide, z_top), (r_upper, z_top + r_upper - r_guide),
                     (r_upper, z_hub), (r_hub, z_hub), (r_hub, z_end),
                     (b + BORE_CHAMFER, z_end), (b, z_end - BORE_CHAMFER)])
    bore = cq.Wire.makeCircle(b, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    ring = cq.Solid.extrudeLinear(outline, [bore], cq.Vector(0, 0, z_top - z_bottom))
    ring = ring.translate(cq.Vector(0, 0, z_bottom))
    part = lower.fuse(ring, upper)

    # Two M3 set screws at 90 degrees, from the axis outward
    z = z_end - hub_height / 2
    for direction in (cq.Vector(1, 0, 0), cq.Vector(0, 1, 0)):
        part = part.cut(cq.Solid.makeCylinder(M3_TAP_DRILL / 2, r_hub + 1, cq.Vector(0, 0, z), direction))

    solids = part.Solids()
    if len(solids) != 1 or not solids[0].isValid():
        raise RuntimeError("the geometry did not produce a single valid solid")
    return solids[0]


def main():
    p = argparse.ArgumentParser(description="Generate GT2 pulleys as STEP files (dimensions in mm).")
    p.add_argument("--teeth", type=int, nargs="+", default=[20], help="number of teeth, 16 to 1000; one or more")
    p.add_argument("--shaft", type=float, nargs="+", default=[5.0], help="shaft diameter; one or more")
    p.add_argument("--belt-width", type=float, nargs="+", default=[6.0], help="belt width; one or more")
    p.add_argument("--hub-height", type=float, default=7.0, help="hub height")
    p.add_argument("--hub-wall", type=float, default=5.5, help="hub wall: thread length for the set screws")
    p.add_argument("--shaft-clearance", type=float, default=0.15, help="shaft clearance; 0 for machining")
    p.add_argument("--tooth-clearance", type=float, default=0.05, help="tooth clearance; 0 for machining")
    p.add_argument("--output-dir", type=Path, default=Path("."), help="where to save the STEP files")
    a = p.parse_args()
    a.output_dir.mkdir(parents=True, exist_ok=True)

    failures = 0
    for n, shaft, belt_width in itertools.product(a.teeth, a.shaft, a.belt_width):
        try:
            part = pulley(n, shaft, belt_width, a.hub_height, a.hub_wall, a.shaft_clearance, a.tooth_clearance)
        except (ValueError, RuntimeError) as error:
            print(f"NOT GENERATED  {n} teeth, shaft {shaft:g}, width {belt_width:g}: {error}")
            failures += 1
            continue
        path = a.output_dir / f"pulley-gt2-{n}t-shaft{shaft:g}-belt{belt_width:g}.step"
        part.exportStep(str(path))
        print(f"OK             {path}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
