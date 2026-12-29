# Parametric GT2 Pulley

**English** | [Español](README.es.md)

Generator for timing pulleys that fit GT2 belts with a 2 mm pitch. Set the number of teeth, the shaft diameter and the belt width, and get a solid model ready to export to STEP.

![Five GT2 pulleys side by side, with 16, 20, 36, 60 and 80 teeth](docs/images/pulley-sizes.png)

*16, 20, 36, 60 and 80 teeth, to the same scale.*

There are two versions with the same parameters:

| Version | File | Use it to |
|---|---|---|
| **Python (CadQuery)** | `polea_gt2.py` | Generate STEP files from the terminal, one at a time or in batches |
| **Autodesk Fusion** | `PoleaGT2/` | Add one or more editable pulleys to a design, each driven by Fusion's parameter table |

## Examples

| 20 teeth | 60 teeth |
|:---:|:---:|
| <img src="docs/images/pulley-20t.png" width="380" alt="GT2 pulley with 20 teeth and a 5 mm shaft"> | <img src="docs/images/pulley-60t.png" width="380" alt="GT2 pulley with 60 teeth and an 8 mm shaft"> |
| `--teeth 20 --shaft 5 --belt-width 6` | `--teeth 60 --shaft 8 --belt-width 6` |
| **Wide belt** | **Large shaft** |
| <img src="docs/images/pulley-wide-belt.png" width="380" alt="GT2 pulley with 30 teeth for a 15 mm belt"> | <img src="docs/images/pulley-large-bore.png" width="380" alt="GT2 pulley with 60 teeth and a 30 mm shaft, whose hub grows with the bore"> |
| `--teeth 30 --shaft 8 --belt-width 15` | `--teeth 60 --shaft 30 --belt-width 9` |

## Dimensions

![Section of the pulley with its dimensions, and detail of the GT2 tooth profile](docs/images/pulley-dimensions.png)

Clearances are not shown: by default the bore is 0.15 mm wider than the shaft. All images were generated from models made with `polea_gt2.py`.

## Features

- 16 to 1000 teeth
- Flanges on both sides, with the upper one at 45° so it prints without supports
- Hub with two 2.5 mm holes at 90°, to be tapped M3 for set screws
- Adjustable clearances for 3D printing or machining
- Maximum shaft diameter check based on the number of teeth

## Python version

### Installation

```bash
pip install cadquery
```

### Usage

```bash
# Default pulley: 20 teeth, 5 mm shaft, 6 mm belt
python polea_gt2.py

# Custom sizes
python polea_gt2.py --teeth 100 --shaft 12 --belt-width 9

# Several sizes: generates one STEP file per combination
python polea_gt2.py --teeth 20 40 60 --shaft 5 8 --output-dir output

# Exact dimensions with no clearances, for machining
python polea_gt2.py --teeth 40 --shaft 8 --shaft-clearance 0 --tooth-clearance 0
```

Files are saved with names like `pulley-gt2-20t-shaft5-belt6.step` (20 teeth, 5 mm shaft, 6 mm belt).

### Options

All dimensions are in millimeters.

| Option | Default | Description |
|---|---|---|
| `--teeth` | `20` | Number of teeth, 16 to 1000. Accepts several values |
| `--shaft` | `5` | Shaft diameter. Accepts several values |
| `--belt-width` | `6` | Belt width. Accepts several values |
| `--hub-height` | `7` | Hub height (minimum 5) |
| `--hub-wall` | `5.5` | Hub wall, which is the thread length for the set screws (minimum 4) |
| `--shaft-clearance` | `0.15` | Added to the shaft diameter (0 to 0.4) |
| `--tooth-clearance` | `0.05` | Added to each side of the tooth groove (0 to 0.15) |
| `--output-dir` | current | Folder where the STEP files are saved |

### Use from another script

```python
from polea_gt2 import pulley

part = pulley(teeth=60, shaft=8, belt_width=9)
part.exportStep("my-pulley.step")
```

## Fusion version

Tested in Autodesk Fusion, including several pulleys in one design. When it finishes, the script briefly changes the sizes, checks that the model follows and reports anything that did not (up to 200 teeth).

1. Download the whole `PoleaGT2` folder and keep its name unchanged.
2. In Fusion, open **Utilities > Add-Ins > Scripts and Add-Ins**.
3. Click **+**, select the folder, then click **Run**.
4. Open the design that will hold the pulley. If none is open, the script creates one.
5. Run the script and enter teeth, shaft diameter and belt width separated by semicolons, for example `20; 5; 6`.
6. Run it again to add more pulleys. Each one is placed next to what is already in the design.
7. To modify a pulley, use **Modify > Change Parameters**.

### Several pulleys in one design

Each pulley is a component (`Pulley p1`, `Pulley p2`...) with one body, named after its teeth, such as `GT2 Pulley 20T`. Its parameters start with its short name, so `p1_teeth` and `p2_teeth` are independent. To keep a size equal in two pulleys, type one parameter into the other: for example, set `p2_belt_width` to `p1_belt_width`.

- The body keeps the name it was created with. If you change the number of teeth later, rename it by hand.
- Use a hybrid or assembly design. Part designs do not accept components, so there the pulleys are added as separate bodies, without joints.

### Parameters

Each name has the pulley's prefix in front, as in `p1_teeth`.

| Parameter | Description |
|---|---|
| `teeth` | Number of teeth |
| `shaft_d` | Shaft diameter |
| `belt_width` | Belt width |
| `hub_height` | Hub height |
| `hub_wall` | Hub wall |
| `shaft_clearance` | Shaft clearance |
| `tooth_clearance` | Tooth clearance |

Parameters with `_c_` in their name, such as `p1_c_bore`, are internal formulas and should not be edited.

The shaft limit is only checked when the pulley is created. If you change the parameters later, make sure `wall_check` (the wall under the teeth) is 1 mm or more.

## Maximum shaft diameter

At least 1 mm of material must remain between the bore and the bottom of the teeth. With the default clearances:

```
maximum shaft ≈ 0.637 × teeth − 4.3 mm
```

| Teeth | Diameter over the teeth | Approx. maximum shaft |
|---|---|---|
| 16 | 9.7 mm | 5.9 mm |
| 20 | 12.2 mm | 8.4 mm |
| 60 | 37.7 mm | 33.9 mm |
| 100 | 63.2 mm | 59.4 mm |
| 200 | 126.8 mm | 123 mm |
| 1000 | 636.1 mm | 632 mm |

The Python version does not generate the part if the shaft exceeds this maximum, and reports the limit.

## Tooth profile

| Dimension | Value |
|---|---|
| Pitch | 2 mm |
| Pitch line offset from the outside diameter | 0.254 mm |
| Groove depth | 0.75 mm |
| Flank radius | 1 mm |
| Root radius | 0.555 mm |
| Tip rounding | 0.15 mm |

The diameter over the teeth is `teeth × 2 / π − 0.508` mm.

## Limitations

- The profile uses common GT2 dimensions and **has not been checked against a manufacturer's data sheet**. Test one pulley with your belt before making several.
- The strength of the M3 thread in plastic and of the pulley under load has not been tested.
- The pulley is always fastened with two M3 set screws, which may not be enough for large shafts or high loads.
- Generation is slower with hundreds of teeth: 1000 teeth can take a minute or more.
- The exported STEP file has fixed geometry. Generate it again for a different size.

Have a qualified person review the design before using it in a machine.

## Repository structure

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

## License

Released under the [MIT License](LICENSE).
