<#
.SYNOPSIS
  Puts R36S Synth onto the console's memory card.
.DESCRIPTION
  Finds the games partition (EASYROMS), downloads the latest release, checks it
  and copies it. Only ports\r36s-synth and ports\R36S Synth.sh are touched. Games,
  saves and your own presets stay as they are.
.EXAMPLE
  .\install.ps1
.EXAMPLE
  .\install.ps1 -Card E:\
.EXAMPLE
  .\install.ps1 -Uninstall
#>
param(
    [string]$Card,          # games partition, for example E:\
    [string]$Zip,           # a release zip you already have
    [switch]$Uninstall,
    [switch]$Yes            # do not ask
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'      # the progress bar makes downloads crawl
$Repo = 'edvinaskilbauskas/r36s-synth'
$Url = "https://github.com/$Repo/releases/latest/download/r36s-synth.zip"

function Test-Games([string]$Path) {
    if (-not (Test-Path -LiteralPath (Join-Path $Path 'ports') -PathType Container)) { return $false }
    $known = 'gb', 'gba', 'gbc', 'nes', 'snes', 'psx', 'bios', 'megadrive', 'n64', 'tools' |
        Where-Object { Test-Path -LiteralPath (Join-Path $Path $_) -PathType Container }
    return @($known).Count -ge 3
}

function Find-Card {
    $found = @([IO.DriveInfo]::GetDrives() |
        Where-Object { $_.IsReady -and (Test-Games $_.RootDirectory.FullName) } |
        ForEach-Object { $_.RootDirectory.FullName })
    if ($found.Count -eq 0) {
        throw @'
No games partition found.
  1. Start the console once with this card: the first start creates the partition.
  2. Put the card in this computer. A drive called EASYROMS should appear.
     If Windows offers to format another drive, choose Cancel: that is the console's system.
  3. Run this again, or name the drive yourself:  .\install.ps1 -Card E:\
'@
    }
    if ($found.Count -gt 1) { throw "More than one games partition found: $($found -join ', ').  Pick one with -Card." }
    return $found[0]
}

function Confirm-Step([string]$Question) {
    if ($Yes) { return $true }
    return (Read-Host "$Question [y/N]") -match '^(y|yes)$'
}

function Get-Version([string]$Root) {
    $app = Join-Path (Join-Path $Root 'ports') 'r36s-synth'
    $file = Join-Path $app 'VERSION'
    if (Test-Path -LiteralPath $file) { return (Get-Content -LiteralPath $file -Raw).Trim() }
    if (Test-Path -LiteralPath $app) { return 'an earlier one' }
    return 'none'
}

function Install-Synth([string]$Root) {
    $work = Join-Path ([IO.Path]::GetTempPath()) ('r36s-synth-' + [Guid]::NewGuid())
    New-Item -ItemType Directory -Path $work | Out-Null
    try {
        if ($Zip) { $source = (Resolve-Path -LiteralPath $Zip).ProviderPath }
        else {
            Write-Host 'Downloading the latest release...'
            [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
            $source = Join-Path $work 'r36s-synth.zip'
            Invoke-WebRequest -UseBasicParsing -Uri $Url -OutFile $source
            Invoke-WebRequest -UseBasicParsing -Uri "$Url.sha256" -OutFile "$source.sha256"
            $want = ((Get-Content -LiteralPath "$source.sha256" -Raw) -split '\s+')[0]
            $got = (Get-FileHash -LiteralPath $source -Algorithm SHA256).Hash
            if ($want -ne $got) { throw 'The download is damaged (checksum differs). Try again.' }
        }
        $files = Join-Path $work 'files'
        try { Expand-Archive -LiteralPath $source -DestinationPath $files | Out-Null }
        catch { throw "$source is not a working zip file." }
        if ((Get-Version $files) -eq 'none') { throw "$source is not a release of this synth." }

        Write-Host ''
        Write-Host "  Card:       $Root"
        Write-Host "  Installed:  $(Get-Version $Root)"
        Write-Host "  New:        $(Get-Version $files)"
        Write-Host ''
        if (-not (Confirm-Step 'Install?')) { Write-Host 'Nothing changed.'; return }

        $base = (Get-Item -LiteralPath $files).FullName
        foreach ($file in Get-ChildItem -LiteralPath $files -Recurse -File) {
            $target = Join-Path $Root $file.FullName.Substring($base.Length + 1)
            New-Item -ItemType Directory -Force -Path (Split-Path -Parent $target) | Out-Null
            Copy-Item -LiteralPath $file.FullName -Destination $target -Force
            if ((Get-FileHash -LiteralPath $file.FullName).Hash -ne (Get-FileHash -LiteralPath $target).Hash) {
                throw "The card did not store $target correctly. It may be failing: back up your saves."
            }
        }
        Write-Host "Done. $(Get-Version $Root) is on the card, and every file was checked."
        Write-Host ''
        Write-Host '  1. Right-click the drive, choose Eject, then put the card back in the console.'
        Write-Host '  2. Open:  Ports > R36S Synth'
    }
    finally { Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue }
}

function Uninstall-Synth([string]$Root) {
    if ((Get-Version $Root) -eq 'none') { throw "The synth is not installed on $Root" }
    if (-not (Confirm-Step "Remove the synth, with your own presets, from ${Root}?")) { Write-Host 'Nothing changed.'; return }
    $ports = Join-Path $Root 'ports'
    $app = Join-Path $ports 'r36s-synth'
    if (Test-Path -LiteralPath $app) { Remove-Item -LiteralPath $app -Recurse -Force }
    $launcher = Join-Path $ports 'R36S Synth.sh'
    if (Test-Path -LiteralPath $launcher) { Remove-Item -LiteralPath $launcher -Force }
    Write-Host 'Removed.'
}

if (-not $Card) { $Card = Find-Card }
elseif (-not (Test-Games $Card)) { throw "$Card does not look like the console's games partition (it should have 'ports', 'gb', 'nes'... in it)" }
$Card = (Get-Item -LiteralPath $Card).FullName
if ($Uninstall) { Uninstall-Synth $Card } else { Install-Synth $Card }
