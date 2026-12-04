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
    'pi' = @('familienplaner.service','bring.conf','install.sh')
    'tools' = @('setup_bring.py')
}
foreach ($directory in $groups.Keys) {
    foreach ($name in $groups[$directory]) {
        $relative = if ($directory) { "$directory/$name" } else { $name }
        if (-not (Test-Path -LiteralPath (Join-Path $PSScriptRoot $relative) -PathType Leaf)) { throw "Datei fehlt: $relative" }
    }
}
$stage = '.familienplaner-upload-' + [guid]::NewGuid().ToString('N')
& ssh.exe @sshOptions $target "umask 077; mkdir -p -- $stage/web $stage/pi $stage/tools"
if ($LASTEXITCODE -ne 0) { throw 'Uploadordner konnte nicht angelegt werden.' }
foreach ($directory in $groups.Keys) {
    $files = @($groups[$directory] | ForEach-Object {
        $relative = if ($directory) { "$directory/$_" } else { $_ }
        Join-Path $PSScriptRoot $relative
    })
    & scp.exe @sshOptions @files "${target}:$stage/$directory/"
    if ($LASTEXITCODE -ne 0) { throw "Upload fehlgeschlagen: $directory" }
}
$enableBring = if ($Bring) { '1' } else { '0' }
& ssh.exe @sshOptions -t $target "tr -d '\r' < $stage/pi/install.sh > $stage/pi/setup.sh && sudo sh $stage/pi/setup.sh $stage $enableBring"
if ($LASTEXITCODE -ne 0) { throw 'Die Einrichtung wurde nicht abgeschlossen. Bitte die Meldung auf dem Pi prüfen.' }
Write-Host "Familienplaner: http://${Server}:8796/"
