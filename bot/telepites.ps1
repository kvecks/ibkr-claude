<#
  IBKR paper bot - Windows Feladatütemező (Task Scheduler) beállítása.
  Hétköznaponként 15:35-kor (a gép helyi, budapesti ideje szerint) elindítja a botot; a bot maga vár a New York-i
  15:40-ig (rövidített napon 12:40), lefut, és Telegramon összefoglalót küld. Ha ment ki megbízás, a zárás után 5 percig
  vár (New York 16:05, általában 22:05 Budapesten), rögzíti a teljesüléseket, és csak utána lép ki. Ünnepnapon azonnal
  kilép.

  Futtatás (PowerShell, a repó mappájából):
      powershell -ExecutionPolicy Bypass -File bot\telepites.ps1 -DryRun     # az első 2-3 napra: próbaüzem
      powershell -ExecutionPolicy Bypass -File bot\telepites.ps1             # utána: valódi paper-kereskedés
      powershell -ExecutionPolicy Bypass -File bot\telepites.ps1 -Torles     # a feladat törlése
  Opciók: -Python "C:\...\python.exe"   -Ido 15:35   -Nev "IBKR paper bot"
  A profil: a bot a szerver aktív profiljával fut (a chatben jelszóval állítod be: set_risk_profile). Tervezve:
  lendulet. Ellenőrzés indulás előtt: python bot_preflight.py
#>
param(
    [switch]$DryRun,
    [switch]$Torles,
    [string]$Python = "",
    [string]$Ido = "15:35",
    [string]$Nev = "IBKR paper bot"
)
$ErrorActionPreference = "Stop"
$botDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$script = Join-Path $botDir "ibkr_bot.py"

if ($Torles) {
    Unregister-ScheduledTask -TaskName $Nev -Confirm:$false -ErrorAction SilentlyContinue
    Write-Host "A '$Nev' feladat törölve."
    exit 0
}
if (-not (Test-Path $script)) { throw "Nem találom: $script" }
if (-not $Python) {
    # a valódi python.exe útvonala (a WindowsApps-beli "python" csak a Microsoft Store-t nyitná meg)
    foreach ($c in @("py", "python")) {
        $cmd = Get-Command $c -ErrorAction SilentlyContinue
        if (-not $cmd) { continue }
        $pyArgs = @("-c", "import sys; print(sys.executable)")
        if ($c -eq "py") { $pyArgs = @("-3") + $pyArgs }
        $exe = (& $cmd.Source @pyArgs 2>$null | Select-Object -First 1)
        if ($exe -and (Test-Path $exe) -and ($exe -notlike "*WindowsApps*")) { $Python = $exe; break }
    }
    if (-not $Python) { throw "Nem találom a Pythont. Add meg: -Python 'C:\...\python.exe'" }
}
# pythonw.exe: ablak nélkül fut (ha van)
$pyw = Join-Path (Split-Path -Parent $Python) "pythonw.exe"
if (Test-Path $pyw) { $Python = $pyw }

$botArgs = "`"$script`""
if ($DryRun) { $botArgs += " --dry-run" }

$action = New-ScheduledTaskAction -Execute $Python -Argument $botArgs -WorkingDirectory (Split-Path -Parent $botDir)
$trigger = New-ScheduledTaskTrigger -Weekly -DaysOfWeek Monday, Tuesday, Wednesday, Thursday, Friday -At $Ido
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun -DontStopIfGoingOnBatteries `
    -AllowStartIfOnBatteries -ExecutionTimeLimit (New-TimeSpan -Hours 8) -MultipleInstances IgnoreNew
Register-ScheduledTask -TaskName $Nev -Action $action -Trigger $trigger -Settings $settings `
    -Description "IBKR paper bot (csak paper számla). Bot mappa: $botDir" -Force | Out-Null

Write-Host "Kész: '$Nev' hétköznap $Ido-kor indul."
Write-Host "  Python:  $Python"
Write-Host "  Parancs: $botArgs"
Write-Host "  Profil:  a szerver aktív profilja (jelszóval állítható a chatben; tervezve: lendulet) - ellenőrzés: python bot_preflight.py"
if ($DryRun) { Write-Host "  PRÓBAÜZEM: semmit nem küld be, a tervet Telegramon küldi. 2-3 nap múlva futtasd újra -DryRun nélkül." }
Write-Host "Vészleállítás: hozd létre a bot\STOP fájlt (pl. New-Item bot\STOP) - amíg létezik, a bot semmit nem küld be."
