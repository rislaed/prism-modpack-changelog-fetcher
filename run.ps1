param(
	[string]$Instance = "C:\Users\RislaeD\AppData\Roaming\ElyPrismLauncher\instances\Create- Aeronautics S2",
	[string]$Channel = "release",
	[switch]$SkipDownload = $false
)

$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$updaterPy = Join-Path $scriptDir "updater.py"

$extraArgs = @()
if ($SkipDownload) {
	$extraArgs += "--skip-download"
}

python "$updaterPy" --instance "$Instance" --output-dir "$scriptDir" --channel "$Channel" @extraArgs
