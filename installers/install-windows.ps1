# Instalador do claude-pet para Windows (PowerShell 5.1+).
#   .\installers\install-windows.ps1 [-Yes] [-NoClaude] [-NoLaunch]
# Instala numa pasta propria (nao mexe no Python do sistema), conecta ao seu Claude Code, liga "iniciar com o Windows" e abre o pet.
param([switch]$Yes, [switch]$NoClaude, [switch]$NoLaunch)
$ErrorActionPreference = "Stop"
$Src = Split-Path -Parent $PSScriptRoot
# Pacote de release: o .whl fica ao lado deste script e e instalado no lugar do codigo-fonte.
$Wheel = Get-ChildItem -Path $PSScriptRoot -Filter "claude_pet-*.whl" -ErrorAction SilentlyContinue | Select-Object -First 1
$Target = if ($Wheel) { $Wheel.FullName } else { $Src }
$Data = Join-Path $env:LOCALAPPDATA "claude-pet"
$Venv = Join-Path $Data "venv"

function Say($t) { Write-Host "`n==> $t" -ForegroundColor Cyan }
function Ask($q) { if ($Yes) { return $true }; $r = Read-Host "$q [S/n]"; return ($r -eq "" -or $r -match "^[sSyY]") }
function Find-Python {
  foreach ($c in @(@("py", "-3.13"), @("py", "-3.12"), @("py", "-3.11"), @("python"), @("python3"))) {
    $exe = $c[0]; if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    $extra = @(); if ($c.Count -gt 1) { $extra = $c[1..($c.Count - 1)] }
    $ok = & $exe @extra -c "import sys; print(int(sys.version_info >= (3, 11)))" 2>$null
    if ($ok -eq "1") { return ,(@($exe) + $extra) }
  }
  return $null
}

Say "claude-pet: instalando para Windows"

# 1) Python 3.11+
$py = Find-Python
if (-not $py) {
  Write-Host "Nao encontrei o Python 3.11 ou mais novo."
  if ((Get-Command winget -ErrorAction SilentlyContinue) -and (Ask "Instalar o Python 3.12 pelo winget (fonte oficial da Microsoft)?")) {
    winget install --id Python.Python.3.12 -e --source winget --accept-package-agreements --accept-source-agreements
    $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
    $py = Find-Python
  }
  if (-not $py) { Write-Host "Instale o Python 3.11+ em https://www.python.org/downloads/ (marque 'Add to PATH') e rode de novo."; exit 1 }
}
$pyExe = $py[0]; $pyArgs = @(); if ($py.Count -gt 1) { $pyArgs = $py[1..($py.Count - 1)] }
Write-Host ("Python: " + (& $pyExe @pyArgs --version))

# 2) pet numa pasta propria
Say "Instalando o claude-pet em $Data"
New-Item -ItemType Directory -Force -Path $Data | Out-Null
& $pyExe @pyArgs -m venv $Venv
$vpy = Join-Path $Venv "Scripts\python.exe"
& $vpy -m pip install --quiet --upgrade pip
Write-Host "Instalando a partir de: $Target"
& $vpy -m pip install --quiet --upgrade $Target
$pet = Join-Path $Venv "Scripts\claude-pet.exe"
$petGui = Join-Path $Venv "Scripts\claude-pet-gui.exe"
$scripts = Join-Path $Venv "Scripts"
if (($env:Path -split ";") -notcontains $scripts) {          # deixa o comando `claude-pet` disponivel no PowerShell/cmd
  [Environment]::SetEnvironmentVariable("Path", ([Environment]::GetEnvironmentVariable("Path", "User") + ";" + $scripts), "User")
  $env:Path += ";$scripts"
}

# 3) Claude Code
if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Write-Host "O Claude Code nao esta instalado."
  if ((-not $NoClaude) -and (Ask "Instalar o Claude Code agora (instalador oficial: claude.ai/install.ps1)?")) {
    Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
    $env:Path += ";" + (Join-Path $env:USERPROFILE ".local\bin")
  } else {
    Write-Host "Sem o Claude Code o pet abre, mas o chat so funciona depois de instalar (veja: claude-pet doctor)."
  }
}

# 4) conecta: hooks no Claude Code, iniciar com o Windows e atalho no Menu Iniciar
Say "Conectando ao seu Claude Code"
& $pet install
Say "Diagnostico"
try { & $pet doctor } catch { }

if ((Get-Command claude -ErrorAction SilentlyContinue)) {
  & claude auth status *> $null
  if ($LASTEXITCODE -ne 0) { Write-Host "`nVoce ainda nao entrou na sua conta: o pet abre um assistente e faz o login (ou rode: claude auth login)." }
}

if (-not $NoLaunch) {
  Say "Abrindo o pet"
  $exe = if (Test-Path $petGui) { $petGui } else { $pet }
  Start-Process -FilePath $exe -WindowStyle Hidden
}
Say "Pronto. Para desinstalar: claude-pet uninstall"
