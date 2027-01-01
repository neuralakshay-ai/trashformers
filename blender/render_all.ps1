# Renders the pictures of all three films, one after the other. make_films.py makes the films from them.
# It works only while the charger is connected, and goes on where it stopped.
param([int]$Samples = 20, [string]$Size = "2k", [int]$Step = 1)
$blender = "D:\blender\blender.exe"
$here = $PSScriptRoot
$last = 156
$width = @{ "4k" = 3840; "2k" = 2560; "hd" = 1920 }[$Size]
$out = "$PSScriptRoot\frames_$Size"
$null = New-Item -ItemType Directory -Force $out
Add-Type -Name Power -Namespace Win -MemberDefinition '[DllImport("kernel32.dll")] public static extern uint SetThreadExecutionState(uint f);'
function Test-Charger { $b = Get-CimInstance Win32_Battery; (-not $b) -or ($b.BatteryStatus -ne 1) }
function Get-Missing($role) { @(0..$last | Where-Object { $_ % $Step -eq 0 } | Where-Object { -not (Test-Path ("$out\$role\f_{0:d4}.png" -f $_)) }).Count }

foreach ($role in "restaurant", "ngo", "admin") {
    while ((Get-Missing $role) -gt 0) {
        while (-not (Test-Charger)) { Start-Sleep 15 }
        [void][Win.Power]::SetThreadExecutionState([uint32]"0x80000001")          # do not fall asleep while rendering
        "$(Get-Date -Format T) $role, $(Get-Missing $role) pictures left"
        $p = Start-Process $blender -ArgumentList "-b --factory-startup --python `"$here\scene.py`" -- $role --samples $Samples --width $width --step $Step --out `"$out`"" -RedirectStandardOutput "$out\$role.log" -RedirectStandardError "$out\$role.err" -WindowStyle Hidden -PassThru
        $null = $p.Handle
        $p.PriorityClass = "BelowNormal"
        $before = Get-Missing $role
        while (-not $p.HasExited) {
            Start-Sleep 5
            if (-not (Test-Charger)) {
                "$(Get-Date -Format T) charger removed, waiting"
                Stop-Process -Id $p.Id -Force
                Start-Sleep 2
                # the last picture may be half written
                Get-ChildItem "$out\$role\f_*.png" | Sort-Object LastWriteTime | Select-Object -Last 1 | Remove-Item
                break
            }
        }
        [void][Win.Power]::SetThreadExecutionState([uint32]"0x80000000")
        if ($p.HasExited -and (Test-Charger) -and (Get-Missing $role) -ge $before) { "no progress for $role, see $out\$role.err"; exit 1 }
    }
    "$(Get-Date -Format T) $role pictures ready"
}
"ALL PICTURES READY"
