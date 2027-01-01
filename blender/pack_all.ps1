# Makes the films from the finished pictures. Size: 2k or hd
param([string]$Size = "2k")
$blender = "D:\blender\blender.exe"
$out = "$PSScriptRoot\frames_$Size"
$bad = 0
foreach ($role in "restaurant", "ngo", "admin") {
    foreach ($group in @(@("pack0", "pack1", "pack2"), @("films"))) {          # three packers at a time, then the films
        $jobs = foreach ($part in $group) {
            $p = Start-Process $blender -ArgumentList "-b --factory-startup --python-exit-code 1 --python `"$PSScriptRoot\make_films.py`" -- $role $Size $part" -RedirectStandardOutput "$out\${role}_$part.log" -RedirectStandardError "$out\${role}_$part.err" -WindowStyle Hidden -PassThru
            $null = $p.Handle
            $p.PriorityClass = "BelowNormal"
            $p
        }
        $jobs | Wait-Process
        if ($jobs | Where-Object { $_.ExitCode -ne 0 }) { "problem with $role $group"; $bad = 1 }
    }
    Select-String "$out\${role}_films.log" -Pattern "^FILM" | ForEach-Object Line
}
if ($bad) { exit 1 }
# all nine films are ready: put them into the login page
$live = "$PSScriptRoot\..\static\film\$Size"
$null = New-Item -ItemType Directory -Force $live
Copy-Item "$PSScriptRoot\films_$Size\*" $live -Force
"FILMS ARE LIVE"
exit 0
