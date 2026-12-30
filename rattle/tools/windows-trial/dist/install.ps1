# SPDX-License-Identifier: Apache-2.0
# install.ps1: installs Rattle MPE for x86-64 Windows for this user, or removes it. EXPERIMENTAL, NOT VERIFIED.
# No administrator. It writes one folder, %LOCALAPPDATA%\rattle-mpe, and one entry of the user's PATH.
#
#   install.ps1 -Zip FILE -Sha256 SUM    from a zip that is here
#   install.ps1                          from the release that this script names, checked against its sum
#   install.ps1 -Uninstall
param([string]$Zip, [string]$Sha256, [switch]$Uninstall)
$ErrorActionPreference = 'Stop'

# Filled in when a release is published.
$ReleaseUrl = ''
$ReleaseSha256 = ''

$folder = Join-Path $env:LOCALAPPDATA 'rattle-mpe'

# The user's PATH as it is written, %NAMES% and all, with our folder added or taken out.
function Set-OurPath([bool]$present) {
    $key = [Microsoft.Win32.Registry]::CurrentUser.OpenSubKey('Environment', $true)
    try {
        $value = [string]$key.GetValue('Path', '', [Microsoft.Win32.RegistryValueOptions]::DoNotExpandEnvironmentNames)
        $kind = [Microsoft.Win32.RegistryValueKind]::ExpandString
        if ($value) { $kind = $key.GetValueKind('Path') }
        $entries = @($value -split ';' | Where-Object { $_ -and $_.TrimEnd('\') -ne $folder })
        if ($present) { $entries += $folder }
        $key.SetValue('Path', ($entries -join ';'), $kind)
    } finally { $key.Close() }
    # Tells running programs that the environment changed.
    [Environment]::SetEnvironmentVariable('RATTLE_MPE_PATH_CHANGED', $null, 'User')
}

# Only a folder that this script made is ever removed.
function Test-Ours {
    if (-not (Test-Path -LiteralPath $folder)) { return }
    if (-not (Test-Path -LiteralPath (Join-Path $folder 'libexec\rattle-compiler.exe'))) {
        throw "$folder is there, and is not an installation of Rattle MPE. Nothing was changed"
    }
}

if ($Uninstall) {
    Test-Ours
    if (Test-Path -LiteralPath $folder) { Remove-Item -LiteralPath $folder -Recurse -Force }
    Set-OurPath $false
    Write-Host 'Rattle MPE is removed.'
    return
}

Write-Host 'Rattle MPE for x86-64 Windows: EXPERIMENTAL, NOT VERIFIED.'
Write-Host 'Nothing about this build is proved, and it checks no contract and no proof.'
if ([Environment]::Is64BitOperatingSystem -eq $false) { throw 'this needs 64-bit Windows' }

$work = Join-Path ([IO.Path]::GetTempPath()) ('rattle-install-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work | Out-Null
try {
    if (-not $Zip) {
        if (-not $ReleaseUrl) { throw 'no release is written into this script yet: give -Zip and -Sha256' }
        $Zip = Join-Path $work 'rattle.zip'
        $Sha256 = $ReleaseSha256
        Invoke-WebRequest -UseBasicParsing -Uri $ReleaseUrl -OutFile $Zip
    }
    if (-not $Sha256) { $Sha256 = $ReleaseSha256 }
    if (-not $Sha256) { throw 'no sum to check the zip against: give -Sha256' }
    $found = (Get-FileHash -LiteralPath $Zip -Algorithm SHA256).Hash
    if ($found -ne $Sha256) { throw "the zip's sha256 is $found, not $Sha256. Nothing was changed" }
    Expand-Archive -LiteralPath $Zip -DestinationPath (Join-Path $work 'in')
    $new = Join-Path $work 'in\rattle-windows-x64-experimental'
    if (-not (Test-Path -LiteralPath (Join-Path $new 'rattle.exe'))) { throw 'the zip is not laid out as expected' }
    # The old installation is moved aside first, and comes back if the new one can't take its place.
    Test-Ours
    $old = $null
    if (Test-Path -LiteralPath $folder) {
        $old = "$folder.old-" + [Guid]::NewGuid().ToString('N')
        Move-Item -LiteralPath $folder -Destination $old
    }
    try {
        Move-Item -LiteralPath $new -Destination $folder
    } catch {
        Remove-Item -LiteralPath $folder -Recurse -Force -ErrorAction SilentlyContinue
        if ($old) { Move-Item -LiteralPath $old -Destination $folder }
        throw
    }
    if ($old) { Remove-Item -LiteralPath $old -Recurse -Force -ErrorAction SilentlyContinue }
    Set-OurPath $true
} finally {
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}
& (Join-Path $folder 'rattle.exe') --version
Write-Host "Installed in $folder. Open a new terminal, then: rattle hello.rt -o hello.exe"
Write-Host "To remove it: powershell -ExecutionPolicy RemoteSigned -File `"$folder\install.ps1`" -Uninstall"
