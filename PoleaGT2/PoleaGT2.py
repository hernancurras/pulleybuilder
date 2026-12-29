"""Parametric GT2 pulley for Autodesk Fusion.

Creates a new design. To modify it, use Modify > Change Parameters:
  teeth, shaft_d (diameter), belt_width, hub_height, hub_wall,
  shaft_clearance and tooth_clearance.
Parameters starting with c_ are formulas: do not edit them.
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


class SketchBuilder:
    """Sketch whose points are dimensioned to the origin with expressions."""

    def __init__(self, comp, plane, name, v):
        self.sk = comp.sketches.add(plane)
        self.sk.name = name
        self.v = v

    def to_sketch(self, x, y, z):
        return self.sk.modelToSketchSpace(adsk.core.Point3D.create(cm(x), cm(y), cm(z)))

    def point(self, model, exprs):
        """model: (x, y, z) in mm. exprs: the dimension that places it on each axis (None = 0)."""
        p = self.sk.sketchPoints.add(self.to_sketch(*model))
        self.locate(p, exprs)
        return p

    def locate(self, p, exprs):
        origin, sk = self.sk.originPoint, self.sk
        zero = self.to_sketch(0, 0, 0)
        fixed = set()
        for axis, expr in enumerate(exprs):
            if expr is None:
                continue
            unit = [0, 0, 0]
            unit[axis] = 10
            u = self.to_sketch(*unit)
            horizontal = abs(u.x - zero.x) > abs(u.y - zero.y)
            fixed.add(horizontal)
            kinds = adsk.fusion.DimensionOrientations
            orientation = kinds.HorizontalDimensionOrientation if horizontal else kinds.VerticalDimensionOrientation
            g = p.geometry
            text = adsk.core.Point3D.create(g.x / 2 + 0.1, g.y / 2 + 0.1, 0)
            dimension = sk.sketchDimensions.addDistanceDimension(origin, p, orientation, text)
            dimension.parameter.expression = expr
        if True not in fixed:      # no horizontal dimension: vertically aligned with the origin
            sk.geometricConstraints.addVerticalPoints(origin, p)
        if False not in fixed:     # no vertical dimension: horizontally aligned with the origin
            sk.geometricConstraints.addHorizontalPoints(origin, p)

    def line(self, a, b):
        return self.sk.sketchCurves.sketchLines.addByTwoPoints(a, b)

    def arc(self, a, mid, b, expr):
        arc = self.sk.sketchCurves.sketchArcs.addByThreePoints(a, self.to_sketch(*mid), b)
        g = self.to_sketch(*mid)
        dimension = self.sk.sketchDimensions.addRadialDimension(
            arc, adsk.core.Point3D.create(g.x + 0.05, g.y + 0.05, 0))
        dimension.parameter.expression = expr
        return arc


def arc_mid(p, q, center, radius):
    mx, my = (p[0] + q[0]) / 2 - center[0], (p[1] + q[1]) / 2 - center[1]
    k = radius / math.hypot(mx, my)
    return center[0] + mx * k, center[1] + my * k


def body_profile(comp, v):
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
    c = SketchBuilder(comp, comp.xZConstructionPlane, "Half section", v)
    points = [c.point((evaluate(r, v), 0, evaluate(z, v) if z else 0), (r, None, z)) for r, z in vertices]
    for i, p in enumerate(points):
        c.line(p, points[(i + 1) % len(points)])
    return c.sk


def groove_profile(comp, plane, v):
    """One GT2 groove: three arcs and the two rounded tips."""
    c = SketchBuilder(comp, plane, "GT2 groove", v)
    z = v["c_z_bottom"]
    r, h = v["c_r"], v["c_h"]

    def pair(nx, ny):
        x, y = v[nx], v[ny]
        return (c.point((x, y, z), (nx, ny, None)), c.point((-x, y, z), (nx, ny, None)), (x, y))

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
    return c.sk


def cut(comp, profile, distance, body, name):
    extrudes = comp.features.extrudeFeatures
    feature_input = extrudes.createInput(profile, adsk.fusion.FeatureOperations.CutFeatureOperation)
    feature_input.setDistanceExtent(False, adsk.core.ValueInput.createByString(distance))
    feature_input.participantBodies = [body]
    cut_feature = extrudes.add(feature_input)
    cut_feature.name = name
    return cut_feature


def create_pulley(app, inputs):
    v = calculate(inputs)
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    design = adsk.fusion.Design.cast(app.activeProduct)
    design.designType = adsk.fusion.DesignTypes.ParametricDesignType
    comp = design.rootComponent
    text = adsk.core.ValueInput.createByString

    comments = {
        "teeth": ("", "Number of teeth (16 to 1000)"),
        "shaft_d": ("mm", "Shaft diameter (maximum: 0.637 x teeth - 4.3)"),
        "belt_width": ("mm", "Belt width"),
        "hub_height": ("mm", "Hub height (5 mm or more)"),
        "hub_wall": ("mm", "Hub wall, M3 thread length (4 mm or more)"),
        "shaft_clearance": ("mm", "Shaft clearance (0 for machining)"),
        "tooth_clearance": ("mm", "Tooth clearance (0 for machining)"),
    }
    for name, (unit, comment) in comments.items():
        design.userParameters.add(name, text(f"{inputs[name]:g} {unit}".strip()), unit, comment)
    for name, expr, unit, comment in CALCULATED:
        design.userParameters.add(name, text(expr), unit, comment)

    # 1. Revolved body with flanges, hub, bore and chamfers
    section = body_profile(comp, v)
    revolves = comp.features.revolveFeatures
    feature_input = revolves.createInput(section.profiles.item(0), comp.zConstructionAxis,
                                adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    feature_input.setAngleExtent(False, text("360 deg"))
    revolve = revolves.add(feature_input)
    revolve.name = "Pulley body"
    body = revolve.bodies.item(0)
    body.name = "GT2 pulley"

    # 2. Two M3 set screws at 90 degrees, from the axis outward
    for plane, name in ((comp.yZConstructionPlane, "Set screw A"), (comp.xZConstructionPlane, "Set screw B")):
        c = SketchBuilder(comp, plane, name, v)
        z = v["c_z_end"] - v["hub_height"] / 2
        circle = c.sk.sketchCurves.sketchCircles.addByCenterRadius(c.to_sketch(0, 0, z), cm(1.25))
        c.locate(circle.centerSketchPoint, (None, None, "c_z_end - hub_height / 2"))
        g = circle.centerSketchPoint.geometry
        dimension = c.sk.sketchDimensions.addDiameterDimension(
            circle, adsk.core.Point3D.create(g.x + 0.2, g.y + 0.2, 0))
        dimension.parameter.expression = "2.5 mm"
        cut(comp, c.sk.profiles.item(0), "c_r_hub + 1 mm", body, name)

    # 3. One tooth groove between the flanges, repeated by the number of teeth
    planes = comp.constructionPlanes
    feature_input = planes.createInput()
    feature_input.setByOffset(comp.xYConstructionPlane, text("c_z_bottom"))
    plane = planes.add(feature_input)
    plane.name = "Start of the teeth"
    groove = groove_profile(comp, plane, v)
    cut_feature = cut(comp, groove.profiles.item(0), "c_z_top - c_z_bottom", body, "GT2 groove")

    items_to_repeat = adsk.core.ObjectCollection.create()
    items_to_repeat.add(cut_feature)
    patterns = comp.features.circularPatternFeatures
    feature_input = patterns.createInput(items_to_repeat, comp.zConstructionAxis)
    feature_input.quantity = text("teeth")
    feature_input.totalAngle = text("360 deg")
    feature_input.isSymmetric = False
    feature_input.patternComputeOption = adsk.fusion.PatternComputeOptions.IdenticalPatternCompute
    patterns.add(feature_input).name = "Teeth"
    app.activeViewport.fit()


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
            create_pulley(app, inputs)
            ui.messageBox("Pulley created. To change it: Modify > Change Parameters.\n"
                          "Make sure wall_check is 1 mm or more.")
    except Exception:
        if ui:
            ui.messageBox("Could not create the pulley:\n" + traceback.format_exc())
