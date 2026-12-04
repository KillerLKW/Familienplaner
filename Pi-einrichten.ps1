[CmdletBinding()]
param(
    [ValidatePattern('^[a-zA-Z0-9][a-zA-Z0-9.-]*$')][string]$Server = 'homeserver.fritz.box',
    [ValidatePattern('^[a-z_][a-z0-9_-]*$')][string]$PiUser = 'ludwig',
    [switch]$Bring,
    [switch]$Check
)
$ErrorActionPreference = 'Stop'
$target = "$PiUser@$Server"
$sshOptions = @('-o','ConnectTimeout=10','-o','StrictHostKeyChecking=yes')
if ($Check) {
    & ssh.exe @sshOptions $target 'python3 --version'
    if ($LASTEXITCODE -ne 0) { throw 'SSH-Anmeldung fehlgeschlagen.' }
    return
}
$groups = @{
    '' = @('server.py','bring_sync.py','requirements-bring.txt')
    'web' = @('index.html','style.css','app.js','storage.js','planning.js','shopping.js','favicon.svg','favicon.ico','apple-touch-icon.png','icon-192.png','icon-512.png','manifest.webmanifest')
    'pi' = @('familienplaner.service','bring.conf','install.sh','https-einrichten.sh')
    'tools' = @('setup_bring.py')
}
foreach ($directory in $groups.Keys) {
    foreach ($name in $groups[$directory]) {
        $relative = if ($directory) { "$directory/$name" } else { $name }
        if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $relative) -PathType Leaf)) { throw "Datei fehlt: $relative" }
    }
}
$stage = '.familienplaner-upload-' + [guid]::NewGuid().ToString('N')
$package = Join-Path ([IO.Path]::GetTempPath()) "$stage.zip"
$enableBring = if ($Bring) { '1' } else { '0' }
try {
    # Windows PowerShell needs both assemblies loaded explicitly.
    Add-Type -AssemblyName System.IO.Compression
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $archive = [IO.Compression.ZipFile]::Open($package, [IO.Compression.ZipArchiveMode]::Create)
    try {
        foreach ($directory in $groups.Keys) {
            foreach ($name in $groups[$directory]) {
                $relative = if ($directory) { "$directory/$name" } else { $name }
                [IO.Compression.ZipFileExtensions]::CreateEntryFromFile($archive, (Join-Path $PSScriptRoot $relative), $relative) | Out-Null
            }
        }
    } finally { $archive.Dispose() }
    & scp.exe @sshOptions $package "${target}:$stage.zip"
    if ($LASTEXITCODE -ne 0) { throw 'Upload des Programmpakets fehlgeschlagen.' }
    & ssh.exe @sshOptions -t $target "umask 077; python3 -m zipfile -e $stage.zip $stage && tr -d '\r' < $stage/pi/install.sh > $stage/pi/setup.sh && sudo sh $stage/pi/setup.sh $stage $enableBring && rm -- $stage.zip"
    if ($LASTEXITCODE -ne 0) { throw 'Die Einrichtung wurde nicht abgeschlossen. Bitte die Meldung auf dem Pi prüfen.' }
} finally {
    if (Test-Path -LiteralPath $package) { Remove-Item -LiteralPath $package }
}
Write-Host "Familienplaner: https://${Server}/familienplaner/"
