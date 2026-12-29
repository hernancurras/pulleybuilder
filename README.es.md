# Polea GT2 paramétrica

[English](README.md) | **Español**

Generador de poleas dentadas para correas GT2 de 2 mm de paso. Definís el número de dientes, el diámetro del eje y el ancho de la correa, y obtenés un modelo sólido listo para exportar a STEP.

![Cinco poleas GT2 en fila, de 16, 20, 36, 60 y 80 dientes](docs/images/pulley-sizes.png)

*16, 20, 36, 60 y 80 dientes, a la misma escala.*

Hay dos versiones con los mismos parámetros:

| Versión | Archivo | Para qué sirve |
|---|---|---|
| **Python (CadQuery)** | `polea_gt2.py` | Generar archivos STEP desde la terminal, de a uno o en lote |
| **Autodesk Fusion** | `PoleaGT2/` | Agregar una o más poleas editables a un diseño, cada una con sus parámetros de Fusion |

> La ayuda y los mensajes de los scripts están en inglés, igual que los nombres de las opciones y los parámetros.

## Ejemplos

| 20 dientes | 60 dientes |
|:---:|:---:|
| <img src="docs/images/pulley-20t.png" width="380" alt="Polea GT2 de 20 dientes con eje de 5 mm"> | <img src="docs/images/pulley-60t.png" width="380" alt="Polea GT2 de 60 dientes con eje de 8 mm"> |
| `--teeth 20 --shaft 5 --belt-width 6` | `--teeth 60 --shaft 8 --belt-width 6` |
| **Correa ancha** | **Eje grande** |
| <img src="docs/images/pulley-wide-belt.png" width="380" alt="Polea GT2 de 30 dientes para correa de 15 mm"> | <img src="docs/images/pulley-large-bore.png" width="380" alt="Polea GT2 de 60 dientes con eje de 30 mm; el cubo crece con el agujero"> |
| `--teeth 30 --shaft 8 --belt-width 15` | `--teeth 60 --shaft 30 --belt-width 9` |

## Medidas

![Corte de la polea con sus medidas y detalle del perfil del diente GT2](docs/images/pulley-dimensions.png)

En el dibujo: *shaft* = eje, *hub wall* = pared del cubo, *hub height* = altura del cubo, *belt width* = ancho de la correa, *pitch* = paso y *groove depth* = profundidad del hueco. No incluye las holguras: por defecto, el agujero es 0,15 mm más ancho que el eje. Todas las imágenes se generaron a partir de modelos hechos con `polea_gt2.py`.

## Características

- De 16 a 1000 dientes
- Bridas a ambos lados, con la superior a 45° para imprimir sin soportes
- Cubo con dos agujeros de 2,5 mm a 90°, para roscar M3 y colocar prisioneros
- Holguras ajustables para impresión 3D o mecanizado
- Control del diámetro máximo del eje según el número de dientes

## Versión Python

### Instalación

```bash
pip install cadquery
```

### Uso

```bash
# Polea por defecto: 20 dientes, eje de 5 mm, correa de 6 mm
python polea_gt2.py

# Medidas propias
python polea_gt2.py --teeth 100 --shaft 12 --belt-width 9

# Varias medidas: genera un STEP por cada combinación
python polea_gt2.py --teeth 20 40 60 --shaft 5 8 --output-dir salida

# Medidas exactas, sin holguras, para mecanizar
python polea_gt2.py --teeth 40 --shaft 8 --shaft-clearance 0 --tooth-clearance 0
```

Los archivos se guardan con nombres como `pulley-gt2-20t-shaft5-belt6.step`.

### Opciones

Todas las medidas están en milímetros.

| Opción | Por defecto | Descripción |
|---|---|---|
| `--teeth` | `20` | Número de dientes, de 16 a 1000. Acepta varios valores |
| `--shaft` | `5` | Diámetro del eje. Acepta varios valores |
| `--belt-width` | `6` | Ancho de la correa. Acepta varios valores |
| `--hub-height` | `7` | Altura del cubo (mínimo 5) |
| `--hub-wall` | `5.5` | Pared del cubo, que es el largo de rosca de los prisioneros (mínimo 4) |
| `--shaft-clearance` | `0.15` | Se suma al diámetro del eje (0 a 0.4) |
| `--tooth-clearance` | `0.05` | Se suma a cada lado del hueco del diente (0 a 0.15) |
| `--output-dir` | actual | Carpeta donde se guardan los STEP |

### Uso desde otro script

```python
from polea_gt2 import pulley

pieza = pulley(teeth=60, shaft=8, belt_width=9)
pieza.exportStep("mi-polea.step")
```

## Versión Fusion

Probado en Autodesk Fusion, también con varias poleas en un mismo diseño. Al terminar, el script cambia un momento las medidas, comprueba que el modelo las siga y avisa si algo no respondió (hasta 200 dientes).

1. Descargá la carpeta `PoleaGT2` completa, sin cambiarle el nombre.
2. En Fusion, abrí **Utilities > Add-Ins > Scripts and Add-Ins**.
3. Tocá **+**, elegí la carpeta y después **Run**.
4. Abrí el diseño donde va la polea. Si no hay ninguno abierto, el script crea uno.
5. Ejecutá el script y escribí dientes, eje y ancho separados por punto y coma, por ejemplo `20; 5; 6`.
6. Ejecutalo de nuevo para agregar más poleas. Cada una queda al lado de lo que ya hay en el diseño.
7. Para modificar una polea, usá **Modify > Change Parameters**.

### Varias poleas en un diseño

Cada polea es un componente (`Pulley p1`, `Pulley p2`...) con un solo cuerpo, que lleva el nombre según sus dientes, como `GT2 Pulley 20T`. Sus parámetros empiezan con su nombre corto, así que `p1_teeth` y `p2_teeth` son independientes. Para que dos poleas compartan una medida, escribí un parámetro dentro del otro: por ejemplo, poné `p1_belt_width` como valor de `p2_belt_width`.

- El cuerpo conserva el nombre con el que se creó. Si después cambiás los dientes, renombralo a mano.
- Usá un diseño híbrido o de ensamblaje. Los de tipo Part no admiten componentes, y ahí las poleas se agregan como cuerpos separados, sin uniones.

### Parámetros

Cada nombre lleva adelante el prefijo de la polea, como en `p1_teeth`.

Parámetros editables: `teeth` (dientes), `shaft_d` (diámetro del eje), `belt_width` (ancho de la correa), `hub_height` (altura del cubo), `hub_wall` (pared del cubo), `shaft_clearance` (holgura del eje) y `tooth_clearance` (holgura del diente). Los que tienen `_c_` en el nombre, como `p1_c_bore`, son fórmulas internas y no hay que editarlos.

El límite del eje solo se controla al crear la polea. Si después cambiás los parámetros, comprobá que `wall_check` sea de 1 mm o más.

## Diámetro máximo del eje

Siempre debe quedar al menos 1 mm de material entre el agujero y el fondo de los dientes. Con las holguras por defecto:

```
eje máximo ≈ 0,637 × dientes − 4,3 mm
```

| Dientes | Diámetro sobre los dientes | Eje máximo aprox. |
|---|---|---|
| 16 | 9,7 mm | 5,9 mm |
| 20 | 12,2 mm | 8,4 mm |
| 60 | 37,7 mm | 33,9 mm |
| 100 | 63,2 mm | 59,4 mm |
| 200 | 126,8 mm | 123 mm |
| 1000 | 636,1 mm | 632 mm |

La versión Python no genera la pieza si el eje supera ese máximo, e informa cuál es el límite.

## Perfil del diente

| Medida | Valor |
|---|---|
| Paso | 2 mm |
| Línea primitiva sobre el diámetro exterior | 0,254 mm |
| Profundidad del hueco | 0,75 mm |
| Radio del flanco | 1 mm |
| Radio del fondo | 0,555 mm |
| Redondeo de la punta | 0,15 mm |

El diámetro sobre los dientes es `dientes × 2 / π − 0,508` mm.

## Limitaciones

- El perfil usa medidas habituales de GT2 y **no se cotejó con la hoja de un fabricante**. Probá una polea con tu correa antes de fabricar varias.
- No se ensayó la resistencia de la rosca M3 en plástico ni la de la polea bajo carga.
- La fijación es siempre con dos prisioneros M3. Puede no alcanzar para ejes grandes o cargas altas.
- Con cientos de dientes, la generación es más lenta: 1000 dientes pueden llevar un minuto o más.
- El STEP exportado tiene geometría fija. Para otra medida hay que generarlo de nuevo.

Hacé revisar el diseño por alguien calificado antes de usarlo en una máquina.

## Estructura del repositorio

```
.
├── README.md
├── README.es.md
├── LICENSE
├── polea_gt2.py
├── docs/
│   └── images/
└── PoleaGT2/
    ├── PoleaGT2.manifest
    └── PoleaGT2.py
```

## Licencia

Publicado bajo la [licencia MIT](LICENSE).
