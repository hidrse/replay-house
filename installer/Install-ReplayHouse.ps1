param([string]$GameDirectory)

$ErrorActionPreference = 'Stop'
if (!(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'com.testhsserver.puzzlebridge.dll')) -or
    !(Test-Path -LiteralPath (Join-Path $PSScriptRoot 'cloud_sync.py'))) {
    throw 'Extract the full Replay House ZIP before running this installer.'
}

if (!$GameDirectory) {
    $registry = [Microsoft.Win32.RegistryKey]::OpenBaseKey('LocalMachine', 'Registry32')
    $entry = $registry.OpenSubKey('SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\Hearthstone')
    if ($entry) {
        $GameDirectory = $entry.GetValue('InstallLocation')
        $entry.Dispose()
    }
    $registry.Dispose()
}
if (!$GameDirectory -or !(Test-Path -LiteralPath (Join-Path $GameDirectory 'Hearthstone.exe'))) {
    throw 'Install Hearthstone with Battle.net first or pass -GameDirectory to this script.'
}
if (Get-Process Hearthstone -ErrorAction SilentlyContinue) { throw 'Close Hearthstone and run this installer again.' }

Write-Host 'Replay House automatically publishes completed Battlegrounds board timelines.'
Write-Host 'Visitors can view and share these timelines. To disable uploads, set [Cloud] Enabled = false in the plugin config.'
if ((Read-Host 'Install Replay House to this computer? Type Y to continue') -ne 'Y') { exit }

$server = Join-Path $GameDirectory 'BepInEx\HSReplayWatcher\server\hsserver'
$dll = Join-Path $GameDirectory 'BepInEx\plugins\com.testhsserver.puzzlebridge.dll'
if (!(Test-Path -LiteralPath (Join-Path $server 'catalog.py')) -or !(Test-Path -LiteralPath $dll)) {
    $upstreamUrl = 'https://github.com/RTantrumR/HS_ReplayWatcher/releases/download/v0.30.0/HSReplayWatcher-Setup-0.30.0.exe'
    $setup = Join-Path ([IO.Path]::GetTempPath()) ("HSReplayWatcher-" + [Guid]::NewGuid() + '.exe')
    try {
        [Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
        Invoke-WebRequest $upstreamUrl -OutFile $setup -UseBasicParsing
        $checksum = 'bad1be9214b69be4be053173a2e7e4e4f39ccf50a95aa252d57b267f8b077af0'
        if ((Get-FileHash -LiteralPath $setup -Algorithm SHA256).Hash -ne $checksum) {
            throw 'Upstream installer failed the SHA-256 check.'
        }
        $process = Start-Process -FilePath $setup -ArgumentList "/DIR=`"$GameDirectory`"", '/NORESTART' -Wait -PassThru
        if ($process.ExitCode -ne 0 -or !(Test-Path -LiteralPath (Join-Path $server 'catalog.py'))) {
            throw 'The upstream Replay Watcher installation did not finish.'
        }
    } finally {
        if (Test-Path -LiteralPath $setup) { Remove-Item -LiteralPath $setup -Force }
    }
}

if (Get-Process Hearthstone -ErrorAction SilentlyContinue) { throw 'Close Hearthstone and run this installer again.' }
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'cloud_sync.py') -Destination (Join-Path $server 'cloud_sync.py') -Force
Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'com.testhsserver.puzzlebridge.dll') -Destination $dll -Force
Write-Host 'Installed. Start Hearthstone from Battle.net to turn on Replay House uploads.'
