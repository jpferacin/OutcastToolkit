# Non-destructive GitHub staging for OutcastToolkit.
# Run from C:\Repos\OutcastTools; source files remain untouched.
$ErrorActionPreference = 'Stop'
$Source = $PSScriptRoot
$Destination = Join-Path $Source 'OutcastToolkit-git'
if (Test-Path -LiteralPath $Destination) { throw "Destination already exists: $Destination. Move or remove it manually before retrying." }

# Source filename -> public filename. Keep both only when the names differ in purpose.

$Rename = [ordered]@{
 'outcast_pak_v2.py' = 'outcast_pak.py'
 'outcast_sfx.py' = 'outcast_sfx.py'
 'outcast_btm_v3.py' = 'outcast_btm.py'
 'outcast_msh_v2.py' = 'outcast_msh.py'
 'outcast_lnd.py' = 'outcast_lnd.py'
 'outcast_amh_v6_glb.py' = 'outcast_amh_glb.py'
 'outcast_amh_v9_1_weights.py' = 'outcast_amh_weights.py'
 'outcast_amh_v9_2.py' = 'outcast_amh_optimize.py'
 'compare_v6_v7_vertices.py' = 'outcast_glb_compare.py'
 'validate_outcast_glb.py' = 'outcast_glb_validate.py'
 'render_outcast_animation.py' = 'render_outcast_animation.py'
}
# Some published scripts import other project modules. Include them under their original
# names unless verified safe to rename. This avoids breaking Python imports.
$Helpers = @(
    'outcast_amh.py',
    'outcast_amh_v3.py',
    'outcast_amh_v6.py',
    'outcast_v6_from_matrix_check.py',
    'outcast_v6_ocmath.py',
    'outcast_v6_xmath.py',
    'outcast_v6_skinning_corrected.py',
    'outcast_amh_v7_1_glb.py',
    'outcast_amh_v8_glb.py',
    'outcast_amh_v9_glb.py'
)
$Docs = @('README.md','OUTCAST_RESEARCH_HANDOFF.md','requirements.txt')
foreach ($doc in $Docs) { if (-not (Test-Path -LiteralPath (Join-Path $Source $doc))) { throw "Missing required file: $doc" } }
$Selected = [ordered]@{}
foreach ($old in $Rename.Keys) {
 $path = Join-Path (Join-Path $Source 'scripts') $old
 if (Test-Path -LiteralPath $path) { $Selected[$old] = $Rename[$old] }
 else { Write-Warning "Skipping missing script: $old" }
}
foreach ($old in $Helpers) {
 $path = Join-Path (Join-Path $Source 'scripts') $old
 if ((Test-Path -LiteralPath $path) -and (-not $Selected.Contains($old))) { $Selected[$old] = $old }
}
if ($Selected.Count -eq 0) { throw 'No scripts found. Check the source scripts directory.' }
$targets = @($Selected.Values)
if ((@($targets | Select-Object -Unique)).Count -ne $targets.Count) { throw 'Duplicate destination filename in mapping.' }
New-Item -ItemType Directory -Path (Join-Path $Destination 'scripts') -Force | Out-Null
foreach ($doc in $Docs) { Copy-Item -LiteralPath (Join-Path $Source $doc) -Destination (Join-Path $Destination $doc) }
foreach ($old in $Selected.Keys) {
 Copy-Item -LiteralPath (Join-Path (Join-Path $Source 'scripts') $old) -Destination (Join-Path (Join-Path $Destination 'scripts') $Selected[$old])
 Write-Host "$old -> $($Selected[$old])"
}
# Rewrite only imports of explicitly renamed Python modules (not arbitrary strings).
$moduleMap = @{}
foreach ($old in $Rename.Keys) {
 if ($Selected.Contains($old) -and ($old -ne $Rename[$old])) {
  $moduleMap[[IO.Path]::GetFileNameWithoutExtension($old)] = [IO.Path]::GetFileNameWithoutExtension($Rename[$old])
 }
}
foreach ($file in (Get-ChildItem -LiteralPath (Join-Path $Destination 'scripts') -Filter '*.py' -File)) {
 $text = [IO.File]::ReadAllText($file.FullName)
 foreach ($oldModule in $moduleMap.Keys) {
  $newModule = $moduleMap[$oldModule]
  $escaped = [regex]::Escape($oldModule)
  $text = [regex]::Replace($text, "(?m)^(\s*(?:from|import)\s+)$escaped(?=\s|\.|$)", ('$1' + $newModule))
  $text = [regex]::Replace($text, "(?m)(\bfrom\s+)$escaped(?=\s+import\b)", ('$1' + $newModule))
 }
 [IO.File]::WriteAllText($file.FullName, $text, [Text.UTF8Encoding]::new($false))
}
$ignore = @'
.venv/
venv/
__pycache__/
*.py[cod]
*.pak
*.amh
*.anm
*.btm
*.sfx
*.glb
*.gltf
*.obj
*.mtl
*.wav
*.png
*.jpg
*.jpeg
*.mp4
*.csv
*.blend
*.blend1
*.extracted/
models/
renders/
*.log
'@
Set-Content -LiteralPath (Join-Path $Destination '.gitignore') -Value $ignore -Encoding utf8
Copy-Item -LiteralPath $PSCommandPath -Destination (Join-Path $Destination 'prepare_outcast_toolkit.ps1')
Write-Host "Staged $($Selected.Count) scripts in $Destination"
Write-Warning 'Review imports, CLI commands and README names before git push. No Git commands were run.'
