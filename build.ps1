$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$srcDir = Join-Path $PSScriptRoot 'src'
$testsDir = Join-Path $PSScriptRoot 'tests'
$buildDir = Join-Path $PSScriptRoot 'build'
$releaseDir = Join-Path $PSScriptRoot 'release'
New-Item -ItemType Directory -Path $buildDir, $releaseDir -Force | Out-Null

# 1. Run all unit tests
$env:PYTHONPATH = $srcDir
python -m unittest discover -s $testsDir -p 'test_*.py' -v
if ($LASTEXITCODE -ne 0) { throw 'Unit tests failed' }

# 2. Build standalone Windows EXE
$iconPath = Join-Path $srcDir 'assets\app.ico'
$manifestPath = Join-Path $srcDir 'assets\app.manifest'
$versionPath = Join-Path $srcDir 'assets\version_info.txt'
$exeName = '内网寻踪_v1.5.0_win64'

python -m PyInstaller --noconfirm --clean --onefile --windowed `
  --paths $srcDir `
  --manifest $manifestPath `
  --version-file $versionPath `
  --icon $iconPath `
  --add-data "$iconPath;." `
  --exclude-module numpy --exclude-module scipy --exclude-module pandas `
  --exclude-module matplotlib --exclude-module IPython --exclude-module jupyter `
  --name $exeName `
  --distpath $releaseDir `
  --workpath $buildDir `
  --specpath $buildDir `
  (Join-Path $srcDir 'lan_launcher.py')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed' }

# 3. Refresh Windows Explorer shell icon cache
python -c "import ctypes; ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)"
if (Get-Command ie4uinit.exe -ErrorAction SilentlyContinue) {
  Start-Process -FilePath ie4uinit.exe -ArgumentList '-show' -WindowStyle Hidden -Wait -ErrorAction SilentlyContinue
}

# 4. Packaged binary smoke test (GUI + rendering + tray hide/restore)
$exePath = Join-Path $releaseDir "$exeName.exe"
$reportPath = Join-Path $buildDir 'packaged-smoke.json'
Remove-Item -LiteralPath $reportPath -ErrorAction SilentlyContinue
$smoke = Start-Process -FilePath $exePath -ArgumentList '--self-test', '--tray-check', '--report', $reportPath -Wait -PassThru
if ($smoke.ExitCode -ne 0 -or -not (Test-Path -LiteralPath $reportPath)) { throw 'Packaged smoke test failed' }
Get-Content -LiteralPath $reportPath -Encoding UTF8

# 5. Generate SHA256 checksum for GitHub Release notes (UTF-8 without BOM for Chinese filename)
$hash = (Get-FileHash -LiteralPath $exePath -Algorithm SHA256).Hash.ToLowerInvariant()
$sumPath = Join-Path $releaseDir 'SHA256SUMS.txt'
[System.IO.File]::WriteAllText($sumPath, "$hash  $exeName.exe`n", [System.Text.UTF8Encoding]::new($false))
Write-Host "`nRelease binary ready: $exePath"
Write-Host "SHA256: $hash"
