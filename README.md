# OutcastToolkit

Unofficial research toolkit for exploring and converting resources from **Outcast (1999)**. No original game assets are included.

## Installation

Install Python 3.11+ and optionally Blender for GLB inspection. From the repository root in PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
```

The dependency list should include `numpy`, `scipy`, `Pillow` and `pwexplode==1.0b0`. Blender scripts run inside Blender's own Python environment.

## Tools

Run commands from the repository root. Use `python scripts/<name>.py --help` for arguments.

| Script | Purpose |
| --- | --- |
| `outcast_pak.py` | List and extract PAK archives using PKWARE decompression. |
| `outcast_sfx.py` | Convert or inspect SFX audio resources. |
| `outcast_btm.py` | Convert BTM textures to PNG. |
| `outcast_msh.py` | Export static MSH meshes to OBJ/MTL. |
| `outcast_lnd.py` | Inspect landscape LND data. |
| `outcast_amh.py` | Parse AMH model data. |
| `outcast_amh_glb.py` | Export AMH + ANM animation as GLB morph targets. |
| `outcast_amh_weights.py` | Experimental weighted skinning optimization. |
| `outcast_amh_optimize.py` | Experimental joint and weight refinement. |
| `outcast_glb_compare.py` | Compare animated GLB vertex positions. |
| `outcast_glb_validate.py` | Inspect GLB structure. |

Some internal research helpers retain historical version names because other scripts import them. See `OUTCAST_RESEARCH_HANDOFF.md` for the development history.

### Examples

```powershell
python scripts/outcast_pak.py list path/to/archive.pak
python scripts/outcast_pak.py extract path/to/archive.pak -o extracted
python scripts/outcast_btm.py path/to/texture.btm -o png
python scripts/outcast_msh.py path/to/mesh.msh -o mesh.obj
python scripts/outcast_amh_glb.py path/to/model.amh --animation path/to/walk.anm -o model.glb
```

## Interactive HTML viewer

The `viewer/` folder contains a browser-based viewer for inspecting experimental flat terrain / texture data. Open `viewer/index.html` in a browser after copying the existing viewer HTML into that location.

- `viewer/assets/sample_sky.png`: **synthetic**, generated demonstration sky texture.
- `viewer/assets/sample_terrain.png`: **synthetic**, generated demonstration terrain texture.
- `viewer/css/` and `viewer/js/`: reserved for separating embedded CSS and JavaScript later.

These images are **not** original Outcast textures and may not match the original game's palette or mapping. The existing viewer may require user-selected input files; merely placing PNGs in `assets/` does not guarantee they are loaded automatically.

**Visual in this file was generated with Microsoft Copilot.**

## Obtaining game data

The Outcast (1999) demo is available through Abandonware France; obtain game files from a legitimate source. Game resources, including converted originals, are not redistributed in this repository.

## Research status

AMH-to-GLB conversion has been explored using morph-target and skeletal approaches. The 27-joint weighted rig is experimental and less numerically exact than the morph-target reference. See `OUTCAST_RESEARCH_HANDOFF.md` for findings and limitations.

## Publishing

Before pushing, inspect `git status`, ensure there are no original game resources, and review the repository license and third-party dependencies.
