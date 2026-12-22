# Keep Remote Mods for Dirt Town
#
# When you join a multiplayer game, Dirt Town downloads the host's mods into "remote-mods" and deletes them when the
# game closes, so you download them again every time. This copies each finished download into your "mods" folder, so
# next time the game finds a matching copy and skips the download.
#
# - Nothing is deleted. If your mods folder already has another copy of the same mod, it is moved to the backup folder
#   first:  %APPDATA%\Dirt Town\keep_remote_mods\backup\<date-time>\
# - Mods you list in $ProtectIds below are never replaced (use this for mods you make or edit yourself).
# - It stops on its own when the game closes. Log: %APPDATA%\Dirt Town\keep_remote_mods\keep_remote_mods.log

# Mod ids never to replace, for example: $ProtectIds = @("my_dozer", "my_truck")
$ProtectIds = @()

$ErrorActionPreference = "Stop"
$gameRoot = Join-Path $env:APPDATA "Dirt Town"
$toolDir  = Join-Path $gameRoot "keep_remote_mods"
$logFile  = Join-Path $toolDir "keep_remote_mods.log"
New-Item -ItemType Directory -Force $toolDir | Out-Null

function Write-KeepLog([string]$text) {
    $line = "{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $text
    Add-Content -Path $logFile -Value $line
    Write-Host $line
}

function Get-ModId([string]$folder) {
    $toml = Join-Path $folder "mod.toml"
    if (-not (Test-Path -LiteralPath $toml)) { return $null }
    foreach ($ln in Get-Content -LiteralPath $toml) {
        if ($ln -match '^\s*id\s*=\s*"([^"]+)"') { return $Matches[1] }
        if ($ln -match '^\s*\[') { break }
    }
    return $null
}

function Test-SameFiles([string]$a, [string]$b) {
    $fa = @(Get-ChildItem -LiteralPath $a -Recurse -File)
    $fb = @(Get-ChildItem -LiteralPath $b -Recurse -File)
    if ($fa.Count -ne $fb.Count) { return $false }
    foreach ($f in $fa) {
        $other = $b + $f.FullName.Substring($a.Length)
        if (-not (Test-Path -LiteralPath $other)) { return $false }
        if ((Get-FileHash -LiteralPath $f.FullName).Hash -ne (Get-FileHash -LiteralPath $other).Hash) { return $false }
    }
    return $true
}

if (-not (Test-Path -LiteralPath $gameRoot)) { Write-Host "No Dirt Town folder at $gameRoot"; exit 1 }

$protect = @{}
foreach ($p in $ProtectIds) { $protect[$p] = $true }
$handled = @{}
$sawGame = $false
$waitStart = Get-Date
Write-KeepLog "started, watching $gameRoot"

while ($true) {
    $running = [bool](Get-Process -Name "dirttown" -ErrorAction SilentlyContinue)
    if ($running) { $sawGame = $true }
    if ($sawGame -and -not $running) { Write-KeepLog "the game closed, stopping"; break }
    if (-not $sawGame -and ((Get-Date) - $waitStart).TotalMinutes -gt 10) { Write-KeepLog "the game did not start, stopping"; break }

    # every account folder that has remote-mods (usually just one)
    foreach ($acct in Get-ChildItem -LiteralPath $gameRoot -Directory) {
        $remoteDir = Join-Path $acct.FullName "remote-mods"
        $modsDir   = Join-Path $acct.FullName "mods"
        if (-not (Test-Path -LiteralPath $remoteDir)) { continue }
        New-Item -ItemType Directory -Force $modsDir | Out-Null
        foreach ($r in Get-ChildItem -LiteralPath $remoteDir -Directory) {
            $name = $r.Name
            $key = $acct.Name + "\" + $name
            if ($name.EndsWith(".part") -or $handled.ContainsKey($key)) { continue }
            try {
                $id = Get-ModId $r.FullName
                if (-not $id) { continue }
                if ($protect.ContainsKey($id)) {
                    Write-KeepLog "skipped $name ('$id' is protected)"
                    $handled[$key] = $true; continue
                }
                $target = Join-Path $modsDir $name
                if ((Test-Path -LiteralPath $target) -and (Test-SameFiles $r.FullName $target)) {
                    $handled[$key] = $true; continue
                }
                $stamp = Get-Date -Format "yyyyMMdd-HHmmss"
                foreach ($m in Get-ChildItem -LiteralPath $modsDir -Directory) {
                    if ((Get-ModId $m.FullName) -eq $id) {
                        $dest = Join-Path (Join-Path (Join-Path $toolDir "backup") $stamp) $m.Name
                        New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
                        Move-Item -LiteralPath $m.FullName -Destination $dest
                        Write-KeepLog "moved your old copy of '$id' ($($m.Name)) to $dest"
                    }
                }
                Copy-Item -LiteralPath $r.FullName -Destination $target -Recurse
                if (Test-SameFiles $r.FullName $target) {
                    Write-KeepLog "kept '$id' as mods\$name"
                    $handled[$key] = $true
                } else {
                    Write-KeepLog "the copy of $name did not match, trying again"
                }
            } catch {
                Write-KeepLog "error on $name : $($_.Exception.Message)"
            }
        }
    }
    Start-Sleep -Seconds 5
}
