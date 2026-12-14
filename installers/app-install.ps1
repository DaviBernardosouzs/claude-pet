# Instalador do pacote autonomo do claude-pet (Windows, PowerShell 5.1+): NAO precisa de Python.
#   .\install-windows.ps1 [-Yes] [-NoClaude] [-NoLaunch]
param([switch]$Yes, [switch]$NoClaude, [switch]$NoLaunch)
$ErrorActionPreference = "Stop"
$Pack = Join-Path $PSScriptRoot "claude-pet"
$Data = Join-Path $env:LOCALAPPDATA "claude-pet"
$App = Join-Path $Data "app"
function Say($t) { Write-Host "`n==> $t" -ForegroundColor Cyan }
function Ask($q) { if ($Yes) { return $true }; $r = Read-Host "$q [S/n]"; return ($r -eq "" -or $r -match "^[sSyY]") }
if (-not (Test-Path (Join-Path $Pack "claude-pet.exe"))) { Write-Host "Nao encontrei a pasta claude-pet ao lado deste instalador."; exit 1 }

Say "claude-pet: instalando para Windows"
Say "Copiando o app para $App"
New-Item -ItemType Directory -Force -Path $Data | Out-Null
if (Test-Path $App) {
  try { & (Join-Path $App "claude-pet.exe") uninstall-hooks *> $null } catch { }
  Get-Process claude-pet, claude-pet-gui -ErrorAction SilentlyContinue | Stop-Process -Force
  Start-Sleep -Seconds 1
  Remove-Item -Recurse -Force $App
}
Copy-Item -Recurse -Force $Pack $App
$pet = Join-Path $App "claude-pet.exe"
$petGui = Join-Path $App "claude-pet-gui.exe"
if (($env:Path -split ";") -notcontains $App) {          # deixa o comando `claude-pet` disponivel no PowerShell/cmd
  [Environment]::SetEnvironmentVariable("Path", ([Environment]::GetEnvironmentVariable("Path", "User") + ";" + $App), "User")
  $env:Path += ";$App"
}

if (-not (Get-Command claude -ErrorAction SilentlyContinue)) {
  Write-Host "O Claude Code nao esta instalado."
  if ((-not $NoClaude) -and (Ask "Instalar o Claude Code agora (instalador oficial: claude.ai/install.ps1)?")) {
    Invoke-RestMethod https://claude.ai/install.ps1 | Invoke-Expression
    $env:Path += ";" + (Join-Path $env:USERPROFILE ".local\bin")
  } else {
    Write-Host "Sem o Claude Code o pet abre, mas o chat so funciona depois de instalar (veja: claude-pet doctor)."
  }
}

Say "Conectando ao seu Claude Code"
& $pet install
Say "Diagnostico"
try { & $pet doctor } catch { }
if ((Get-Command claude -ErrorAction SilentlyContinue)) {
  & claude auth status *> $null
  if ($LASTEXITCODE -ne 0) { Write-Host "`nVoce ainda nao entrou na sua conta: o pet abre um assistente e faz o login (ou rode: claude auth login)." }
}
if (-not $NoLaunch) { Say "Abrindo o pet"; Start-Process -FilePath $petGui -WindowStyle Hidden }
Say "Pronto. Para desinstalar: claude-pet uninstall"
