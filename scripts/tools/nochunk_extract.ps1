# Read-only extraction of game files via MHWNoChunk 3.0.1 (reflection, no GUI). Nothing in the game folder is changed.
# Usage: powershell -NoProfile -ExecutionPolicy Bypass -File nochunk_extract.ps1 -Pattern '<regex on \path\in\chunk>' -Out <dir>
#        [-ChunkDir <...\Monster Hunter World\chunk>] [-ToolDir <folder with MHWNoChunk.exe>]
# ChunkDir / ToolDir default to env MHWKK_CHUNK_DIR / MHWKK_NOCHUNK_DIR, then kkport.json (mhw_chunk_dir / mhwnochunk_dir)
# in the current folder. MHWNoChunk is not part of this skill: download it from its own release page.
# Chunks are processed in numeric order, so files from later chunks (patches) overwrite earlier ones.
param([Parameter(Mandatory)][string]$Pattern, [Parameter(Mandatory)][string]$Out,
      [string]$ChunkDir = '', [string]$ToolDir = '')
$cfg = $null
if (Test-Path -LiteralPath 'kkport.json') { $cfg = Get-Content -Raw -Encoding UTF8 'kkport.json' | ConvertFrom-Json }
if (-not $ChunkDir) { $ChunkDir = if ($env:MHWKK_CHUNK_DIR) { $env:MHWKK_CHUNK_DIR } elseif ($cfg) { $cfg.mhw_chunk_dir } else { '' } }
if (-not $ToolDir) { $ToolDir = if ($env:MHWKK_NOCHUNK_DIR) { $env:MHWKK_NOCHUNK_DIR } elseif ($cfg) { $cfg.mhwnochunk_dir } else { '' } }
if (-not $ChunkDir -or -not (Test-Path -LiteralPath $ChunkDir)) { throw "chunk folder not set or missing: '$ChunkDir' (set -ChunkDir, MHWKK_CHUNK_DIR or kkport.json mhw_chunk_dir)" }
if (-not $ToolDir -or -not (Test-Path -LiteralPath (Join-Path $ToolDir 'MHWNoChunk.exe'))) { throw "MHWNoChunk.exe not found in '$ToolDir' (set -ToolDir, MHWKK_NOCHUNK_DIR or kkport.json mhwnochunk_dir)" }
$ErrorActionPreference = 'Stop'
$Out = [IO.Path]::GetFullPath($Out)
New-Item -ItemType Directory -Force -Path $Out | Out-Null
$toolDir = [IO.Path]::GetFullPath($ToolDir)
Set-Location -LiteralPath $toolDir; [Environment]::CurrentDirectory = $toolDir
Add-Type -AssemblyName PresentationFramework
foreach ($d in @('MaterialDesignColors.dll','MaterialDesignThemes.Wpf.dll','SharpGL.dll','SevenZip.dll')) { [void][Reflection.Assembly]::LoadFrom((Join-Path $toolDir $d)) }
$asm = [Reflection.Assembly]::LoadFrom((Join-Path $toolDir 'MHWNoChunk.exe'))
$app = $asm.CreateInstance('MHWNoChunk.App'); $app.InitializeComponent()
$window = $asm.CreateInstance('MHWNoChunk.MainWindow')
$bf = [Reflection.BindingFlags]'NonPublic,Public,Instance'
$mainChunkField = $asm.GetType('MHWNoChunk.MainWindow').GetField('mainChunk', $bf)
$nodeType = $asm.GetType('MHWNoChunk.FileNode', $true)
$listType = [System.Collections.Generic.List[object]].GetGenericTypeDefinition().MakeGenericType(@($nodeType))
$log = New-Object System.Collections.Generic.List[string]
function Walk($n) { if ($n.IsFile) { if ($n.EntireName -match $Pattern) { $script:hits.Add($n) } } else { foreach ($c in $n.Childern) { Walk $c } } }
$chunks = Get-ChildItem (Join-Path $ChunkDir 'chunkG*.bin') | Sort-Object { [int]($_.BaseName -replace '\D','') }
foreach ($cf in $chunks) {
  $chunk = $asm.CreateInstance('MHWNoChunk.Chunk')
  $parsed = $chunk.AnalyzeChunk($cf.FullName, $window, [Activator]::CreateInstance($listType))
  $mainChunkField.SetValue($window, $chunk)
  $script:hits = New-Object System.Collections.Generic.List[object]
  foreach ($r in $parsed) { Walk $r }
  foreach ($h in $script:hits) {
    $dst = Join-Path $Out $h.EntireName.TrimStart('\')
    New-Item -ItemType Directory -Force -Path (Split-Path $dst) | Out-Null
    [IO.File]::WriteAllBytes($dst, $chunk.GetFileData($h))
    $log.Add("$($cf.BaseName)`t$($h.Size)`t$($h.EntireName)")
  }
}
[IO.File]::WriteAllLines((Join-Path $Out 'extract_log.txt'), $log)
"EXTRACTED $($log.Count) entries -> $Out"
$window.Close(); $app.Shutdown()
