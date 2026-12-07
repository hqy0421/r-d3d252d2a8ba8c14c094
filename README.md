# SeamGrade

SeamGrade is a desktop pattern workbench for a stage costume fitting. The included Lantern Jacket is a fictional three-piece workshop sample. All source measurements, cut contours and export dimensions are in millimetres.

## Start

Use Python 3.11 or later with Tcl/Tk 8.6. A desktop session needs a display. On Debian install `python3-tk`. The application uses the Python standard library.

```sh
python3 -B -m seamgrade
```

1. Open the supplied jacket at M. Select **Jacket side** and move the walk slider to see the same sewn distance from each paired start. The back edge runs in the reverse direction. The station table compares both waist and lower-ease marks.
2. Switch to L. The curved jacket-side pair needs review. Select **Jacket back** and **side-curve**. Change its ΔX from −48 to 0 and apply. Both side seams now walk to the same length and the two notch positions agree. S still keeps its own grade.
3. Choose **Save as…** for the edited project and **Export SVG…** for the current size. Open the saved project and select L again to continue the fitting.

The editable points include vertices and quadratic control points. Click handles on the active piece or pick a point from the list. M starts as the base, so its edit fields contain absolute coordinates. The fields for S and L contain independent offsets from the base. M edits shift the shared origin used by both non-base sizes. Pairing edits apply across all sizes. To pair a different edge, choose the sides, choose whether to reverse the second edge, set the tolerance in millimetres and apply. The tolerance applies to absolute seam length difference and each matched mark's distance difference.

## Between-grade trial sample (档间试样)

Actors' measurements often fall between two adjacent grade sizes. The workbench can derive **one trial sample** from the two adjacent sizes of the same size-chart measurement (the supplied jacket ships `chest` and `waist` chart rows for S/M/L; a project without chart rows can take the two grade values by hand).

1. In the pattern workbench open **Between-grade trial · 档间试样** and choose **New trial…**. Pick the measurement and the two adjacent grades (only adjacent pairs such as M/L are accepted), enter the actor's measurement and confirm the two grade chart values. The dialog shows the unique placement factor `t = (body − low) / (high − low)`; a value outside the gap or equal grade values cannot give a unique between position and is prompted (the dialog keeps the warning and does not create the trial).
2. Selecting the trial draws the blended cutting contour, sewing outline, notches and the paired walk for `M+L`. Use **Edit handles of** to choose which source grade (M or L) the point fields edit; the top **Size** box and the existing point list/Apply keep editing that grade's own layer. Applying a curve-handle change rebuilds the trial immediately: the seam-walk table, slider positions, canvas and SVG sheet all follow the edited grade. The two source sizes remain independently editable and their own proofs/exports are untouched.
3. **Save project** stores the size-chart rows and the trial record (measurement label/id, both adjacent sizes, actor and grade values, placement) in the versioned JSON. After **Open project…**, select the trial again; the on-screen banner and the exported SVG header/desc and `data-between="M,L"` / `data-size="M+L"` groups show exactly which two grades the measurement used. Exporting M, L or S from the Size selector still produces the original grade sheets with their own `data-size` markers.

The blend is resolved from absolute graded coordinates as `P(t) = (1−t)·P_low + t·P_high` (quadratic control points are blended too, then flattened for traces and allowances). The public API is `seamgrade.between` / `seamgrade.grade.between` (`make_sample`, `evaluate_placement`, `resolve_between`) and `seamgrade.patterns.prepare_between`.

The solid export line is the cutting contour, the dashed line is the sewing outline and short rust strokes indicate notches. The SVG has a 100 mm scale reference. Print at 100% on a device capable of the full sheet and measure the reference before tracing fabric. Review findings stay visible on trial sheets. Invalid cut contours block export. Allowances use mitered offsets of sampled curves and may reject geometries with a collapsed edge, crossing or an excessively sharp corner. The project format is versioned JSON with a point table, closed edge ring, notch stations, size offsets, seam pairs, size-chart measurements and between-grade trial records.

## Public verification

```sh
python3 -B -m unittest discover -s tests -v
PYTHONPATH=. xvfb-run -a -s '-screen 0 1280x800x24' \
  python3 -B tests/desktop_walkthrough.py --out /tmp/seamgrade-proof
```

The second command requires Tk, Xvfb and `xauth`. It exercises the Tk controls, substitutes only the file picker responses, and writes a versioned project and full-scale SVG to the requested directory.

The between-grade workflow has its own end-to-end check:

```sh
python3 -B -m unittest tests.test_between -v
PYTHONPATH=. xvfb-run -a -s '-screen 0 1280x800x24' \
  python3 -B tests/between_walkthrough.py --out /tmp/seamgrade-between-proof
```

It creates an M/L trial from the chest chart, confirms the out-of-gap prompt, edits L's back side-curve handle while the trial stays open, asserts the trial walk and sheet refresh together, then saves/reopens and verifies the M/L provenance on the trial SVG and that standalone M and L sheets still export.

## Production workroom

Open **Workroom** from the main toolbar. Its review-size selector is independent of the pattern editor. Tape checks use the existing graded sewing geometry, and wearer comparison uses measured body dimensions against an explicit ease range. Machine-operation estimates use the actual edge and paired seam lengths.

The fabric marker fits whole physical cutting contours with conservative clearance boxes. Each roll includes its selvage and end reserves. Inspect the listed shortages before exporting a true-scale marker. The printer drawer uses actual millimetres, overlap and matching registration crosses. It can export a single printable SVG tile, a joining index, or a complete browser-printable deck. Print at actual size and confirm the physical scale before cutting.

Fabric conditioning compares measured swatches, the fabric envelope and the current marker. Wardrobe kits allocate identified cut copies to due dates and sizes. Reusable strips use unoccupied rectangles from the marker after clearance. Workroom inputs can be stored separately and reopened. They never edit the baseline seam geometry.
