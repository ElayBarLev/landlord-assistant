# Landlord assistant: installs and updates everything on Windows. Safe to run again.
# Run in Windows PowerShell (not as administrator):
#   irm https://raw.githubusercontent.com/ElayBarLev/landlord-assistant/main/setup/install.ps1 | iex
# It never opens, moves or changes the user's own documents. It only reads folder names until folders are approved in Claude.

# Windows PowerShell 5.1 turns a program's progress messages into errors under 'Stop', so check exit codes instead.
$ErrorActionPreference = 'Continue'
$ProgressPreference = 'SilentlyContinue'
$Version = 'v1.1.0'  # set by release.sh
$Repo = 'ElayBarLev/landlord-assistant'
$UvVersion = '0.13.10'
$Test = [bool]$env:LANDLORD_TEST  # used by automated tests: no questions, no windows
$Source = if ($env:LANDLORD_SOURCE) { $env:LANDLORD_SOURCE } else { "https://github.com/$Repo/archive/refs/tags/$Version.zip#subdirectory=librarian" }
$Raw = "https://raw.githubusercontent.com/$Repo/$Version"
$Report = @()

function Say([string]$Text, [string]$Color = 'Gray') { Write-Host $Text -ForegroundColor $Color }
function Step([int]$N, [string]$Text) { Write-Host ''; Write-Host "[$N/8] $Text" -ForegroundColor Cyan }
function Pause-Here([string]$Text) { if (-not $Test) { Read-Host $Text | Out-Null } }
function Ask([string]$Text, [string]$Default = '') { if ($Test) { return $Default }; return (Read-Host $Text).Trim() }
function Have([string]$Name) { return [bool](Get-Command $Name -ErrorAction SilentlyContinue) }
function Choose-Folder([string]$Text) {
    Add-Type -AssemblyName System.Windows.Forms
    $owner = New-Object System.Windows.Forms.Form -Property @{ TopMost = $true; ShowInTaskbar = $false }
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog -Property @{ Description = $Text; ShowNewFolderButton = $false }
    try { if ($dialog.ShowDialog($owner) -eq 'OK') { return $dialog.SelectedPath } else { return $null } } finally { $owner.Dispose() }
}

Clear-Host
Say "Assistant pour propriétaire - installation ($Version)" 'White'
Say "Ce programme installe ce qu'il faut pour Claude. Il ne modifie, ne déplace et ne supprime aucun de vos documents."
Say "Comptez 10 à 20 minutes. Windows peut demander une autorisation : cliquez sur Oui."
Pause-Here "Appuyez sur Entrée pour commencer"

# 1. The computer
Step 1 "Vérification de l'ordinateur"
$os = Get-CimInstance Win32_OperatingSystem
$cpu = Get-CimInstance Win32_Processor | Select-Object -First 1
$system = Get-CimInstance Win32_ComputerSystem
$virtual = $cpu.VirtualizationFirmwareEnabled -or $system.HypervisorPresent
$Report += "Windows: $($os.Caption) build $($os.BuildNumber), $($system.SystemType), RAM $([math]::Round($system.TotalPhysicalMemory / 1GB)) GB"
$Report += "Virtualization: $virtual; laptop battery: $([bool](Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue))"
$Report += "Free space on C: $([math]::Round((Get-PSDrive C).Free / 1GB)) GB"
if ([int]$os.BuildNumber -lt 19041) { Say "Windows est trop ancien pour Claude Cowork. Faites les mises à jour Windows, puis relancez." 'Red'; return }
if (-not $virtual) { Say "La virtualisation semble désactivée. Claude Cowork en a besoin. Prévenez la personne qui vous aide." 'Yellow' }
Say "OK : $($os.Caption)"

# 2. Claude Desktop
Step 2 "Application Claude"
$claude = Get-AppxPackage -Name '*Claude*' -ErrorAction SilentlyContinue | Where-Object { $_.Publisher -match 'Anthropic' } | Select-Object -First 1
$oldClaude = Test-Path "$env:LOCALAPPDATA\AnthropicClaude"
$Report += "Claude Desktop: $(if ($claude) { "MSIX $($claude.Version)" } elseif ($oldClaude) { 'old EXE installer, no Cowork' } else { 'missing' })"
if (-not $claude) {
    if ($oldClaude) { Say "Votre version de Claude est ancienne et n'a pas Cowork." 'Yellow' }
    Say "Téléchargez et installez Claude depuis la page qui s'ouvre, connectez-vous, puis revenez ici."
    if (-not $Test) { Start-Process 'https://claude.com/download' }
    Pause-Here "Appuyez sur Entrée quand Claude est installé"
} else { Say "OK : Claude est installé." }

# 3. uv, which installs the library program and its own Python
Step 3 "Outil d'installation"
$env:Path = "$HOME\.local\bin;$env:Path"
if (-not (Have 'uv')) {
    Invoke-RestMethod "https://astral.sh/uv/$UvVersion/install.ps1" | Invoke-Expression
    $env:Path = "$HOME\.local\bin;$env:Path"
    if (-not (Have 'uv')) { throw "Installation de uv impossible." }
}
Say "OK : $(uv --version)"

# 4. The library program (reads approved folders, never changes them)
Step 4 "Programme de bibliothèque"
# Windows cannot replace a program that is running: stop the hourly run and the reader Claude may have started.
cmd /c "schtasks /End /TN LandlordLibrary >nul 2>&1"
Get-Process landlord-library, landlord-library-quiet -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
uv tool install --force --python 3.12 "landlord-library @ $Source"
if ($LASTEXITCODE -ne 0) { throw "Installation du programme impossible." }
uv tool update-shell | Out-Null
Say "OK : landlord-library $(landlord-library --version)"

# 5. Text recognition for scans (optional, needs Windows permission)
Step 5 "Lecture des documents scannés (OCR)"
$tess = @("$env:ProgramFiles\Tesseract-OCR\tesseract.exe", "$env:LOCALAPPDATA\Programs\Tesseract-OCR\tesseract.exe") | Where-Object { Test-Path $_ }
if (-not $tess -and -not (Have 'tesseract')) {
    if (Have 'winget') {
        Say "Windows va demander une autorisation : cliquez sur Oui."
        winget install --id UB-Mannheim.TesseractOCR -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Null
    }
    if ($LASTEXITCODE -ne 0 -or -not (Have 'winget')) { Say "OCR non installé. Ce n'est pas grave : Claude lira les images des pages." 'Yellow' }
}

# 6. Folders and backup
Step 6 "Vos dossiers"
$vault = Join-Path $HOME 'My Properties'
New-Item -ItemType Directory -Force -Path $vault -ErrorAction Stop | Out-Null
$configFile = "$env:LOCALAPPDATA\LandlordLibrary\config.json"
$roots = @()
$backup = ''
if (Test-Path $configFile) {
    $old = Get-Content $configFile -Raw -Encoding UTF8 | ConvertFrom-Json
    Say "Dossiers déjà choisis :"; $old.roots | ForEach-Object { Say "  $_" }
    if ((Ask "Les garder ? (O/N)" 'O') -notmatch '^[nN]') { $roots = @($old.roots); $backup = $old.backup }
}
if ($Test -and $env:LANDLORD_ROOTS) { $roots = @($env:LANDLORD_ROOTS -split ';' | Where-Object { $_ }) }
if ($Test -and $env:LANDLORD_BACKUP) { $backup = $env:LANDLORD_BACKUP }
if ($Test -and -not $roots) { throw "No folders chosen (LANDLORD_ROOTS)." }
if (-not $roots) {
    Say "Une fenêtre va s'ouvrir. Choisissez un dossier où se trouvent des papiers de vos biens (baux, actes, factures, photos)."
    Say "Rien n'est lu pour l'instant : seuls les noms des dossiers sont regardés. Vous choisirez ensuite avec Claude."
    while ($true) {
        $picked = Choose-Folder "Un dossier avec des papiers de vos biens. Annuler quand vous avez fini."
        if (-not $picked) { if ($roots) { break } else { Say "Choisissez au moins un dossier." 'Yellow'; continue } }
        if ($picked -like "$vault*") { Say "Pas My Properties lui-même." 'Yellow'; continue }
        $roots += $picked; Say "  + $picked" 'Green'
        if ((Ask "Un autre dossier ? (O/N)" 'N') -notmatch '^[oOyY]') { break }
    }
}
if (-not $Test -and -not $backup) {
    Say ""; Say "Sauvegarde chaque semaine" 'Cyan'
    $places = @()
    foreach ($p in @($env:OneDrive, $env:OneDriveConsumer)) { if ($p -and (Test-Path $p)) { $places += $p } }
    foreach ($d in (Get-PSDrive -PSProvider FileSystem).Root) { foreach ($n in 'My Drive', 'Mon Drive', 'Meine Ablage') { if (Test-Path (Join-Path $d $n)) { $places += (Join-Path $d $n) } } }
    $dropboxInfo = "$env:LOCALAPPDATA\Dropbox\info.json"
    if (Test-Path $dropboxInfo) { $places += ((Get-Content $dropboxInfo -Raw | ConvertFrom-Json).personal.path) } elseif (Test-Path "$HOME\Dropbox") { $places += "$HOME\Dropbox" }
    $places = @($places | Where-Object { $_ } | Select-Object -Unique)
    Say "Une copie de votre mémoire sera faite chaque semaine dans un dossier synchronisé avec Internet."
    for ($i = 0; $i -lt $places.Count; $i++) { Say "  $($i + 1). $($places[$i])" }
    Say "  $($places.Count + 1). Choisir un autre dossier"
    Say "  0. Pas de sauvegarde"
    $answer = Ask "Votre choix (numéro)" '0'
    if ($answer -match '^\d+$' -and [int]$answer -ge 1 -and [int]$answer -le $places.Count) { $backup = Join-Path $places[[int]$answer - 1] 'Sauvegardes My Properties' }
    elseif ($answer -eq "$($places.Count + 1)") { $picked = Choose-Folder "Dossier pour les sauvegardes"; if ($picked) { $backup = Join-Path $picked 'Sauvegardes My Properties' } }
}
$setupArgs = @('setup', '--vault', $vault, '--languages', 'fra+deu+eng')
foreach ($r in $roots) { $setupArgs += @('--root', $r) }
if ($backup) { $setupArgs += @('--backup', $backup) }
landlord-library @setupArgs
if ($LASTEXITCODE -ne 0) { throw "La configuration a échoué." }
landlord-library ocr-languages | Out-Null

# 7. Remote help, only with a code from the helper
Step 7 "Aide à distance (facultatif)"
Say "Seulement si la personne qui vous aide vous a envoyé un code d'accès (il commence par tskey-)."
Say "N'acceptez jamais un code ou un appel d'une personne inconnue."
$code = Ask "Collez le code, ou appuyez sur Entrée pour passer" ''
if ($code -match '^tskey-[A-Za-z0-9_-]+$') {
    $script = Join-Path $env:TEMP "landlord-remote.ps1"
    $keyFile = Join-Path $env:TEMP "landlord-remote.key"
    Invoke-WebRequest "$Raw/setup/remote.ps1" -OutFile $script -UseBasicParsing
    Set-Content -Path $keyFile -Value $code -Encoding ascii
    Say "Windows va demander une autorisation : cliquez sur Oui."
    $p = Start-Process powershell -Verb RunAs -Wait -PassThru -ArgumentList @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', "`"$script`"", '-KeyFile', "`"$keyFile`"", '-UserHome', "`"$HOME`"")
    Remove-Item $keyFile, $script -ErrorAction SilentlyContinue
    $Report += "Remote access setup exit code: $($p.ExitCode), user: $env:USERNAME"
    if ($p.ExitCode -eq 0) { Say "OK : aide à distance prête." 'Green' } else { Say "L'aide à distance n'a pas pu être installée. Prévenez la personne qui vous aide." 'Yellow' }
} elseif ($code) { Say "Ce code n'a pas la bonne forme. Étape passée." 'Yellow' }

# 8. Next steps in Claude
Step 8 "Terminé"
$Report += (landlord-library status) -join "`n"
$reportFile = Join-Path $vault 'library\INSTALL-REPORT.txt'
Set-Content -Path $reportFile -Value ($Report -join "`n") -Encoding UTF8
$prompt = "Bonjour Claude. Je suis propriétaire de plusieurs logements. Mon dossier My Properties est ma mémoire. " +
          "Utilise le plugin landlord : commence par sa compétence start et configure-moi, une question à la fois. " +
          "Ensuite lis library/MAP.md, explique-moi simplement comment mes papiers sont rangés sur mon ordinateur, et propose quels dossiers lire. " +
          "Ne modifie, ne déplace et ne supprime jamais mes fichiers d'origine."
if (-not $Test) { Set-Clipboard -Value $prompt }
Say "Tout est installé." 'Green'
Say ""
Say "Maintenant, dans Claude (le guide s'ouvre dans votre navigateur) :" 'White'
Say "  1. Quittez Claude complètement (icône près de l'horloge, clic droit, Quitter), puis rouvrez-le."
Say "  2. Ajoutez le plugin : $Repo"
Say "  3. Créez un projet avec le dossier : $vault"
Say "  4. Collez le texte déjà copié (Ctrl+V) et envoyez-le."
Say ""
Say "Pour mettre à jour plus tard : relancez la même ligne dans PowerShell."
if (-not $Test) { Start-Process "https://github.com/$Repo/blob/main/setup/GUIDE.md" }
