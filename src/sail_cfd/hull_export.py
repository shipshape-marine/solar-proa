"""
Export the boat's structure above the sea surface from a design .FCStd, as
STL surfaces for the two-sail CFD (pair-setup --hull).

Runs under FreeCAD's Python (needs FreeCAD and Part), e.g. in WSL:

    freecad-python -m src.sail_cfd.hull_export \
        --design artifact/rp2.closehaul.design.FCStd \
        --parameters artifact/rp2.closehaul.parameter.json \
        --buoyancy artifact/rp2.closehaul.buoyancy.json \
        --output-dir artifact/rp2.cfd_hull_buoyancy

Writes three files to the output directory:

    hull_body.stl    closed bodies, meshed as walls: vaka hull, its bottom,
                     overhead, spine, akas, pillars and ama, each cut off
                     just below the sea surface
    hull_deck.stl    thin plates (deck, crossdeck, trap cover, solar
                     panels), as their underside only: snappyHexMesh can't
                     resolve a 4-9 mm plate as a solid at these cell sizes,
                     so they are meshed as zero-thickness baffles like the
                     sails. The underside, not the top, because the top is
                     level with the tops of the akas (both 1542 mm in the
                     CAD); the underside lies inside an aka wherever they
                     overlap, so no two surfaces coincide
    hull.json        what was exported, the frame shift and the bounds

Everything else is left out: the rigs (pair-setup --spars models those),
the rudders, and small fittings - gussets, cleats, stanchions, lights,
braces and the stringers under the deck and panels, all thinner than a few
cells. Parts inside the vaka (frames, sole, foam, internal stringers) are
enclosed by the hull and need no surface of their own.

Frame: the CFD boat frame of geometry.rig_surface - the CAD frame shifted
by -vaka_x_offset in x and by -waterline in z, in metres. The waterline is
geometry.cfd_waterline_mm, the same sea-surface height the sails are
placed above: the heeling-axis estimate by default, or with --buoyancy that
equilibrium's waterline. pair-setup --hull checks the two match.
"""

import argparse
import json
import math
import os
import re
import sys

# Part labels (FreeCAD sanitises spaces and brackets to '_') -> how to model them
BODY_PATTERNS = [r'^Hull__', r'^Bottom__', r'^Overhead__', r'^Spine__', r'^Aka_(\d+|End)__',
                 r'^Pillar_\d+__', r'^Ama_(pipe|Cone)_(upper|lower|Upper|Lower)__']
PLATE_PATTERNS = [r'^Deck__', r'^Crossdeck__', r'^Trap_Cover__', r'^Panel_\d+_\d+__']
STRUCTURE_GROUPS = ('Vessel_Central', 'Mirrored_Biru', 'Mirrored_Kuning')

# Bodies are cut this far below the sea surface, so their cut face lies
# outside the CFD domain (z >= 0) rather than on its ground patch
CUT_BELOW_SEA_MM = 300
TESSELLATION_MM = 5.0


def _kind(label: str):
    if any(re.search(p, label) for p in BODY_PATTERNS):
        return 'body'
    if any(re.search(p, label) for p in PLATE_PATTERNS):
        return 'plate'
    return None


def _write_stl(path, name, triangles):
    with open(path, 'w', newline='\n') as f:
        f.write(f"solid {name}\n")
        for a, b, c in triangles:
            u = [b[k] - a[k] for k in range(3)]
            v = [c[k] - a[k] for k in range(3)]
            n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
            norm = math.sqrt(sum(x * x for x in n)) or 1.0
            f.write(f"  facet normal {n[0] / norm:.6e} {n[1] / norm:.6e} {n[2] / norm:.6e}\n"
                    "    outer loop\n")
            for p in (a, b, c):
                f.write(f"      vertex {p[0]:.6e} {p[1]:.6e} {p[2]:.6e}\n")
            f.write("    endloop\n  endfacet\n")
        f.write(f"endsolid {name}\n")


def export_hull(design_path, params, output_dir):
    import FreeCAD
    import Part
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
    from src.sail_cfd.geometry import cfd_waterline_mm

    waterline = cfd_waterline_mm(params)
    x_shift = params['vaka_x_offset']

    def to_cfd(p):
        return ((p.x - x_shift) / 1000, p.y / 1000, (p.z - waterline) / 1000)

    doc = FreeCAD.openDocument(design_path)
    cut = Part.makeBox(1e5, 1e5, 1e5, FreeCAD.Vector(-5e4, -5e4, waterline - CUT_BELOW_SEA_MM))

    tris = {'body': [], 'plate': []}
    parts = {'body': [], 'plate': []}
    skipped_submerged, left_out = [], []
    for group in STRUCTURE_GROUPS:
        part = doc.getObject(group)
        if part is None:
            raise ValueError(f"{design_path} has no '{group}' - not a solar-proa design file?")
        for obj in part.Group:
            shape = getattr(obj, 'Shape', None)
            if shape is None or shape.isNull():
                continue
            kind = _kind(obj.Label)
            if kind is None:
                left_out.append(obj.Label)
                continue
            if shape.BoundBox.ZMax <= waterline:
                skipped_submerged.append(obj.Label)
                continue
            if kind == 'body':
                kept = shape.common(cut)
                faces = kept.Faces
            else:
                # The plate's downward-facing face with the largest area
                under = [f for f in shape.Faces
                         if f.normalAt(*f.Surface.parameter(f.CenterOfMass)).z < -0.9]
                if not under:
                    raise ValueError(f"{obj.Label}: no downward-facing face to export as a plate")
                faces = [max(under, key=lambda f: f.Area)]
            for face in faces:
                pts, facets = face.tessellate(TESSELLATION_MM)
                pts = [to_cfd(p) for p in pts]
                tris[kind] += [(pts[i], pts[j], pts[k]) for i, j, k in facets]
            parts[kind].append(obj.Label)

    os.makedirs(output_dir, exist_ok=True)
    files = {'body': 'hull_body.stl', 'plate': 'hull_deck.stl'}
    names = {'body': 'hull_body', 'plate': 'hull_deck'}
    for kind in ('body', 'plate'):
        if not tris[kind]:
            raise ValueError(f"no {kind} parts found above the waterline")
        _write_stl(os.path.join(output_dir, files[kind]), names[kind], tris[kind])

    pts = [v for kind in tris for t in tris[kind] for v in t]
    info = {
        'design': design_path,
        'waterline_mm': waterline,
        'waterline_source': params.get('cfd_waterline_source', 'capsize_analysis.heeling_axis_level_mm'),
        'vaka_x_offset_mm': x_shift,
        'cut_below_sea_mm': CUT_BELOW_SEA_MM,
        'surfaces': {names[k]: {'file': files[k], 'kind': 'wall' if k == 'body' else 'baffle',
                                'triangles': len(tris[k]), 'parts': parts[k]} for k in tris},
        'submerged_parts': skipped_submerged,
        'left_out_parts': left_out,
        'bounds_m': {'min': [min(v[k] for v in pts) for k in range(3)],
                     'max': [max(v[k] for v in pts) for k in range(3)]},
    }
    with open(os.path.join(output_dir, 'hull.json'), 'w') as f:
        json.dump(info, f, indent=2)
    return info


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    ap.add_argument('--design', required=True, help='Design .FCStd (any configuration: the hull is the same)')
    ap.add_argument('--parameters', required=True, help='Its parameter JSON artifact')
    ap.add_argument('--buoyancy', help="Cut at this shipshape buoyancy equilibrium's waterline "
                                       "(<config>.buoyancy.json) instead of the heeling-axis estimate")
    ap.add_argument('--output-dir', required=True, help='Directory for hull_body.stl, hull_deck.stl, hull.json')
    args = ap.parse_args()
    with open(args.parameters) as f:
        params = json.load(f)
    if args.buoyancy:
        sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', '..'))
        from src.sail_cfd.geometry import waterline_from_buoyancy
        params['cfd_waterline_mm'] = waterline_from_buoyancy(args.buoyancy)
        params['cfd_waterline_source'] = os.path.abspath(args.buoyancy)
    info = export_hull(os.path.abspath(args.design), params, args.output_dir)
    for name, s in info['surfaces'].items():
        print(f"{name}: {s['kind']}, {len(s['parts'])} parts, {s['triangles']} triangles")
    print(f"{len(info['submerged_parts'])} parts wholly below the waterline, "
          f"{len(info['left_out_parts'])} left out as fittings")
    print(f"waterline {info['waterline_mm']:.1f} mm CAD ({info['waterline_source']})")
    b = info['bounds_m']
    print(f"bounds (m): x {b['min'][0]:.2f}..{b['max'][0]:.2f}, y {b['min'][1]:.2f}..{b['max'][1]:.2f}, "
          f"z {b['min'][2]:.2f}..{b['max'][2]:.2f}")


if __name__ == '__main__':
    main()
