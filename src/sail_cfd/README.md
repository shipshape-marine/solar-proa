# Sail CFD: OpenFOAM lift/drag polar

Generates the sail polar (C_L, C_D vs. angle of attack, per reefing level)
that `src/structural/operating_envelope.py` uses in place of
`constant/sail_polar/placeholder.json`.

## Install OpenFOAM (WSL Ubuntu, once)

The cases target **OpenFOAM v2412 from openfoam.com**. The openfoam.org
releases use different dictionary names and won't run these cases as-is.

```sh
curl -s https://dl.openfoam.com/add-debian-repo.sh | sudo bash
sudo apt-get install openfoam2412-default
openfoam2412          # opens a shell with the OpenFOAM environment loaded
```

## Run

From the repo root on Windows (or in WSL):

```sh
# 1. Generate cases. Start small: one reef level on the coarse mesh.
#    The sail is the CAD (Tanja cylinder) shape unless --chord-camber says otherwise.
python -m src.sail_cfd setup --parameters artifact/rp2.closehaul.parameter.json \
    --run-dir cfd_runs/rp2_coarse_r0 --reef 0 --mesh coarse --procs 12

# 2. Run inside the OpenFOAM shell (WSL sees the repo under /mnt/c/...)
openfoam2412 -c "sh ./cfd_runs/rp2_coarse_r0/Allrun"

# 3. Build the polar
python -m src.sail_cfd postprocess --run-dir cfd_runs/rp2_coarse_r0 \
    --output constant/sail_polar/rp2_openfoam.json

# 4. Use it
python -m src.structural.operating_envelope ... --sail-polar constant/sail_polar/rp2_openfoam.json
```

### Wind angle convention

Every study here treats a configuration's `wind_direction` as the apparent wind
angle off the bow. Converting to true wind needs the boat's speed, which isn't
calculated yet.

### Trim study: best rig rotation for one sail

`trim-setup` simulates one unreefed sail on its own (the other rig is not in
the model) at a single apparent wind angle, one case per rig rotation
(sail chord vs. hull centerline, so alpha = AWA - rotation). `trim` then
ranks the rotations by driving coefficient C_L sin(AWA) - C_D cos(AWA),
also listing the heeling coefficient and drive/heel ratio, and fits a
parabola through the best three for an in-between optimum.

```sh
python -m src.sail_cfd trim-setup --parameters artifact/rp2.closehaul.parameter.json \
    --run-dir cfd_runs/rp2_trim_c45 --awa 45 --chord-camber 10
openfoam2412 -c "sh ./cfd_runs/rp2_trim_c45/Allrun"
python -m src.sail_cfd trim --run-dir cfd_runs/rp2_trim_c45

# Refine around the best rotation, reusing the mesh; runs only the new cases
python -m src.sail_cfd trim-extend --run-dir cfd_runs/rp2_trim_c45 --rig-rotation 17.5 22.5
openfoam2412 -c "sh ./cfd_runs/rp2_trim_c45/Allrun.extend"
```

By default the yard and boom are horizontal (`--sail-angle 0`).

### Sail shape: the CAD Tanja sail by default

Every setup command (`setup`, `trim-setup`, `pair-setup`) models the sail
as the CAD builds it (`src/design/rotating.py`). This is the Tanja rig's
sail: a strip of a cylinder of radius `sail_camber_*`, curved between
yard and boom. In the pair study the foresail (bow, +y) uses
`sail_camber_biru` and the aft sail `sail_camber_kuning`.

The wind flows across the sail's horizontal sections. On this sail they
are straight at sail angle 0, and tilting the yard turns part of the
yard-to-boom curve into camber along them. With a 5000 mm radius the
camber is about 0 / 1 / 4 / 8-11% at 0 / 15 / 30 / 45 deg, so the sail
angle sets the camber as well as the planform and CE height.

`--chord-camber P` replaces the CAD shape with an idealised sail of P %
chordwise camber at mid-height. It is flat along the yard, boom, luff and
leech, and deepest at mid-chord, so it is the same from either end. The
2026-11 trim and sail-angle studies used `--chord-camber 10` before the
CAD shape became the default. Their best trims are for that sail, not
the Tanja sail.

### Two-sail trim: aft sail behind a locked foresail

`pair-setup` puts both sails on the boat (bow at +y, wind off the bow
from the -x side, masts at +/- `mast_distance_from_center`), locks the
foresail's rig rotation and sweeps the aft sail's. Each aft rotation is
its own mesh and case, plus a `fore_alone` case in the same domain that
should reproduce the trim sweep's foresail drive. `--no-fore-alone` leaves
that case out, for example when screening sail angles or sail shapes at
a known best trim. `pair` reports each
sail's drive and heel (boat frame, own sail area) and their total, and
ranks the aft rotations by total drive. Rotations that bring the sails
within 0.15 m of each other are refused. `Allrun` skips finished configs,
so it can be rerun after an interruption or a `pair-extend`.

The aft sail changes the flow the foresail sees, so the foresail's best
rotation alone may not be its best in the pair. `pair-extend
--fore-rotation` adds configs with the aft sail locked and the foresail
moved, and `pair` then ranks every (fore, aft) combination in the sweep.

```sh
python -m src.sail_cfd pair-setup --parameters artifact/rp2.closehaul.parameter.json \
    --run-dir cfd_runs/rp2_pair_c45 --awa 45 --fore-rotation 20 --chord-camber 10
openfoam2412 -c "sh ./cfd_runs/rp2_pair_c45/Allrun"
python -m src.sail_cfd pair --run-dir cfd_runs/rp2_pair_c45

python -m src.sail_cfd pair-extend --run-dir cfd_runs/rp2_pair_c45 --aft-rotation 12.5 17.5
python -m src.sail_cfd pair-extend --run-dir cfd_runs/rp2_pair_c45 --aft-rotation 15 \
    --fore-rotation 15 17.5 22.5 25
openfoam2412 -c "sh ./cfd_runs/rp2_pair_c45/Allrun"
```

`pair-setup --spars` adds each rig's mast, yard and boom to the flow as
solid cylinders, meshed one refinement level finer than the sails. `pair`
then also lists the force on the spars, over the combined sail area, so it
adds straight onto the sail totals. The yard spar, its brace, the mast cap
and the mast handle are left out: they are too thin to mesh at these cell
sizes. The mast runs down through the sea surface, because the hull that
hides its foot is not in the model.

`pair-setup --hull DIR` adds the boat's structure above the sea surface.
Export it once from a design file with FreeCAD's Python (in WSL):

```sh
freecad-python -m src.sail_cfd.hull_export --design artifact/rp2.closehaul.design.FCStd \
    --parameters artifact/rp2.closehaul.parameter.json \
    --buoyancy artifact/rp2.closehaul.buoyancy.json --output-dir artifact/rp2.cfd_hull_buoyancy
```

The hull, akas, spine, pillars and ama become walls, cut off just below
the sea surface. The deck, crossdeck, trap cover and solar panels are too
thin to mesh as solids, so they become baffles like the sails. Small
fittings (gussets, cleats, stanchions, lights, braces, the stringers under
the deck) and the rudders are left out. `pair` lists the hull's force next
to the spars'.

**Waterline.** By default the CFD's sea surface is the structural checks'
estimate, 500 mm below the akas (`capsize_analysis.heeling_axis_level_mm`,
906 mm in the CAD). `--buoyancy <config>.buoyancy.json` (from `make
buoyancy`, the shipshape equilibrium) uses the height the boat actually
floats at instead: 294.5 mm for close-hauled, which raises the deck and
sails about 0.6 m and brings the top of the ama out of the water. Pass the
same `--buoyancy` to `hull_export` and to `pair-setup`. `pair-setup --hull`
refuses a hull cut at a different waterline from the sails', and
`pair-extend` keeps the sweep's waterline.

**Wind gradient.** By default the wind is the same at every height.
`pair-setup --wind-gradient` blows the log-law profile of ISO 12215-10
Table 5 Note 5 instead: speed proportional to ln(z / z0), with z0 = 0.0002 m
for the sea. The speed is 10 m/s at the centre of area of both sails above
the sea (5.8 m for the close-hauled design trim). ISO 12215-10 (7.1.2,
Table 5 case b) defines its design apparent wind at that height, so the
coefficients stay comparable with the ISO checks. The setup prints, and
`sweep.json` records, the ratio to the 10 m wind speed (about 1.05), which a
mast-top anemometer reads closer to. With the gradient, the sea surface is
a rough wall (each case's Allrun retypes the shared mesh's `ground` patch to
`wall`, as the wall functions need), the top carries the profile's shear stress so the profile
holds across the domain, and the incoming turbulence is the profile's own
(about 5% intensity at the reference height, not 1%). The domain still
starts from the uniform wind's quiet turbulence and the inflow carries the
profile's in: starting every cell at the profile's eddy viscosity (about
1 m²/s) blew the boat cases up within a few iterations. `pair-extend` keeps the sweep's wind.

The gradient is the true wind's. Under way, the boat's speed also turns the
apparent wind with height (twist), which needs a boat speed and is not
modelled; ISO 12215-10 Table 5 Note 5 accepts the true-wind profile for the
apparent wind with a small error.

Run directories are big, so `cfd_runs/` is gitignored. Commit only the
polar JSON. Running WSL cases on `/mnt/c` is slow. For long sweeps, generate
the cases into the WSL filesystem (e.g. `~/cfd_runs/...`) and copy
`sweep.json` and `postProcessing/` back for the postprocess step.

## What is modelled

- **Geometry:** the CAD sail surface (`geometry.py` mirrors
  `src/design/rotating.py`, camber from `sail_camber_*`), or an idealised
  chordwise-cambered sail with `--chord-camber`. Either is meshed as a
  zero-thickness baffle. See "Sail shape" above. The polar sweep takes
  its tilt from one rig's `sail_angle_*`. The trim and pair studies take
  it from `--sail-angle`.
- **Flow:** steady RANS (`simpleFoam`, k-ω SST, wall functions) with
  uniform wind, or with the pair study's `--wind-gradient` a log-law
  profile (see "Wind gradient" above). With uniform wind the sea surface
  and domain top are slip walls. The four sides are freestream, so one mesh
  per reef level serves every angle of attack.
- **Output:** C_L and C_D normalised by the same sail area the structural
  checks use, plus the centre-of-pressure height above the waterline.

## Limits: read before trusting the numbers

- **The sail is rigid and its shape fixed.** The CAD shape is the
  designed Tanja sail, not a measured flying shape: the cloth will move
  under load. `--chord-camber` is a parabola of a chosen depth. Best trims
  and peak C_L depend on the shape, so the CFD is only as good as this
  geometry.
- **Structure only on request.** The polar and trim sweeps model a single
  sail. Only `pair-setup` puts both sails in the flow together, and only
  with `--spars` and `--hull` does it add the masts, yards, booms, hull and
  deck. Small fittings and the rudders are never modelled.
- **Waterline: level, calm and static.** Without `--buoyancy` the sea
  surface is the 500 mm-below-the-akas estimate, about 0.6 m too high for
  RP2. With it, the boat stands at its buoyancy equilibrium depth, but
  level: the equilibrium's small roll and pitch, the heel the sails would
  cause, and waves are all left out.
- **Rigid sail.** A real sail changes shape under load (no
  fluid-structure coupling), and there are no gusts and no boat motion.
- **Steady RANS is weakest past stall (alpha ≳ 25°) and broadside.** Those
  cases oscillate. The post-processor averages the last 20% of iterations
  and flags any case whose force still varies by more than 2%.
- **Wind gradient only on request, and without twist.** By default the
  wind speed is the same at every height, as in the ISO formulas.
  `pair-setup --wind-gradient` adds the log-law profile, but not the twist
  the boat's own speed gives the apparent wind.

## Verification (the CFD solving its own model correctly)

1. **Mesh independence:** run the same reef/alpha set (e.g. alpha 20 and 90)
   on `coarse`, `medium` and `fine`. Use the finest mesh whose C_L and C_D
   stay within about 3% of the next one up.
2. **Convergence:** check `postprocess` warnings and the residuals in each
   case's `log.simpleFoam`.
3. **y+:** run `simpleFoam -postProcess -func yPlus -latestTime` in a case.
   Wall functions want 30 < y+ < 300 on most of the sail.
4. **Centre of pressure:** compare each point's `center_of_pressure_height_m`
   with the polar's `geometric_ce_height_m`, which is the CE height the
   capsize check assumes.

## Validation (the model matching reality)

CFD agreeing with itself doesn't prove it matches real sails. Compare against:

- **Flat plate broadside:** C_D ≈ 1.1–1.2 for aspect ratio ≈ 1 (Hoerner,
  *Fluid-Dynamic Drag*). The alpha = 90 point should land close.
- **Published sail and crab-claw wind-tunnel data** (e.g. Marchaj, *Sail
  Performance*). Compare the shape and peak of the polar, not exact values.
- **On-water measurements** are the real test: a load cell at the mast
  partner, a heel-angle logger and a masthead anemometer, compared with
  `operating_envelope`'s predicted force at the measured apparent wind.
