$startupDir = [Environment]::GetFolderPath("Startup")
$desktopDir = [Environment]::GetFolderPath("Desktop")
$targetBat = Join-Path $PSScriptRoot "start_dorota.bat"

$shell = New-Object -ComObject WScript.Shell
foreach ($dir in @($startupDir, $desktopDir)) {
    if (-not $dir) { continue }
    $shortcutPath = Join-Path $dir "Dorota.lnk"
    $shortcut = $shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $targetBat
    $shortcut.WorkingDirectory = $PSScriptRoot
    $shortcut.WindowStyle = 7  # Minimized
    $shortcut.Save()
    Write-Host "Created Dorota shortcut at: $shortcutPath"
}
