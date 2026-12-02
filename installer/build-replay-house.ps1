param(
    [Parameter(Mandatory)] [string]$HsDir,
    [string]$Compiler = 'ISCC.exe',
    [string]$Dotnet = 'dotnet.exe',
    [string]$UpstreamSetup
)

$ErrorActionPreference = 'Stop'
$repo = Split-Path $PSScriptRoot -Parent
$project = Join-Path $repo 'plugin\HsPuzzleBridge.csproj'
$version = ([xml](Get-Content -LiteralPath $project)).Project.PropertyGroup.Version | Where-Object { $_ } | Select-Object -First 1
$managed = Join-Path (Resolve-Path -LiteralPath $HsDir).Path 'Hearthstone_Data/Managed'
if (!(Test-Path -LiteralPath (Join-Path $managed 'Assembly-CSharp.dll'))) { throw 'Hearthstone assemblies were not found.' }

if (!$UpstreamSetup) {
    $cache = Join-Path $PSScriptRoot 'cache'
    New-Item -ItemType Directory -Path $cache -Force | Out-Null
    $UpstreamSetup = Join-Path $cache 'HSReplayWatcher-Setup-0.30.0.exe'
    if (!(Test-Path -LiteralPath $UpstreamSetup)) {
        $url = 'https://github.com/RTantrumR/HS_ReplayWatcher/releases/download/v0.30.0/HSReplayWatcher-Setup-0.30.0.exe'
        Invoke-WebRequest $url -OutFile $UpstreamSetup -UseBasicParsing
    }
}
$UpstreamSetup = (Resolve-Path -LiteralPath $UpstreamSetup).Path
$sha256 = 'bad1be9214b69be4be053173a2e7e4e4f39ccf50a95aa252d57b267f8b077af0'
if ((Get-FileHash -LiteralPath $UpstreamSetup -Algorithm SHA256).Hash -ne $sha256) {
    throw 'Upstream Replay Watcher installer does not match the published SHA-256.'
}

& $Dotnet build $project -c Release "-p:HearthstoneManagedPath=$managed/" '-p:OutputPath=bin/Release/'
if ($LASTEXITCODE -ne 0) { throw 'Replay House plugin build failed.' }
& $Compiler "/DAppVersion=$version" "/DUpstreamSetup=$UpstreamSetup" (Join-Path $PSScriptRoot 'ReplayHouse.iss')
if ($LASTEXITCODE -ne 0) { throw 'Replay House installer build failed.' }
Get-FileHash -LiteralPath (Join-Path $PSScriptRoot "out\ReplayHouse-Setup-$version.exe") -Algorithm SHA256
