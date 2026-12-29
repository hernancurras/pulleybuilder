#!/usr/bin/env python3
"""Polea GT2 (paso 2 mm) paramétrica -> STEP.

Instalar una sola vez:   pip install cadquery

Ejemplos:
  python polea_gt2.py                                   (20 dientes, eje 5, correa 6)
  python polea_gt2.py --dientes 100 --eje 12 --ancho 9
  python polea_gt2.py --dientes 20 40 60 --eje 5 8      (genera todas las combinaciones)
  python polea_gt2.py --holgura-eje 0 --holgura-diente 0   (para mecanizar)

Todas las medidas están en mm.
"""
import argparse
import itertools
import math
import sys
from pathlib import Path

# ---------------------------------------------------------------- Perfil GT2
PASO = 2.0            # distancia entre dientes
LINEA_PRIMITIVA = 0.254  # de la línea primitiva al diámetro exterior
PROFUNDIDAD = 0.75    # profundidad del hueco del diente
CENTRO_FLANCO = 0.4   # centro del arco del flanco, a cada lado del eje del hueco
RADIO_FLANCO = 1.0
RADIO_FONDO = 0.555
REDONDEO = 0.15       # redondeo de la punta del diente

# ---------------------------------------------------------------- Polea
PARED_MINIMA = 1.0    # material mínimo entre el agujero y el fondo de los dientes
BORDE = 1.0           # espesor recto de cada brida
JUEGO_CORREA = 1.0    # ancho extra entre bridas
ROSCA_M3 = 2.5        # agujero para roscar M3
BISEL_EJE = 0.4
BISEL_BASE = 0.3


def eje_maximo(dientes, holgura_eje=0.15, holgura_diente=0.05):
    """Mayor diámetro de eje que deja PARED_MINIMA bajo los dientes."""
    r_ext = dientes * PASO / math.pi / 2 - LINEA_PRIMITIVA
    return 2 * (r_ext - PROFUNDIDAD - holgura_diente - PARED_MINIMA) - holgura_eje


def validar(dientes, eje, ancho, cubo_alto, cubo_pared, holgura_eje, holgura_diente):
    if not 16 <= dientes <= 1000:
        raise ValueError("los dientes deben estar entre 16 y 1000")
    if eje <= 0 or ancho <= 0:
        raise ValueError("el eje y el ancho deben ser mayores que 0")
    if cubo_alto < 5 or cubo_pared < 4:
        raise ValueError("el cubo necesita al menos 5 mm de alto y 4 mm de pared para los prisioneros")
    if not 0 <= holgura_eje <= 0.4 or not 0 <= holgura_diente <= 0.15:
        raise ValueError("holgura del eje: 0 a 0.4 mm; holgura del diente: 0 a 0.15 mm")
    maximo = eje_maximo(dientes, holgura_eje, holgura_diente)
    if eje > maximo:
        raise ValueError(f"con {dientes} dientes el eje puede medir hasta {maximo:.2f} mm "
                         f"(pediste {eje:g}); achicá el eje o agregá dientes")


def contorno_dentado(cq, dientes, h):
    """Contorno cerrado de la corona: tres arcos por hueco y puntas redondeadas."""
    V = cq.Vector
    r = dientes * PASO / math.pi / 2 - LINEA_PRIMITIVA
    c, a, f = CENTRO_FLANCO, RADIO_FLANCO + h, REDONDEO
    salto = RADIO_FLANCO - RADIO_FONDO                # distancia entre centros de los arcos
    baja = math.sqrt(salto ** 2 - c ** 2)
    jx, jy = c / salto * a - c, r - baja / salto * a  # unión flanco-fondo
    # Centro del redondeo: tangente por dentro al exterior y por fuera al flanco
    d = math.hypot(r, c)
    s = ((r - f) ** 2 - (a + f) ** 2 + d ** 2) / (2 * d)
    t = math.sqrt((r - f) ** 2 - s ** 2)
    fx, fy = (t * r - s * c) / d, (s * r + t * c) / d
    tx, ty = fx * r / (r - f), fy * r / (r - f)               # redondeo-exterior
    kx, ky = -c + (fx + c) * a / (a + f), r + (fy - r) * a / (a + f)  # redondeo-flanco

    def medio(p, q, centro, radio):
        mx, my = (p[0] + q[0]) / 2 - centro[0], (p[1] + q[1]) / 2 - centro[1]
        k = radio / math.hypot(mx, my)
        return centro[0] + mx * k, centro[1] + my * k

    m_red = medio((tx, ty), (kx, ky), (fx, fy), f)
    m_fla = medio((kx, ky), (jx, jy), (-c, r), a)
    izq = lambda p: (-p[0], p[1])
    T, K, J = (tx, ty), (kx, ky), (jx, jy)
    fondo = (0, r - PROFUNDIDAD - h)
    arcos = [(T, m_red, K), (K, m_fla, J), (J, fondo, izq(J)),
             (izq(J), izq(m_fla), izq(K)), (izq(K), izq(m_red), izq(T))]

    paso_ang = 2 * math.pi / dientes
    medio_ang = paso_ang / 2

    def girar(p, ang):
        co, se = math.cos(ang), math.sin(ang)
        return V(p[0] * co - p[1] * se, p[0] * se + p[1] * co, 0)

    bordes = []
    for i in range(dientes):
        ang = i * paso_ang
        fin = girar(T, ang + paso_ang) if i < dientes - 1 else girar(T, 0)
        for p, m, q in arcos:
            bordes.append(cq.Edge.makeThreePointArc(girar(p, ang), girar(m, ang), girar(q, ang)))
        cresta = girar((0, r), ang + medio_ang)
        bordes.append(cq.Edge.makeThreePointArc(girar(izq(T), ang), cresta, fin))
    return cq.Wire.assembleEdges(bordes), r


def polea(dientes=20, eje=5.0, ancho=6.0, cubo_alto=7.0, cubo_pared=5.5,
          holgura_eje=0.15, holgura_diente=0.05):
    """Devuelve la polea como sólido de CadQuery."""
    validar(dientes, eje, ancho, cubo_alto, cubo_pared, holgura_eje, holgura_diente)
    import cadquery as cq

    contorno, r_ext = contorno_dentado(cq, dientes, holgura_diente)
    b = (eje + holgura_eje) / 2
    z_baja = BORDE + 0.6
    z_alta = z_baja + ancho + JUEGO_CORREA
    r_guia, r_brida = r_ext + 0.6, r_ext + 1.8
    r_cubo = b + cubo_pared
    r_alta = max(r_brida, r_cubo + 0.5)
    z_cubo = z_alta + r_alta - r_guia + BORDE
    z_fin = z_cubo + cubo_alto

    def girado(puntos):
        return cq.Workplane("XZ").polyline(puntos).close().revolve(360, (0, 0, 0), (0, 1, 0)).val()

    # Brida inferior; brida superior a 45 grados (sin soportes) con el cubo
    abajo = girado([(b + BISEL_EJE, 0), (r_brida - BISEL_BASE, 0), (r_brida, BISEL_BASE),
                    (r_brida, BORDE), (r_guia, z_baja), (b, z_baja), (b, BISEL_EJE)])
    arriba = girado([(b, z_alta), (r_guia, z_alta), (r_alta, z_alta + r_alta - r_guia),
                     (r_alta, z_cubo), (r_cubo, z_cubo), (r_cubo, z_fin),
                     (b + BISEL_EJE, z_fin), (b, z_fin - BISEL_EJE)])
    agujero = cq.Wire.makeCircle(b, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    corona = cq.Solid.extrudeLinear(contorno, [agujero], cq.Vector(0, 0, z_alta - z_baja))
    corona = corona.translate(cq.Vector(0, 0, z_baja))
    pieza = abajo.fuse(corona, arriba)

    # Dos prisioneros M3 a 90 grados, desde el eje hacia afuera
    z = z_fin - cubo_alto / 2
    for direccion in (cq.Vector(1, 0, 0), cq.Vector(0, 1, 0)):
        pieza = pieza.cut(cq.Solid.makeCylinder(ROSCA_M3 / 2, r_cubo + 1, cq.Vector(0, 0, z), direccion))

    solidos = pieza.Solids()
    if len(solidos) != 1 or not solidos[0].isValid():
        raise RuntimeError("la geometría no dio un único sólido válido")
    return solidos[0]


def main():
    p = argparse.ArgumentParser(description="Genera poleas GT2 en STEP (medidas en mm).")
    p.add_argument("--dientes", type=int, nargs="+", default=[20], help="16 a 1000; uno o varios")
    p.add_argument("--eje", type=float, nargs="+", default=[5.0], help="diámetro del eje; uno o varios")
    p.add_argument("--ancho", type=float, nargs="+", default=[6.0], help="ancho de la correa; uno o varios")
    p.add_argument("--cubo-alto", type=float, default=7.0)
    p.add_argument("--cubo-pared", type=float, default=5.5, help="largo de rosca de los prisioneros")
    p.add_argument("--holgura-eje", type=float, default=0.15, help="0 si se mecaniza")
    p.add_argument("--holgura-diente", type=float, default=0.05, help="0 si se mecaniza")
    p.add_argument("--carpeta", type=Path, default=Path("."), help="dónde guardar los STEP")
    a = p.parse_args()
    a.carpeta.mkdir(parents=True, exist_ok=True)

    fallas = 0
    for n, eje, ancho in itertools.product(a.dientes, a.eje, a.ancho):
        try:
            pieza = polea(n, eje, ancho, a.cubo_alto, a.cubo_pared, a.holgura_eje, a.holgura_diente)
        except (ValueError, RuntimeError) as error:
            print(f"NO GENERADA  {n} dientes, eje {eje:g}, ancho {ancho:g}: {error}")
            fallas += 1
            continue
        archivo = a.carpeta / f"polea-gt2-{n}d-eje{eje:g}-ancho{ancho:g}.step"
        pieza.exportStep(str(archivo))
        print(f"OK           {archivo}")
    return 1 if fallas else 0


if __name__ == "__main__":
    sys.exit(main())
