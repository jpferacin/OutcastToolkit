# OutcastToolkit

Experimental Python tools for inspecting and converting assets from **Outcast (1999)**. This repository is a reverse-engineering research project, not an official game SDK. The tools operate on files extracted from a legitimately obtained copy of the game; game assets are not distributed here.

## Current status (28 December 2026)

- PAK extraction, PKWARE/Explode decompression, SFX-to-WAV, BTM-to-PNG, and exploratory LND/MSH/RBT tooling have been investigated.
- **AMH character mesh to OBJ/MTL and animated GLB is working for Marion.** Material and PNG texture linking has been exercised.
- A high-fidelity **v6 morph-target GLB** serves as the reference animation; **v7.1** fits 58 animated cluster bones; **v8** adds a 27-joint control hierarchy while retaining cluster deformation.
- **v9.2** produces a *simplified 27-joint animated skin* with up to four influences per vertex. It is usable, but does **not** reproduce v6 as accurately as v7.1.
- Blender 4.5 LTS was used to inspect the result. A separate Blender render script prepares a camera, lighting, and MP4 export; its final framing/render needs local visual confirmation.

## Obtaining sample Outcast data

The project does **not** bundle copyrighted game files. For a publicly listed sample, see **[Outcast (1999) on Abandonware France](https://www.abandonware-france.org/ltf_abandon/ltf_jeu.php?id=1918&fic=liens)**. The page lists a downloadable **demo** of Outcast, including an automatic demo package and a `.7z` demo archive. The demo is a practical starting point for exploring game assets, but its contents may differ from the full release and it may not contain every `.pak`, `.amh` or `.anm` referenced in our research.

After obtaining the demo, locate any included `.pak` archives and extract them into your local workspace using the repository's PAK tools. Do not commit the game archives, extracted assets, or converted proprietary textures/models to a public repository. Follow the rights holder's terms; Abandonware France notes that copyright remains with the owners.

## Working environment

- Windows PowerShell, Python virtual environment (`.venv`), Blender 4.5 LTS.
- Example project directory: `C:\Repos\OutcastTools`.
- Commands below are run from the repository root, except Blender scripts, which use Blender's bundled Python.

## Installation (Windows / PowerShell)

Install **Python 3.11 or newer** and optionally **Blender 4.5 LTS** for GLB inspection and MP4 rendering. In a new PowerShell window, from the project root:

```powershell
cd C:\Repos\OutcastTools
py -3 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

If PowerShell blocks activation, run `.\.venv\Scripts\python.exe -m pip install -r requirements.txt` and use that Python executable for commands. `requirements.txt` is a **starter dependency list**, not yet a fully verified lockfile for every experimental script. Blender scripts using `bpy` must run inside Blender's **Scripting** workspace, not this venv.

## Selected scripts

These are the **allowlisted source files** intended for the first Git staging folder; older experiments are deliberately left in the working tree. Verify each script exists locally before staging.

| Script (`scripts/`) | Purpose |
| --- | --- |
| `outcast_pak_v2.py` | Extract Outcast PAK archives, including decompression work. |
| `outcast_sfx.py` | Convert game SFX audio to WAV. |
| `outcast_btm_v3.py` | Convert BTM texture images to PNG. |
| `outcast_msh_v2.py` | Experimental MSH mesh conversion. |
| `outcast_lnd.py` | Experimental landscape/LND inspection. |
| `outcast_rbt.py` | Experimental RBT asset inspection. |
| `outcast_amh.py` | Static AMH mesh to OBJ/MTL and texture manifest. |
| `outcast_amh_v6_glb.py` | High-fidelity morph-target animated GLB reference. |
| `outcast_amh_v7_1_glb.py` | Fit the 58-cluster skeletal GLB. |
| `outcast_amh_v8_glb.py` | Add the anatomical control hierarchy. |
| `outcast_amh_v9_glb.py` | Fit an initial 27-joint rigid skin. |
| `outcast_amh_v9_1_weights.py` | Optimize multi-bone skinning weights. |
| `outcast_amh_v9_2.py` | Alternate joint transform and weight optimization. |
| `compare_v6_v7_vertices.py` | Compare animated GLB vertex positions and errors. |
| `inspect_amh_hierarchy.py` | Inspect AMH hierarchy information. |
| `audit_v9_joint_merge.py` | Diagnose cluster compatibility for joint merging. |
| `render_outcast_animation.py` | Blender camera/light setup and MP4 rendering. |

## Preparing a GitHub-ready copy

I recommend **OutcastToolkit** as the repository name: it describes a collection of converters and research tools more clearly than `OutcastTools`. The staging folder is named `OutcastToolkit-git` to distinguish it from the working repository.

1. Place `prepare_outcast_toolkit.ps1` in `C:\Repos\OutcastTools` alongside the updated README, research handoff and `requirements.txt`.
2. Review the allowlist inside the PowerShell script and ensure the named Python files are under `scripts/`. Missing optional scripts are reported and skipped; the script refuses to stage if none of the selected Python files exists.
3. From the working root, run:

```powershell
.\prepare_outcast_toolkit.ps1
```

It creates `C:\Repos\OutcastTools\OutcastToolkit-git\` containing **only** selected Python scripts, the two Markdown files, `requirements.txt`, the staging script and `.gitignore`. It refuses to overwrite an existing destination, and it **does not run Git**. It excludes game assets, generated models, archives, caches and virtual environments.

After reviewing the staging folder, initialize and push the repository yourself:

```powershell
cd .\OutcastToolkit-git
git init -b main
git add .
git status
git commit -m "Initial OutcastToolkit source release"
# Add your own GitHub remote before pushing:
# git remote add origin <your-repository-remote>
# git push -u origin main
```

Review `git status` carefully before committing. A future release should audit dependencies, script imports and licenses; the staging script intentionally makes **no** automatic push.

## Relevant directories

```text
scripts/                 Python tools and versioned experiments
models/                  Generated OBJ, MTL, texture manifests, GLB
mesh.pak.extracted/      Extracted character meshes (AMH)
anim.pak.extracted/      Extracted animation data (ANM)
prebump.pak.extracted/   Potential BTM texture source
renders/                 Optional Blender MP4 outputs
```

These directories are examples from the research workspace, not a guarantee that every archive or script is committed. The planned GitHub migration/archival of old scripts was **not run**; do not assume versioned scripts were removed.

## Static AMH export

Inspect options:

```powershell
python scripts\outcast_amh.py --help
```

Example:

```powershell
python scripts\outcast_amh.py mesh.pak.extracted\x_marion.amh -o models\marion_lod0.obj --png-dir models
```

Expected companion outputs include MTL and a texture-reference CSV. Convert matching BTM images to PNG before linking them. Material names are **not** necessarily texture filenames.

## Animated Marion GLB pipeline

The following commands use the historical scripts from the research workspace; keep the versioned filenames until the repository layout is intentionally migrated.

### v6: animation reference

```powershell
python scripts\outcast_amh_v6_glb.py mesh.pak.extracted\x_marion.amh `
  --animation anim.pak.extracted\marion_walk.anm --textures models --step 2 `
  -o models\marion_walk_v6_oclf.glb
```

The Marion walk reference has 40 sampled frames (39 morph targets), 17 embedded PNGs, and 2,622 UV-split vertices in comparison exports. The source mesh was reported as 439 original vertices, 874 triangles, 18 materials, 27 joints and 58 clusters.

### v7.1: fitted 58-cluster skeleton

```powershell
python scripts\outcast_amh_v7_1_glb.py mesh.pak.extracted\x_marion.amh `
  --reference models\marion_walk_v6_oclf.glb `
  -o models\marion_walk_v7_1_skeleton.glb
```

v7.1 corrects ambiguous fits for small/two-vertex clusters. It remains the preferred *skeletal* fidelity baseline.

### v8: anatomical controls

```powershell
python scripts\outcast_amh_v8_glb.py `
  --v7 models\marion_walk_v7_1_skeleton.glb `
  --hierarchy models\marion_hierarchy_raw.json `
  -o models\marion_walk_v8_hierarchy.glb
```

v8 provides a 27-joint hierarchy; deformation is still driven by the 58 animated clusters, so the control bones should not be mistaken for a fully solved 27-bone animation.

### v9 to v9.2: simplified 27-joint skin

```powershell
python scripts\outcast_amh_v9_glb.py --v6 models\marion_walk_v6_oclf.glb `
  --v7 models\marion_walk_v7_1_skeleton.glb `
  --hierarchy models\marion_hierarchy_raw.json `
  -o models\marion_walk_v9_skeleton.glb

python scripts\outcast_amh_v9_1_weights.py --v6 models\marion_walk_v6_oclf.glb `
  --v9 models\marion_walk_v9_skeleton.glb --max-influences 4 `
  -o models\marion_walk_v9_1_weighted.glb

python scripts\outcast_amh_v9_2.py --v6 models\marion_walk_v6_oclf.glb `
  --v9 models\marion_walk_v9_1_weighted.glb `
  --rounds 2 --joint-passes 3 --max-influences 4 `
  -o models\marion_walk_v9_2_optimized.glb
```

Continue optimizing by passing the previous v9.2 GLB as `--v9`. Each round alternates fitting joint transforms and vertex weights; non-improving rounds can be rejected. See the handoff for measured errors and caveats.

### Compare GLBs

```powershell
python scripts\compare_v6_v7_vertices.py `
  --v6 models\marion_walk_v6_oclf.glb `
  --v7 models\marion_walk_v9_2_refined10.glb `
  --frames 0 10 20 30 39
```

Comparison distances are in GLB coordinate units; UV-split vertices are counted separately. Numerical RMS is not a substitute for checking deformations in Blender.

## Blender preview and MP4

1. Import the GLB with **File > Import > glTF 2.0**.
2. Set the animation range to frames 0–39 for Marion walk, then play the timeline.
3. Use `scripts/render_outcast_animation.py` **inside Blender's Scripting editor** (Alt+P), not in `.venv` Python.
4. The script imports the GLB, samples evaluated geometry over the animation, adds an orthographic camera and three area lights, then renders an H.264/MPEG-4 video to `renders/marion_walk_v9_2.mp4`.
5. In Blender 4.5 LTS, an initial glTF importer context error was worked around by creating a temporary active cube before import. The camera `ortho_scale` margin was subsequently increased from 1.4 to 2.3 to avoid clipping the head/feet; check the actual result before relying on batch renders.

The script **clears the current scene**, so save any Blender project first. The 25 FPS setting is a presentation choice, not a confirmed original game frame rate.

## Research and limitations

- This is a reconstruction, not proof of Outcast's exact original skeletal/weighting scheme.
- v6 is the reference for visual/vertex fidelity; v7.1/v8 are very close to v6, whereas v9.2 trades precision for a smaller editable rig.
- Results were measured for Marion walk, not all characters or animations. Test additional ANM files separately.
- For detailed measurements, unresolved format questions, and handoff instructions, see [OUTCAST_RESEARCH_HANDOFF.md](OUTCAST_RESEARCH_HANDOFF.md).
