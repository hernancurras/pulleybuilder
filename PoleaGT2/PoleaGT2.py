"""Polea GT2 paramétrica para Autodesk Fusion.

Crea un diseño nuevo. Después se modifica con Modificar > Cambiar parámetros:
dientes, eje_d, ancho_correa, cubo_h, pared_cubo, holgura_eje y holgura_diente.
Los parámetros que empiezan con c_ son fórmulas: no los edites.
Si control_pared es menor que 1 mm, el eje es demasiado grande para esos dientes.
"""
import math
import re
import traceback

import adsk.core
import adsk.fusion

# (nombre, expresión, unidad, comentario). Fusion solo admite sqrt sin unidades,
# así que las cuentas del diente se hacen sin unidades y al final se pasan a mm.
CALCULADOS = [
    ("c_r", "dientes / PI - 0.254", "", "Radio exterior, sin unidad"),
    ("c_h", "holgura_diente / 1 mm", "", "Holgura del diente, sin unidad"),
    ("c_baja", "sqrt(0.445 * 0.445 - 0.4 * 0.4)", "", "Perfil GT2"),
    ("c_d", "sqrt(c_r * c_r + 0.16)", "", "Perfil GT2"),
    ("c_s", "((c_r - 0.15) * (c_r - 0.15) - (1.15 + c_h) * (1.15 + c_h) + c_d * c_d) / (2 * c_d)", "", "Perfil GT2"),
    ("c_t", "sqrt((c_r - 0.15) * (c_r - 0.15) - c_s * c_s)", "", "Perfil GT2"),
    ("c_fx", "(c_t * c_r - c_s * 0.4) / c_d", "", "Perfil GT2"),
    ("c_fy", "(c_s * c_r + c_t * 0.4) / c_d", "", "Perfil GT2"),
    ("c_tx", "c_fx * c_r / (c_r - 0.15) * 1 mm", "mm", "Punta del diente, x"),
    ("c_ty", "c_fy * c_r / (c_r - 0.15) * 1 mm", "mm", "Punta del diente, y"),
    ("c_kx", "((c_fx + 0.4) * (1 + c_h) / (1.15 + c_h) - 0.4) * 1 mm", "mm", "Inicio del flanco, x"),
    ("c_ky", "(c_r + (c_fy - c_r) * (1 + c_h) / (1.15 + c_h)) * 1 mm", "mm", "Inicio del flanco, y"),
    ("c_jx", "(0.4 / 0.445 * (1 + c_h) - 0.4) * 1 mm", "mm", "Fin del flanco, x"),
    ("c_jy", "(c_r - c_baja / 0.445 * (1 + c_h)) * 1 mm", "mm", "Fin del flanco, y"),
    ("c_ytop", "(c_r + 1) * 1 mm", "mm", "Tope del corte"),
    ("c_rflanco", "(1 + c_h) * 1 mm", "mm", "Radio del flanco"),
    ("c_rfondo", "(0.555 + c_h) * 1 mm", "mm", "Radio del fondo"),
    ("c_r_ext", "c_r * 1 mm", "mm", "Radio sobre los dientes"),
    ("c_agujero", "(eje_d + holgura_eje) / 2", "mm", "Radio del agujero"),
    ("c_r_guia", "c_r_ext + 0.6 mm", "mm", "Radio de guía de las bridas"),
    ("c_r_brida", "c_r_ext + 1.8 mm", "mm", "Radio de la brida inferior"),
    ("c_r_cubo", "c_agujero + pared_cubo", "mm", "Radio del cubo"),
    ("c_r_alta", "max(c_r_brida; c_r_cubo + 0.5 mm)", "mm", "Radio de la brida superior"),
    ("c_z_baja", "1.6 mm", "mm", "Inicio de los dientes"),
    ("c_z_alta", "c_z_baja + ancho_correa + 1 mm", "mm", "Fin de los dientes"),
    ("c_z_cono", "c_z_alta + c_r_alta - c_r_guia", "mm", "Fin del cono de la brida"),
    ("c_z_cubo", "c_z_cono + 1 mm", "mm", "Inicio del cubo"),
    ("c_z_fin", "c_z_cubo + cubo_h", "mm", "Altura total"),
    ("control_pared", "c_r_ext - 0.75 mm - holgura_diente - c_agujero", "mm",
     "Pared bajo los dientes: debe ser 1 mm o más"),
]


def calcular(entradas):
    """Evalúa CALCULADOS en Python (en mm), para dibujar cada croquis ya en su medida."""
    v = dict(entradas)
    for nombre, expresion, _, _ in CALCULADOS:
        v[nombre] = evaluar(expresion, v)
    return v


def evaluar(expresion, v):
    texto = re.sub(r"(\d)\s*mm\b", r"\1", expresion).replace(";", ",")
    return eval(texto, {"__builtins__": {}}, {**v, "PI": math.pi, "sqrt": math.sqrt, "max": max})


def cm(x):
    return x / 10.0  # la API de Fusion trabaja en cm


class Croquis:
    """Croquis cuyos puntos quedan acotados al origen con expresiones."""

    def __init__(self, comp, plano, nombre, v):
        self.sk = comp.sketches.add(plano)
        self.sk.name = nombre
        self.v = v

    def espacio(self, x, y, z):
        return self.sk.modelToSketchSpace(adsk.core.Point3D.create(cm(x), cm(y), cm(z)))

    def punto(self, modelo, expresiones):
        """modelo: (x, y, z) en mm. expresiones: por eje, la cota que lo ubica (None = 0)."""
        p = self.sk.sketchPoints.add(self.espacio(*modelo))
        self.ubicar(p, expresiones)
        return p

    def ubicar(self, p, expresiones):
        origen, sk = self.sk.originPoint, self.sk
        cero = self.espacio(0, 0, 0)
        fijos = set()
        for eje, expresion in enumerate(expresiones):
            if expresion is None:
                continue
            unidad = [0, 0, 0]
            unidad[eje] = 10
            u = self.espacio(*unidad)
            horizontal = abs(u.x - cero.x) > abs(u.y - cero.y)
            fijos.add(horizontal)
            tipo = adsk.fusion.DimensionOrientations
            orientacion = tipo.HorizontalDimensionOrientation if horizontal else tipo.VerticalDimensionOrientation
            g = p.geometry
            texto = adsk.core.Point3D.create(g.x / 2 + 0.1, g.y / 2 + 0.1, 0)
            cota = sk.sketchDimensions.addDistanceDimension(origen, p, orientacion, texto)
            cota.parameter.expression = expresion
        if True not in fijos:      # sin cota horizontal: alineado en vertical con el origen
            sk.geometricConstraints.addVerticalPoints(origen, p)
        if False not in fijos:     # sin cota vertical: alineado en horizontal con el origen
            sk.geometricConstraints.addHorizontalPoints(origen, p)

    def linea(self, a, b):
        return self.sk.sketchCurves.sketchLines.addByTwoPoints(a, b)

    def arco(self, a, medio, b, expresion):
        arco = self.sk.sketchCurves.sketchArcs.addByThreePoints(a, self.espacio(*medio), b)
        g = self.espacio(*medio)
        cota = self.sk.sketchDimensions.addRadialDimension(
            arco, adsk.core.Point3D.create(g.x + 0.05, g.y + 0.05, 0))
        cota.parameter.expression = expresion
        return arco


def punto_medio(p, q, centro, radio):
    mx, my = (p[0] + q[0]) / 2 - centro[0], (p[1] + q[1]) / 2 - centro[1]
    k = radio / math.hypot(mx, my)
    return centro[0] + mx * k, centro[1] + my * k


def perfil_cuerpo(comp, v):
    """Media sección de la polea, en el plano XZ."""
    vertices = [
        ("c_agujero + 0.4 mm", None),
        ("c_r_brida - 0.3 mm", None),
        ("c_r_brida", "0.3 mm"),
        ("c_r_brida", "1 mm"),
        ("c_r_guia", "c_z_baja"),
        ("c_r_ext", "c_z_baja"),
        ("c_r_ext", "c_z_alta"),
        ("c_r_guia", "c_z_alta"),
        ("c_r_alta", "c_z_cono"),
        ("c_r_alta", "c_z_cubo"),
        ("c_r_cubo", "c_z_cubo"),
        ("c_r_cubo", "c_z_fin"),
        ("c_agujero + 0.4 mm", "c_z_fin"),
        ("c_agujero", "c_z_fin - 0.4 mm"),
        ("c_agujero", "0.4 mm"),
    ]
    c = Croquis(comp, comp.xZConstructionPlane, "Media seccion", v)
    puntos = [c.punto((evaluar(r, v), 0, evaluar(z, v) if z else 0), (r, None, z)) for r, z in vertices]
    for i, p in enumerate(puntos):
        c.linea(p, puntos[(i + 1) % len(puntos)])
    return c.sk


def perfil_hueco(comp, plano, v):
    """Un hueco GT2: tres arcos y las dos puntas redondeadas."""
    c = Croquis(comp, plano, "Hueco GT2", v)
    z = v["c_z_baja"]
    r, h = v["c_r"], v["c_h"]

    def par(nx, ny):
        x, y = v[nx], v[ny]
        return (c.punto((x, y, z), (nx, ny, None)), c.punto((-x, y, z), (nx, ny, None)), (x, y))

    top_d, top_i, _ = par("c_tx", "c_ytop")
    t_d, t_i, t = par("c_tx", "c_ty")
    k_d, k_i, k = par("c_kx", "c_ky")
    j_d, j_i, j = par("c_jx", "c_jy")
    m_red = punto_medio(t, k, (v["c_fx"], v["c_fy"]), 0.15)
    m_fla = punto_medio(k, j, (-0.4, r), 1 + h)

    c.linea(top_d, t_d)
    c.arco(t_d, (m_red[0], m_red[1], z), k_d, "0.15 mm")
    c.arco(k_d, (m_fla[0], m_fla[1], z), j_d, "c_rflanco")
    c.arco(j_d, (0, r - 0.75 - h, z), j_i, "c_rfondo")
    c.arco(j_i, (-m_fla[0], m_fla[1], z), k_i, "c_rflanco")
    c.arco(k_i, (-m_red[0], m_red[1], z), t_i, "0.15 mm")
    c.linea(t_i, top_i)
    c.linea(top_i, top_d)
    return c.sk


def cortar(comp, perfil, distancia, cuerpo, nombre):
    extrusiones = comp.features.extrudeFeatures
    entrada = extrusiones.createInput(perfil, adsk.fusion.FeatureOperations.CutFeatureOperation)
    entrada.setDistanceExtent(False, adsk.core.ValueInput.createByString(distancia))
    entrada.participantBodies = [cuerpo]
    corte = extrusiones.add(entrada)
    corte.name = nombre
    return corte


def crear(app, entradas):
    v = calcular(entradas)
    app.documents.add(adsk.core.DocumentTypes.FusionDesignDocumentType)
    diseno = adsk.fusion.Design.cast(app.activeProduct)
    diseno.designType = adsk.fusion.DesignTypes.ParametricDesignType
    comp = diseno.rootComponent
    texto = adsk.core.ValueInput.createByString

    comentarios = {
        "dientes": ("", "Número de dientes (16 a 1000)"),
        "eje_d": ("mm", "Diámetro del eje (máximo: 0.637 x dientes - 4.3)"),
        "ancho_correa": ("mm", "Ancho de la correa"),
        "cubo_h": ("mm", "Altura del cubo (5 mm o más)"),
        "pared_cubo": ("mm", "Pared del cubo, largo de rosca M3 (4 mm o más)"),
        "holgura_eje": ("mm", "Holgura del eje (0 si se mecaniza)"),
        "holgura_diente": ("mm", "Holgura del diente (0 si se mecaniza)"),
    }
    for nombre, (unidad, comentario) in comentarios.items():
        diseno.userParameters.add(nombre, texto(f"{entradas[nombre]:g} {unidad}".strip()), unidad, comentario)
    for nombre, expresion, unidad, comentario in CALCULADOS:
        diseno.userParameters.add(nombre, texto(expresion), unidad, comentario)

    # 1. Cuerpo de revolución con bridas, cubo, agujero y biseles
    seccion = perfil_cuerpo(comp, v)
    giros = comp.features.revolveFeatures
    entrada = giros.createInput(seccion.profiles.item(0), comp.zConstructionAxis,
                                adsk.fusion.FeatureOperations.NewBodyFeatureOperation)
    entrada.setAngleExtent(False, texto("360 deg"))
    giro = giros.add(entrada)
    giro.name = "Cuerpo de la polea"
    cuerpo = giro.bodies.item(0)
    cuerpo.name = "Polea GT2"

    # 2. Dos prisioneros M3 a 90 grados, desde el eje hacia afuera
    for plano, nombre in ((comp.yZConstructionPlane, "Prisionero A"), (comp.xZConstructionPlane, "Prisionero B")):
        c = Croquis(comp, plano, nombre, v)
        z = v["c_z_fin"] - v["cubo_h"] / 2
        circulo = c.sk.sketchCurves.sketchCircles.addByCenterRadius(c.espacio(0, 0, z), cm(1.25))
        c.ubicar(circulo.centerSketchPoint, (None, None, "c_z_fin - cubo_h / 2"))
        g = circulo.centerSketchPoint.geometry
        cota = c.sk.sketchDimensions.addDiameterDimension(
            circulo, adsk.core.Point3D.create(g.x + 0.2, g.y + 0.2, 0))
        cota.parameter.expression = "2.5 mm"
        cortar(comp, c.sk.profiles.item(0), "c_r_cubo + 1 mm", cuerpo, nombre)

    # 3. Un hueco de diente entre las bridas, repetido según el número de dientes
    planos = comp.constructionPlanes
    entrada = planos.createInput()
    entrada.setByOffset(comp.xYConstructionPlane, texto("c_z_baja"))
    plano = planos.add(entrada)
    plano.name = "Inicio de los dientes"
    hueco = perfil_hueco(comp, plano, v)
    corte = cortar(comp, hueco.profiles.item(0), "c_z_alta - c_z_baja", cuerpo, "Hueco GT2")

    elementos = adsk.core.ObjectCollection.create()
    elementos.add(corte)
    patrones = comp.features.circularPatternFeatures
    entrada = patrones.createInput(elementos, comp.zConstructionAxis)
    entrada.quantity = texto("dientes")
    entrada.totalAngle = texto("360 deg")
    entrada.isSymmetric = False
    entrada.patternComputeOption = adsk.fusion.PatternComputeOptions.IdenticalPatternCompute
    patrones.add(entrada).name = "Dientes"
    app.activeViewport.fit()


def pedir_medidas(ui):
    valor = "20; 5; 6"
    while True:
        valor, cancelado = ui.inputBox(
            "Dientes; diámetro del eje (mm); ancho de la correa (mm)", "Polea GT2", valor)
        if cancelado:
            return None
        try:
            partes = [float(x.strip().replace(",", ".")) for x in valor.split(";")]
            dientes, eje, ancho = partes
        except ValueError:
            ui.messageBox("Escribí tres números separados por punto y coma, por ejemplo: 20; 5; 6")
            continue
        if dientes != int(dientes) or not 16 <= dientes <= 1000 or eje <= 0 or ancho <= 0:
            ui.messageBox("Los dientes deben ser un entero de 16 a 1000, y el eje y el ancho, mayores que 0.")
            continue
        entradas = {"dientes": int(dientes), "eje_d": eje, "ancho_correa": ancho, "cubo_h": 7.0,
                    "pared_cubo": 5.5, "holgura_eje": 0.15, "holgura_diente": 0.05}
        falta = 1 - calcular(entradas)["control_pared"]
        if falta > 1e-9:
            ui.messageBox(f"Con {int(dientes)} dientes el eje puede medir hasta {eje - 2 * falta:.2f} mm.")
            continue
        return entradas


def run(context):
    ui = None
    try:
        app = adsk.core.Application.get()
        ui = app.userInterface
        entradas = pedir_medidas(ui)
        if entradas:
            crear(app, entradas)
            ui.messageBox("Polea creada. Para cambiarla: Modificar > Cambiar parámetros.\n"
                          "Revisá que control_pared sea de 1 mm o más.")
    except Exception:
        if ui:
            ui.messageBox("No se pudo crear la polea:\n" + traceback.format_exc())
