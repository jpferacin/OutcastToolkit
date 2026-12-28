# OutcastTools: research handoff

**Updated:** 28 December 2026  
**Project root:** `C:\Repos\OutcastTools`  
**Status:** AMH-to-GLB Marion workflow considered satisfactory for the current milestone. Further v9 optimization is optional, not required to continue other formats.

## 1. Scope and provenance

Reverse-engineering work on assets from Outcast (1999), using Python and Windows PowerShell. Extracted game archives are local research inputs and are not included in this document. This handoff records observed results from console logs and iterative tests; inferred mechanics are explicitly distinguished from demonstrated ones.

### Earlier asset work

- PAK extraction and PKWARE/Explode decompression.
- SFX audio to WAV and BTM texture to PNG conversion.
- Exploratory LND landscapes, MSH meshes, RBT and related game structures.
- Static AMH to OBJ/MTL, texture-reference CSV, PNG material linking and Blender inspection.
- The proposed GitHub root cleanup/migration was **not executed**; versioned scripts remain the expected entry points.

## 2. Marion model and animation inputs

```text
mesh.pak.extracted/x_marion.amh
anim.pak.extracted/marion_walk.anm
models/marion_hierarchy_raw.json
models/marion_walk_v6_oclf.glb
```

Reported source properties: **439 original vertices, 874 triangles, 18 materials, 27 anatomical joints, 58 clusters**. The v6 walk animation has **40 sampled frames**, 39 morph targets and 17 embedded PNGs. Comparison GLBs contain **2,622 UV-split vertices**; duplicates are included in reported errors.

Other discovered Marion animation filenames: `marion_run.anm`, `marion_dance1.anm`, `marion_dance2.anm`, `marion_ducking.anm`, `marion_stop.anm`, `marion_stopb.anm`, `marion_slap_cutter.anm`, `marion_slap_marion.anm`, `marion_dead.anm`, `marion_dead_cutter.anm`, `marion_dead_marion.anm`, `marion_death_cutter_cycle.anm`, `marion_death_cutter_in.anm`, `marion_death_cutter_out.anm`, `marion_death_marion_cycle.anm`, `marion_death_marion_in.anm`, `marion_bring_by_ventilop.anm`, `marion_walk.anm`. These are filenames, not verified semantic descriptions.

## 3. Version history and meaning

| Version | Method | Outcome / limitation |
| --- | --- | --- |
| v6 | OCLF reference with morph targets | High-fidelity animation reference, not editable as a conventional skeletal rig. |
| v7 | 58 independent rigid cluster fits | Mostly accurate; two-vertex clusters caused large outliers. |
| v7.1 | Improved small-cluster orientation fit | Near-exact v6 vertex positions on tested frames. Preferred deformation baseline. |
| v8 | 27 anatomical controls over 58 cluster rig | Control hierarchy added; deformation still follows 58 clusters. |
| v9 | 27 animated joints, rigid influence | Functional, but substantially less accurate. |
| v9.1 | Up to 4 skinning influences/vertex | Better than v9 on most tested frames. |
| v9.2 | Alternating joint-transform and weight optimization | Further reduced RMS; last accepted refinement reached 0.01345215 global RMS. |

Do not describe v8 as a true 27-joint deformation solution, nor v9.2 as a faithful reconstruction of the original engine's skinning weights.

## 4. Numeric evidence

### Initial v7 outlier diagnostic

For 2,622 compared UV-split vertices: v7 frame 10 RMS **0.0184706301**, frame 20 **0.037358454**, frame 30 **0.0206937849**, frame 39 **0.00173972554**. Worst outliers included two-vertex wrist clusters (LF_WRIST clusters 33/35, RT_WRIST 45). This motivated v7.1.

### RMS by frame relative to v6

| Frame | v9 rigid | v9.1 weighted | v9.2 initial | v9.2 refined (6 more rounds) | v9.2 final accepted refinement |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 0 | ~0 | ~0 | ~0 | ~0 | 0.000000854 |
| 10 | 0.162316 | 0.071353 | 0.031150 | 0.019229 | **0.01583849** |
| 20 | 0.226438 | 0.076521 | 0.034744 | 0.017138 | **0.01361535** |
| 30 | 0.111200 | 0.068147 | 0.031504 | 0.020238 | **0.01604126** |
| 39 | 0.010126 | 0.012579 | 0.006529 | 0.003851 | **0.00323911** |

Reference v7.1 RMS on frames 10/20/30/39 was about **4.5–4.9e-7**, and v8 about **3.3–3.9e-6**. Thus the simplified 27-joint solution is still orders of magnitude less exact than the 58-cluster baseline.

### Global v9.2 optimization history

- v9.1 starting RMS: **0.0627525001**.
- First 2 v9.2 rounds: **0.0379271225**, **0.0290403633**.
- Six additional rounds: **0.0247922661**, **0.0220018219**, **0.0199949216**, **0.0189743870**, **0.0178671469**, **0.0169034135**.
- Final refinement requested as ten rounds: accepted **7** more rounds, reaching **0.0134521507**. Attempted round 8 would have increased RMS to **0.0136646153**, so it was rejected and the optimizer stopped. **Do not report ten accepted rounds.**
- Final artifact: `models/marion_walk_v9_2_refined10.glb`, approximately 2.14 MB, 27 joints, 18 mesh primitives, one animation. Structural GLB validation passed; independent Blender visual verification was still pending when reported.

Fitted per-frame RMS and independent GLB comparisons agreed closely in earlier v9.2 runs. All distances use GLB coordinate units and include UV-split vertices.

## 5. Commands to reproduce / inspect

```powershell
# First 27-joint approximation
python scripts\outcast_amh_v9_glb.py --v6 models\marion_walk_v6_oclf.glb `
  --v7 models\marion_walk_v7_1_skeleton.glb `
  --hierarchy models\marion_hierarchy_raw.json `
  -o models\marion_walk_v9_skeleton.glb

# Optimize weights
python scripts\outcast_amh_v9_1_weights.py --v6 models\marion_walk_v6_oclf.glb `
  --v9 models\marion_walk_v9_skeleton.glb --max-influences 4 `
  -o models\marion_walk_v9_1_weighted.glb

# Alternating optimization
python scripts\outcast_amh_v9_2.py --v6 models\marion_walk_v6_oclf.glb `
  --v9 models\marion_walk_v9_1_weighted.glb `
  --rounds 2 --joint-passes 3 --max-influences 4 `
  -o models\marion_walk_v9_2_optimized.glb

# Check exported vertex positions
python scripts\compare_v6_v7_vertices.py --v6 models\marion_walk_v6_oclf.glb `
  --v7 models\marion_walk_v9_2_refined10.glb --frames 0 10 20 30 39
```

The final 7 accepted refinement rounds were run in a standalone reconstructed optimizer (`refine10.py`) because the original script was not available in that execution environment. It used the uploaded walk-v6 and v9.2-refined GLBs. The final GLB is a real generated artifact, not a simulated result.

## 6. Blender rendering

- Import `marion_walk_v9_2_refined10.glb` using glTF 2.0 in Blender 4.5 LTS.
- Inspect head, hands, elbows, hips, knees and feet over frames 0, 10, 20, 30, 39. A low RMS does not guarantee perfect visual deformation.
- `scripts/render_outcast_animation.py` is a Blender `bpy` script: imports the GLB, samples all evaluated mesh frames for bounds, sets an orthographic camera and three area lights, and renders H.264 in an MPEG-4 container to `renders/marion_walk_v9_2.mp4` at 1280x720, 25 FPS, frames 0–39.
- Blender 4.5 importer initially failed with `AttributeError: 'Context' object has no attribute 'object'` after `read_factory_settings(use_empty=True)`. Workaround: delete objects and create a temporary active cube before glTF import; remove it after import.
- Camera initially clipped the character. The script's `ortho_scale` safety factor was increased from 1.4 to 2.3. This is a pragmatic margin, not a mathematically guaranteed fit. Verify the camera view at all frames before rendering.
- The render script clears the current scene. Save Blender work before execution. FPS 25 is a chosen output setting, not a verified original animation rate.

## 7. Remaining uncertainties and next research

1. Exact original Outcast bone/cluster semantics, joint pivots and weighting remain unproven.
2. v9.2 optimization may be overfit to Marion walk; validate on running/dancing and other characters before generalizing.
3. Some material/BTM references must be resolved from AMH texture manifests rather than guessed by character name.
4. Other formats (LND, MSH, RBT, additional animation structures) remain exploratory.
5. The planned repository migration, archival of old scripts and GitHub-ready reorganization were postponed. Avoid deleting versioned working scripts until validated.

**Milestone decision:** AMH-to-GLB research is sufficiently advanced to move on; preserve v6, v7.1/v8 and v9.2 artifacts as separate baselines rather than replacing them with a single 'best' exporter.
