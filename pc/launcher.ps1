$ExeDir = $env:MANGA_EXE_DIR
try { [Console]::OutputEncoding = [System.Text.Encoding]::UTF8 } catch {}
$env:PYTHONUTF8 = '1'
$Repo = 'amirwolf5122/Manga-AutoTranslate'
if ($ExeDir -and (Test-Path (Join-Path $ExeDir 'manga_app.py'))) {
    $App = $ExeDir
} else {
    $App = Join-Path $env:LOCALAPPDATA 'MangaTranslator'
}
Write-Host "[i] Manga Translator - $App"

# --- app files: only the 4 the app really needs. manga.py is a
# self-healing loader (downloads manga_sections/ itself); fonts and
# engine deps install at runtime. No full-repo zip, ever.
$mirrors = @(
    "https://raw.githubusercontent.com/$Repo/main/",
    "https://gh-proxy.com/raw.githubusercontent.com/$Repo/main/",
    "https://cdn.jsdelivr.net/gh/$Repo@main/"
)
$appFiles = 'manga.py', 'manga_app.py', 'requirements.txt', 'VERSION'
$mark = @{
    'manga.py'        = 'APP_VER'
    'manga_app.py'    = 'def run_web'
    'requirements.txt' = 'numpy'
    'VERSION'         = 'versionCode'
}

function Get-LocalVer($app) {
    try {
        $p = Join-Path $app 'VERSION'
        if (Test-Path $p) {
            foreach ($ln in Get-Content $p) {
                if ($ln -match '^versionCode\s*=\s*(\d+)') { return [int]$Matches[1] }
            }
        }
    } catch {}
    return 0
}
function Get-RemoteVer() {
    foreach ($m in $mirrors) {
        try {
            $tmp = Join-Path $env:TEMP ('manga_ver_' + [guid]::NewGuid().ToString('N') + '.txt')
            Invoke-WebRequest -UseBasicParsing -TimeoutSec 25 -OutFile $tmp ($m + 'VERSION')
            $code = 0
            foreach ($ln in Get-Content $tmp) {
                if ($ln -match '^versionCode\s*=\s*(\d+)') { $code = [int]$Matches[1]; break }
            }
            Remove-Item $tmp -Force -ErrorAction SilentlyContinue
            if ($code -gt 0) { return $code }
        } catch {}
    }
    return 0
}

$needFiles = -not (Test-Path (Join-Path $App 'manga.py'))
if (-not $needFiles) {
    # one tiny VERSION check - download only when a new version exists
    $remoteVer = Get-RemoteVer
    if ($remoteVer -gt (Get-LocalVer $App)) {
        Write-Host '[i] New version available - updating app files...'
        $needFiles = $true
    }
}
if ($needFiles) {
    if (-not (Test-Path (Join-Path $App 'manga.py'))) {
        Write-Host '[*] First run - downloading only the required files...'
    }
    New-Item -ItemType Directory -Force -Path $App | Out-Null
    $okAll = $true
    foreach ($f in $appFiles) {
        $dst = Join-Path $App $f
        $done = $false
        foreach ($m in $mirrors) {
            $tmp = "$dst.tmp_dl"
            try {
                Invoke-WebRequest -UseBasicParsing -TimeoutSec 180 -OutFile $tmp ($m + $f)
                $raw = ''
                if (Test-Path $tmp) { $raw = [string](Get-Content $tmp -Raw -ErrorAction SilentlyContinue) }
                if ($raw.Length -gt 16 -and $raw.Contains($mark[$f])) {
                    Move-Item -Force $tmp $dst
                    $done = $true
                    break
                }
            } catch {}
            Remove-Item $tmp -Force -ErrorAction SilentlyContinue
        }
        if (-not $done -and -not (Test-Path $dst)) { $okAll = $false }
    }
    if (-not $okAll -or -not (Test-Path (Join-Path $App 'manga.py'))) {
        Write-Host '[X] Download failed - check internet/proxy and run again.'
        try { Read-Host 'Press Enter to close' } catch {}
        exit 1
    }
    Write-Host '[OK] app files installed.'
}

Set-Location $App

# --- pick a normal CPython (>= 3.9, NOT free-threaded 3.13t/3.14t:
# no binary wheels -> pip tries a source build -> fails without MSVC).
function Test-Py($exe, $pre) {
    if (-not $exe) { return $false }
    try {
        $null = & $exe @pre -c "import sys,sysconfig; sys.exit(0 if (sys.version_info >= (3,9) and not sysconfig.get_config_var('Py_GIL_DISABLED')) else 1)" 2>$null
        return ($LASTEXITCODE -eq 0)
    } catch { return $false }
}

$pyExe = $null
$pyPre = @()
if (Get-Command py -ErrorAction SilentlyContinue) {
    foreach ($v in '3.13', '3.12', '3.11', '3.10') {
        if (Test-Py 'py' @("-$v")) { $pyExe = 'py'; $pyPre = @("-$v"); break }
    }
    if (-not $pyExe -and (Test-Py 'py' @())) { $pyExe = 'py' }
}
if (-not $pyExe -and (Get-Command python -ErrorAction SilentlyContinue)) {
    if (Test-Py 'python' @()) { $pyExe = 'python' }
}
if (-not $pyExe) {
    $cands = @()
    foreach ($root in $env:LOCALAPPDATA, ${env:ProgramFiles}) {
        foreach ($v in 'Python313', 'Python312', 'Python311') {
            if ($root) { $cands += (Join-Path $root "Programs\Python\$v\python.exe") }
        }
    }
    foreach ($root in $env:ProgramFiles, ${env:ProgramFiles(X86)}) {
        foreach ($v in 'Python313', 'Python312', 'Python311') {
            if ($root) { $cands += (Join-Path $root "$v\python.exe") }
        }
    }
    foreach ($cand in $cands) {
        if (Test-Path $cand) {
            if (Test-Py $cand @()) { $pyExe = $cand; break }
        }
    }
}
if (-not $pyExe) {
    Write-Host '[!] Only a free-threaded or too-old Python was found.'
    Write-Host '[*] Installing standard Python 3.12 with winget...'
    try {
        winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
    } catch {}
    if (Test-Py 'py' @('-3.12')) { $pyExe = 'py'; $pyPre = @('-3.12') }
    elseif (Test-Py 'py' @()) { $pyExe = 'py' }
    elseif (Test-Py 'python' @()) { $pyExe = 'python' }
}
if (-not $pyExe) {
    Write-Host '[X] No suitable Python (3.9+ standard build) found.'
    Write-Host '    Install Python 3.12 from python.org (NOT the "t" free-threaded build) and run again.'
    try { Read-Host 'Press Enter to close' } catch {}
    exit 1
}

# --- deps: only what the UI itself needs to start. The engine installs
# the rest at runtime. Wheels only - never a source build (no MSVC needed).
$null = & $pyExe @pyPre -c 'import gradio' 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host '[i] Installing packages - first run only...'
    & $pyExe @pyPre -m pip install -q --prefer-binary gradio
}
$null = & $pyExe @pyPre -c 'import cv2' 2>$null
if ($LASTEXITCODE -ne 0) {
    & $pyExe @pyPre -m pip install -q --only-binary=:all: opencv-python-headless pillow numpy
}
$null = & $pyExe @pyPre -c 'import cv2' 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Host '[X] cv2 failed to install - see messages above.'
    try { Read-Host 'Press Enter to close' } catch {}
    exit 1
}

# --- run the app window directly (desktop mode).
$null = & $pyExe @pyPre -c 'import tkinter' 2>$null
if ($LASTEXITCODE -eq 0) {
    Write-Host '[i] Desktop mode...'
    & $pyExe @pyPre manga_app.py --desktop
    Write-Host ''
    Write-Host '[i] App closed.'
} else {
    Write-Host '[i] Web UI: http://127.0.0.1:7860 - Ctrl+C to stop.'
    while ($true) {
        & $pyExe @pyPre -u manga_app.py --web
        Write-Host '[!] Server exited - restart in 3 seconds...'
        Start-Sleep -Seconds 3
    }
}
