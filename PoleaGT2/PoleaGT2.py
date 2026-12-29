"""Parametric GT2 pulley for Autodesk Fusion.

Adds a pulley to the open design. Run it as many times as you need: each pulley is a
component with its own parameters, which start with its short name (p1_teeth, p2_teeth...).
To modify one, use Modify > Change Parameters:
  teeth, shaft_d (diameter), belt_width, hub_height, hub_wall,
  shaft_clearance and tooth_clearance.
Parameters with _c_ are formulas: do not edit them.
If wall_check is less than 1 mm, the shaft is too large for that tooth count.
"""
import math
import re
import traceback

import adsk.core
import adsk.fusion

# (name, expression, unit, comment). Fusion only accepts unitless sqrt,
# so the tooth is calculated without units and converted to mm at the end.
CALCULATED = [
    ("c_r", "teeth / PI - 0.254", "", "Outside radius, unitless"),
    ("c_h", "tooth_clearance / 1 mm", "", "Tooth clearance, unitless"),
    ("c_drop", "sqrt(0.445 * 0.445 - 0.4 * 0.4)", "", "GT2 profile"),
    ("c_d", "sqrt(c_r * c_r + 0.16)", "", "GT2 profile"),
    ("c_s", "((c_r - 0.15) * (c_r - 0.15) - (1.15 + c_h) * (1.15 + c_h) + c_d * c_d) / (2 * c_d)", "", "GT2 profile"),
    ("c_t", "sqrt((c_r - 0.15) * (c_r - 0.15) - c_s * c_s)", "", "GT2 profile"),
    ("c_fx", "(c_t * c_r - c_s * 0.4) / c_d", "", "GT2 profile"),
    ("c_fy", "(c_s * c_r + c_t * 0.4) / c_d", "", "GT2 profile"),
    ("c_tx", "c_fx * c_r / (c_r - 0.15) * 1 mm", "mm", "Tooth tip, x"),
    ("c_ty", "c_fy * c_r / (c_r - 0.15) * 1 mm", "mm", "Tooth tip, y"),
    ("c_kx", "((c_fx + 0.4) * (1 + c_h) / (1.15 + c_h) - 0.4) * 1 mm", "mm", "Flank start, x"),
    ("c_ky", "(c_r + (c_fy - c_r) * (1 + c_h) / (1.15 + c_h)) * 1 mm", "mm", "Flank start, y"),
    ("c_jx", "(0.4 / 0.445 * (1 + c_h) - 0.4) * 1 mm", "mm", "Flank end, x"),
    ("c_jy", "(c_r - c_drop / 0.445 * (1 + c_h)) * 1 mm", "mm", "Flank end, y"),
    ("c_ytop", "(c_r + 1) * 1 mm", "mm", "Top of the cut"),
    ("c_r_flank", "(1 + c_h) * 1 mm", "mm", "Flank radius"),
    ("c_r_root", "(0.555 + c_h) * 1 mm", "mm", "Root radius"),
    ("c_r_out", "c_r * 1 mm", "mm", "Radius over the teeth"),
    ("c_bore", "(shaft_d + shaft_clearance) / 2", "mm", "Bore radius"),
    ("c_r_guide", "c_r_out + 0.6 mm", "mm", "Guide radius of the flanges"),
    ("c_r_flange", "c_r_out + 1.8 mm", "mm", "Lower flange radius"),
    ("c_r_hub", "c_bore + hub_wall", "mm", "Hub radius"),
    ("c_r_upper", "max(c_r_flange; c_r_hub + 0.5 mm)", "mm", "Upper flange radius"),
    ("c_z_bottom", "1.6 mm", "mm", "Start of the teeth"),
    ("c_z_top", "c_z_bottom + belt_width + 1 mm", "mm", "End of the teeth"),
    ("c_z_cone", "c_z_top + c_r_upper - c_r_guide", "mm", "End of the flange cone"),
    ("c_z_hub", "c_z_cone + 1 mm", "mm", "Start of the hub"),
    ("c_z_end", "c_z_hub + hub_height", "mm", "Total height"),
    ("wall_check", "c_r_out - 0.75 mm - tooth_clearance - c_bore", "mm",
     "Wall under the teeth: must be 1 mm or more"),
]


INPUTS = {
    "teeth": ("", "Number of teeth (16 to 1000)"),
    "shaft_d": ("mm", "Shaft diameter (maximum: 0.637 x teeth - 4.3)"),
    "belt_width": ("mm", "Belt width"),
    "hub_height": ("mm", "Hub height (5 mm or more)"),
    "hub_wall": ("mm", "Hub wall, M3 thread length (4 mm or more)"),
    "shaft_clearance": ("mm", "Shaft clearance (0 for machining)"),
    "tooth_clearance": ("mm", "Tooth clearance (0 for machining)"),
}
OWN_NAMES = set(INPUTS) | {name for name, _, _, _ in CALCULATED}

GAP = 5.0                 # mm left between a new pulley and what is already in the design
MAX_TEETH_CHECKED = 200   # above this, recalculating just to check takes too long


def calculate(inputs):
    """Evaluate CALCULATED in Python (in mm), so each sketch is drawn at its final size."""
    v = dict(inputs)
    for name, expr, _, _ in CALCULATED:
        v[name] = evaluate(expr, v)
    return v


def evaluate(expr, v):
    text = re.sub(r"(\d)\s*mm\b", r"\1", expr).replace(";", ",")
    return eval(text, {"__builtins__": {}}, {**v, "PI": math.pi, "sqrt": math.sqrt, "max": max})


def cm(x):
    return x / 10.0  # the Fusion API works in cm


def accepted(action):
    """False if Fusion rejects a constraint, which it does when it is already implied."""
    try:
        return action() is not None
    except RuntimeError:
        return False


def prefixed(prefix, expr):
    """Expression as Fusion needs it: this pulley's parameters with its short name in front."""
    return re.sub(r"[A-Za-z_]\w*", lambda m: f"{prefix}_{m[0]}" if m[0] in OWN_NAMES else m[0], expr)


class SketchBuilder:
    """Sketch whose points are dimensioned to the origin with expressions.

    Fusion aligns a new point by itself with existing ones that share a coordinate, and then
    rejects the dimension as over-constrained. So each point is created slightly off its
    place, and its dimensions move it there.
    """

    def __init__(self, comp, plane, name, v, prefix):
        self.sk = comp.sketches.add(plane)
        self.sk.name = name
        self.v = v
        self.prefix = prefix
        self.placed = []    # (sketch point, coords), to check them later

    def to_sketch(self, x, y, z):
        """Position in the sketch, relative to the pulley's origin wherever the pulley is."""
        g = self.sk.modelToSketchSpace(adsk.core.Point3D.create(cm(x), cm(y), cm(z)))
        o = self.sk.modelToSketchSpace(adsk.core.Point3D.create(0, 0, 0))
        return adsk.core.Point3D.create(g.x - o.x, g.y - o.y, 0)

    def target(self, coords, v):
        """Sketch position of coords for the parameter values in v."""
        return self.to_sketch(*[evaluate(c, v) if c else 0 for c in coords])

    def nudged(self, coords):
        """A place near the target that shares no coordinate with the points already there."""
        g = self.target(coords, self.v)
        taken = [p.geometry for p, _ in self.placed] + [self.sk.originPoint.geometry]
        for i in range(1, 200):
            k = cm(0.0137 * i)
            x, y = g.x + math.copysign(k, g.x), g.y + math.copysign(1.3 * k, g.y)
            if all(min(abs(x - t.x), abs(y - t.y)) > cm(0.005) for t in taken):
                break
        return adsk.core.Point3D.create(x, y, 0)

    def point(self, *coords):
        """coords: x, y, z as expressions; None = 0. Write negative ones as "-1 * name"."""
        p = self.sk.sketchPoints.add(self.nudged(coords))
        self.locate(p, coords)
        return p

    def locate(self, p, coords):
        origin, constraints = self.sk.originPoint, self.sk.geometricConstraints
        zero = self.to_sketch(0, 0, 0)
        by_direction = {}   # True: horizontal in the sketch, False: vertical
        for axis, expr in enumerate(coords):
            if expr is None:
                continue
            unit = [0, 0, 0]
            unit[axis] = 10
            u = self.to_sketch(*unit)
            dx, dy = abs(u.x - zero.x), abs(u.y - zero.y)
            if dx + dy > 1e-6:      # otherwise the axis is normal to the sketch
                by_direction[dx > dy] = expr
        for horizontal in (True, False):
            align = constraints.addVerticalPoints if horizontal else constraints.addHorizontalPoints
            expr = by_direction.get(horizontal)
            if expr is None:
                accepted(lambda: align(origin, p))
            elif not accepted(lambda: self.dimension(p, horizontal, expr)):
                # Already tied to another point: say it through one with the same coordinate
                for q, others in self.placed:
                    if expr in others and accepted(lambda: align(q, p)):
                        break
        self.placed.append((p, coords))

    def dimension(self, p, horizontal, expr):
        kinds = adsk.fusion.DimensionOrientations
        orientation = kinds.HorizontalDimensionOrientation if horizontal else kinds.VerticalDimensionOrientation
        g = p.geometry
        text = adsk.core.Point3D.create(g.x / 2 + 0.1, g.y / 2 + 0.1, 0)
        dimension = self.sk.sketchDimensions.addDistanceDimension(self.sk.originPoint, p, orientation, text)
        dimension.parameter.expression = prefixed(self.prefix, expr.replace("-1 * ", ""))
        return dimension

    def misplaced(self, v):
        """How many points are not where the parameter values in v put them."""
        count = 0
        for p, coords in self.placed:
            g, t = p.geometry, self.target(coords, v)
            count += math.hypot(g.x - t.x, g.y - t.y) > 1e-4
        return count

    def profile(self):
        if self.misplaced(self.v):
            raise RuntimeError(f'Sketch "{self.sk.name}": {self.misplaced(self.v)} points are out of place')
        if self.sk.profiles.count != 1:
            raise RuntimeError(f'Sketch "{self.sk.name}" has {self.sk.profiles.count} profiles instead of 1')
        return self.sk.profiles.item(0)

    def line(self, a, b):
        return self.sk.sketchCurves.sketchLines.addByTwoPoints(a, b)

    def arc(self, a, mid, b, expr):
        arc = self.sk.sketchCurves.sketchArcs.addByThreePoints(a, self.to_sketch(*mid), b)
        g = self.to_sketch(*mid)

        def add_radius():
            dimension = self.sk.sketchDimensions.addRadialDimension(
                arc, adsk.core.Point3D.create(g.x + 0.05, g.y + 0.05, 0))
            dimension.parameter.expression = prefixed(self.prefix, expr)
            return dimension
        accepted(add_radius)    # rejected if Fusion already made the arcs tangent, which fixes the radius
        return arc


def arc_mid(p, q, center, radius):
    mx, my = (p[0] + q[0]) / 2 - center[0], (p[1] + q[1]) / 2 - center[1]
    k = radius / math.hypot(mx, my)
    return center[0] + mx * k, center[1] + my * k


def body_profile(comp, v, prefix):
    """Half section of the pulley, on the XZ plane."""
    vertices = [
        ("c_bore + 0.4 mm", None),
        ("c_r_flange - 0.3 mm", None),
        ("c_r_flange", "0.3 mm"),
        ("c_r_flange", "1 mm"),
        ("c_r_guide", "c_z_bottom"),
        ("c_r_out", "c_z_bottom"),
        ("c_r_out", "c_z_top"),
        ("c_r_guide", "c_z_top"),
        ("c_r_upper", "c_z_cone"),
        ("c_r_upper", "c_z_hub"),
        ("c_r_hub", "c_z_hub"),
        ("c_r_hub", "c_z_end"),
        ("c_bore + 0.4 mm", "c_z_end"),
        ("c_bore", "c_z_end - 0.4 mm"),
        ("c_bore", "0.4 mm"),
    ]
    c = SketchBuilder(comp, comp.xZConstructionPlane, "Half section", v, prefix)
    points = [c.point(r, None, z) for r, z in vertices]
    for i, p in enumerate(points):
        c.line(p, points[(i + 1) % len(points)])
    return c


def groove_profile(comp, plane, v, prefix):
    """One GT2 groove: three arcs and the two rounded tips."""
    c = SketchBuilder(comp, plane, "GT2 groove", v, prefix)
    z = v["c_z_bottom"]
    r, h = v["c_r"], v["c_h"]

    def pair(nx, ny):
        return c.point(nx, ny, "c_z_bottom"), c.point("-1 * " + nx, ny, "c_z_bottom"), (v[nx], v[ny])

    top_right, top_left, _ = pair("c_tx", "c_ytop")
    t_right, t_left, t = pair("c_tx", "c_ty")
    k_right, k_left, k = pair("c_kx", "c_ky")
    j_right, j_left, j = pair("c_jx", "c_jy")
    m_round = arc_mid(t, k, (v["c_fx"], v["c_fy"]), 0.15)
    m_flank = arc_mid(k, j, (-0.4, r), 1 + h)

    c.line(top_right, t_right)
    c.arc(t_right, (m_round[0], m_round[1], z), k_right, "0.15 mm")
    c.arc(k_right, (m_flank[0], m_flank[1], z), j_right, "c_r_flank")
    c.arc(j_right, (0, r - 0.75 - h, z), j_left, "c_r_root")
    c.arc(j_left, (-m_flank[0], m_flank[1], z), k_left, "c_r_flank")
    c.arc(k_left, (-m_round[0], m_round[1], z), t_left, "0.15 mm")
    c.line(t_left, top_left)
    c.line(top_left, top_right)
    return c


def cut(comp, profile, distance, body, name):
    """distance: a ValueInput."""
    extrudes = comp.features.extrudeFeatures
    feature_input = extrudes.createInput(profile, adsk.fusion.FeatureOperations.CutFeatureOperation)
    feature_input.setDistanceExtent(False, distance)
    feature_input.participantBodies = [body]
    cut_feature = extrudes.add(feature_input)
    cut_feature.name = name
    return cut_feature


def open_design(app):
    """The open design, or a new one if there is none."""
    design = adsk.fusion.Design.cast(app.activeProduct)
    if not design:
        app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
        design = adsk.fusion.Design.cast(app.activeProduct)
        design.designType = adsk.fusion.DesignTypes.ParametricDesignType
    if design.designType != adsk.fusion.DesignTypes.ParametricDesignType:
        raise ValueError("The open design does not capture its history, so it cannot have parameters.\n"
                         "Right-click the design's name > Capture Design History, or open a new design.")
    return design


def free_prefix(design):
    """p1, p2... whichever is not in use yet."""
    parameters = design.userParameters
    names = [parameters.item(i).name for i in range(parameters.count)]
    k = 1
    while any(name.startswith(f"p{k}_") for name in names):
        k += 1
    return f"p{k}"


def free_x(root, radius):
    """Where to center a new pulley (mm) so that it is beside what is already in the design."""
    edges = []
    for items in (root.occurrences, root.bRepBodies):
        for i in range(items.count):
            box = items.item(i).boundingBox
            if box and box.maxPoint.x >= box.minPoint.x:
                edges.append(box.maxPoint.x * 10)
    return max(edges) + GAP + radius if edges else 0.0


def capture_position(design):
    if design.snapshots.hasPendingSnapshot:
        design.snapshots.add()


def create_pulley(app, inputs):
    """Add a pulley to the open design. Returns (prefix, is it a component, problems)."""
    design = open_design(app)
    root = design.rootComponent
    prefix = free_prefix(design)
    v = calculate(inputs)
    capture_position(design)    # keep anything the user moved by hand where it is
    x = free_x(root, max(v["c_r_flange"], v["c_r_upper"]))
    move = adsk.core.Matrix3D.create()
    move.translation = adsk.core.Vector3D.create(cm(x), 0, 0)
    try:
        occurrence = root.occurrences.addNewComponent(move)
        comp = occurrence.component
        comp.name = f"Pulley {prefix}"
    except RuntimeError:        # Part designs hold a single component: add it as another body
        occurrence, comp = None, root
    counts = (comp.features.count, comp.sketches.count, comp.constructionPlanes.count)
    try:
        body, sketches = build(design, comp, prefix, inputs, v)
        problems = check(design, comp, counts[0], sketches, inputs, prefix)
        if occurrence is None and x:
            bodies = adsk.core.ObjectCollection.create()
            bodies.add(body)
            feature_input = comp.features.moveFeatures.createInput2(bodies)
            feature_input.defineAsFreeMove(move)
            comp.features.moveFeatures.add(feature_input)
    except Exception:
        undo(design, occurrence, comp, counts, prefix)
        raise
    capture_position(design)
    app.activeViewport.fit()
    return prefix, occurrence is not None, problems


def undo(design, occurrence, comp, counts, prefix):
    """Leave nothing of a failed pulley in the design."""
    leftovers = []
    if occurrence:
        leftovers.append(occurrence)
    else:
        for items, count in zip((comp.features, comp.sketches, comp.constructionPlanes), counts):
            leftovers += [items.item(i) for i in range(count, items.count)][::-1]
    parameters = design.userParameters
    leftovers += [p for p in [parameters.item(i) for i in range(parameters.count)]
                  if p.name.startswith(prefix + "_")][::-1]
    for item in leftovers:
        accepted(item.deleteMe)


def build(design, comp, prefix, inputs, v):
    def text(expr):
        return adsk.core.ValueInput.createByString(prefixed(prefix, expr))

    for name, (unit, comment) in INPUTS.items():
        design.userParameters.add(f"{prefix}_{name}", text(f"{inputs[name]:g} {unit}".strip()), unit, comment)
    for name, expr, unit, comment in CALCULATED:
        design.userParameters.add(f"{prefix}_{name}", text(expr), unit, comment)

    # 1. Revolved body with flanges, hub, bore and chamfers
    section = body_profile(comp, v, prefix)
    sketches = [section]
    revolves = comp.features.revolveFeatures
    feature_input = revolves.createInput(section.profile(), comp.zConstructionAxis,
                                adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    feature_input.setAngleExtent(False, text("360 deg"))
    revolve = revolves.add(feature_input)
    revolve.name = "Pulley body"
    body = revolve.bodies.item(0)
    body.name = f"GT2 Pulley {inputs['teeth']}T"

    # 2. Two M3 set screws at 90 degrees, from the axis outward
    for plane, name in ((comp.yZConstructionPlane, "Set screw A"), (comp.xZConstructionPlane, "Set screw B")):
        c = SketchBuilder(comp, plane, name, v, prefix)
        center = (None, None, "c_z_end - hub_height / 2")
        circle = c.sk.sketchCurves.sketchCircles.addByCenterRadius(c.nudged(center), cm(1.25))
        c.locate(circle.centerSketchPoint, center)
        sketches.append(c)
        g = circle.centerSketchPoint.geometry
        dimension = c.sk.sketchDimensions.addDiameterDimension(
            circle, adsk.core.Point3D.create(g.x + 0.2, g.y + 0.2, 0))
        dimension.parameter.expression = "2.5 mm"
        cut(comp, c.profile(), text("c_r_hub + 1 mm"), body, name)

    # 3. One tooth groove between the flanges, repeated by the number of teeth
    planes = comp.constructionPlanes
    feature_input = planes.createInput()
    feature_input.setByOffset(comp.xYConstructionPlane, text("c_z_bottom"))
    plane = planes.add(feature_input)
    plane.name = "Start of the teeth"
    groove = groove_profile(comp, plane, v, prefix)
    sketches.append(groove)
    cut_feature = cut(comp, groove.profile(), text("c_z_top - c_z_bottom"), body, "GT2 groove")

    items_to_repeat = adsk.core.ObjectCollection.create()
    items_to_repeat.add(cut_feature)
    patterns = comp.features.circularPatternFeatures
    feature_input = patterns.createInput(items_to_repeat, comp.zConstructionAxis)
    feature_input.quantity = text("teeth")
    feature_input.totalAngle = text("360 deg")
    feature_input.isSymmetric = False
    feature_input.patternComputeOption = adsk.fusion.PatternComputeOptions.IdenticalPatternCompute
    patterns.add(feature_input).name = "Teeth"
    return body, sketches


def check(design, comp, first_feature, sketches, inputs, prefix):
    """Change the sizes for a moment and return whatever did not follow them (None = not checked)."""
    if inputs["teeth"] > MAX_TEETH_CHECKED:
        return None
    changed = dict(inputs, teeth=inputs["teeth"] + 4, shaft_d=inputs["shaft_d"] + 2,
                   belt_width=inputs["belt_width"] + 1, hub_height=inputs["hub_height"] + 1)
    names = [n for n in inputs if changed[n] != inputs[n]]

    def parameter(name):
        return design.userParameters.itemByName(f"{prefix}_{name}")

    before = {n: parameter(n).expression for n in names}
    problems = []
    try:
        for n in names:
            parameter(n).expression = f"{changed[n]:g}" + ("" if n == "teeth" else " mm")
        design.computeAll()
        v = calculate(changed)
        problems += [f'sketch "{c.sk.name}": {c.misplaced(v)} points' for c in sketches if c.misplaced(v)]
        features = comp.features
        for i in range(first_feature, features.count):
            if features.item(i).healthState == adsk.fusion.FeatureHealthStates.ErrorFeatureHealthState:
                problems.append(f'feature "{features.item(i).name}"')
    finally:
        for n, expr in before.items():
            parameter(n).expression = expr
        design.computeAll()
    return problems


def ask_sizes(ui):
    value = "20; 5; 6"
    while True:
        value, cancelled = ui.inputBox(
            "Teeth; shaft diameter (mm); belt width (mm)", "GT2 pulley", value)
        if cancelled:
            return None
        try:
            fields = [float(x.strip().replace(",", ".")) for x in value.split(";")]
            teeth, shaft, belt_width = fields
        except ValueError:
            ui.messageBox("Enter three numbers separated by semicolons, for example: 20; 5; 6")
            continue
        if teeth != int(teeth) or not 16 <= teeth <= 1000 or shaft <= 0 or belt_width <= 0:
            ui.messageBox("Teeth must be a whole number from 16 to 1000, and shaft and width must be greater than 0.")
            continue
        inputs = {"teeth": int(teeth), "shaft_d": shaft, "belt_width": belt_width, "hub_height": 7.0,
                    "hub_wall": 5.5, "shaft_clearance": 0.15, "tooth_clearance": 0.05}
        shortfall = 1 - calculate(inputs)["wall_check"]
        if shortfall > 1e-9:
            ui.messageBox(f"With {int(teeth)} teeth the shaft can be up to {shaft - 2 * shortfall:.2f} mm.")
            continue
        return inputs


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        inputs = ask_sizes(ui)
        if inputs:
            prefix, is_component, problems = create_pulley(app, inputs)
            message = (f"Pulley {prefix} added. To change it: Modify > Change Parameters, "
                       f"the ones that start with {prefix}_.\n"
                       f"Make sure {prefix}_wall_check is 1 mm or more.\n"
                       "To add another pulley, run the script again with this design open.\n\n")
            if not is_component:
                message += ("This is a Part design, so the pulley was added as a body, without joints. "
                            "Use a hybrid or assembly design if you want to position it with joints.\n\n")
            if problems is None:
                message += "Not checked: whether the model follows parameter changes (too many teeth)."
            elif problems:
                message += ("WARNING: these did not follow a change of sizes:\n- " + "\n- ".join(problems) +
                            "\nThe pulley is right at its current sizes, but check it if you change them.")
            else:
                message += "Checked: the model follows changes of teeth, shaft, belt width and hub height."
            ui.messageBox(message)
    except ValueError as error:
        ui.messageBox(str(error))
    except Exception:
        if ui:
            ui.messageBox("Could not create the pulley:\n" + traceback.format_exc())
