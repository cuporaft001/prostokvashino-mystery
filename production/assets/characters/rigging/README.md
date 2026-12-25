# Character extraction and 2D rigging standard

This folder is the production specification for the nine supplied character reference images. It is not a collection of completed rigs.

## Non-negotiable source handling
1. Keep each original JPG byte-for-byte in `reference/originals/`; never replace it with a preview, re-encoded JPEG or enlarged copy.
2. Record original pixel dimensions, file size and SHA-256 before editing.
3. Build transparent PNG parts from the original pixels. Do not redraw faces, hands, fur, clothing or contours.
4. Keep a clean untouched source plate alongside each cutout set.
5. Where a still image hides a limb or body part, mark it as occluded. Do not invent the missing design; use a constrained pivot/hinge or choose a different reference pose.

## Per-character deliverables
- `source.json` — source filename, checksum, dimensions and provenance.
- `parts/` — lossless transparent PNG parts, with padding for pivot movement.
- `rig.json` — named bones, parent-child hierarchy, pivot coordinates, z-order, angle limits and sprite attachment.
- `preview/` — neutral pose and movement tests on a contrasting background.
- `NOTES.md` — visible limitations, occlusions and quality checks.

## Required rig checks
- Head turn and nod without face drift.
- Shoulder, elbow, wrist, hip, knee and ankle pivots where visible.
- No gaps at joints in the intended motion range.
- No unintended stretching of eyes, muzzle, stripes, whiskers, clothing patterns or silhouette.
- Render at native source scale before considering any enlargement.

## Reference roster
- Soviet: Uncle Fyodor, Matroskin, Sharik, Pechkin.
- Modern series: Pechkin, Uncle Fyodor, Matroskin, Sharik.
- `Приключения Васи Куролесова`: Kurochkin.

A rig is complete only after its cutout parts and motion preview have been inspected against the untouched source. A generic skeleton JSON alone does not count as a rig.

## Spine runtime integration

The repository pins the official `EsotericSoftware/spine-runtimes` repository as a Git submodule at `vendor/spine-runtimes` (upstream commit `a58210a5f2e4230ddf3a4286b3161d23ba773af0`, Spine Runtime 4.3.17). This is the runtime/player code, not the Spine Editor and not a rig authoring application.

To initialize the submodule in a local clone:

```bash
git submodule update --init --recursive
```

The runtime can only load exported Spine skeleton data and atlases. It does not create bones, cut source art into parts, or generate side/back views. Do not mark a character rig complete until source-matched cutouts, a populated skeleton with attachments, and inspected motion previews exist.

## Turnaround policy

The supplied references are single-view illustrations, not model sheets. Front/three-quarter/side/back views must be treated as separate artwork deliverables. Side and rear details that are not visible in the source must be marked as design decisions requiring approval; they must not be presented as recovered originals. Preserve the untouched supplied reference and keep any newly constructed view clearly labelled as an interpretation.


## Cut-out pipeline

The new `scripts/build_cutout_rig.py` imports transparent PNG sprite layers and attaches each plane to its configured bone using Blender bone parenting. The eight `rig.json` files now contain verified source canvas dimensions. Seven have draft joint landmarks estimated from the coordinate-grid previews; these are approximate and must be checked against the marker previews before any rig build. Soviet Pechkin remains blocked because its only supplied Soviet reference is a bicycle scene, not a clean model pose. No polygon masks or cutout PNG layers have been approved/generated yet. Bone coordinates are normalized [0..1] with origin at the top-left; polygon masks use source-image pixel coordinates with origin at the top-left. The builder rejects empty or incomplete part sets. See `cutout-config.schema.json` and the per-character `rig.json` files.
