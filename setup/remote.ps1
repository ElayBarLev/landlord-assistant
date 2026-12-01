# Remote help for the family helper. Runs as administrator, started by install.ps1 only when the user pastes
# a one-time Tailscale key that the helper sent. Sets up:
#   - Tailscale, joined to the helper's private network with that key
#   - Windows OpenSSH server: keys only, reachable only from Tailscale addresses, PowerShell as shell
#   - RustDesk, for screen sharing when the helper calls
# To remove all access: delete the device in the helper's Tailscale admin page, then uninstall Tailscale,
# "OpenSSH Server" (Settings > Optional features) and RustDesk.
param(
    [string]$KeyFile = '',
    [string]$UserHome = $HOME,
    [string]$KeysUrl = 'https://github.com/ElayBarLev.keys',
    [switch]$SkipTailscale,
    [switch]$SkipRustDesk
)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
function Say([string]$Text, [string]$Color = 'Gray') { Write-Host $Text -ForegroundColor $Color }
function Native([scriptblock]$Command) {
    # Windows PowerShell 5.1 turns a program's error output into exceptions under 'Stop'; rely on the exit code instead.
    $ErrorActionPreference = 'Continue'
    & $Command
}
function Winget([string]$Id) {
    Native { winget install --id $Id -e --silent --accept-package-agreements --accept-source-agreements --disable-interactivity | Out-Null }
    if ($LASTEXITCODE -ne 0 -and $LASTEXITCODE -ne -1978335189) { throw "winget could not install $Id ($LASTEXITCODE)" }  # second code: already installed
}

try {
    # The helper's public keys. Without them nothing is opened.
    $keys = (Invoke-RestMethod $KeysUrl -UseBasicParsing | Out-String).Trim()
    if ($keys -notmatch '^(ssh-ed25519|ssh-rsa|ecdsa-sha2-)') { throw "No public key found at $KeysUrl" }

    if (-not $SkipTailscale) {
        Say "Tailscale..."
        $authKey = (Get-Content $KeyFile -Raw).Trim()
        Remove-Item $KeyFile -Force -ErrorAction SilentlyContinue
        $tailscale = "$env:ProgramFiles\Tailscale\tailscale.exe"
        if (-not (Test-Path $tailscale)) { Winget 'Tailscale.Tailscale' }
        for ($i = 0; $i -lt 20; $i++) {
            Native { & $tailscale up --authkey $authKey --unattended --hostname "landlord-$($env:COMPUTERNAME.ToLower())" 2>&1 | Out-Null }
            if ($LASTEXITCODE -eq 0) { break }
            Start-Sleep -Seconds 3
        }
        if ($LASTEXITCODE -ne 0) { throw "Tailscale could not connect (the code may have expired)" }
    }

    Say "OpenSSH..."
    $capability = Get-WindowsCapability -Online | Where-Object Name -like 'OpenSSH.Server*' | Select-Object -First 1
    if ($capability.State -ne 'Installed') { Add-WindowsCapability -Online -Name $capability.Name | Out-Null }
    Set-Service sshd -StartupType Automatic
    Start-Service sshd  # creates the default sshd_config on first start

    # Keys only. The first value in sshd_config wins, so these go at the top, before any Match block.
    $config = "$env:ProgramData\ssh\sshd_config"
    $text = Get-Content $config -Raw
    if ($text -notmatch '(?m)^PasswordAuthentication no') {
        Set-Content -Path $config -Value ("PasswordAuthentication no`r`nKbdInteractiveAuthentication no`r`nPubkeyAuthentication yes`r`n" + $text) -Encoding ascii
    }
    # Administrators use this file; it must be readable only by Administrators and SYSTEM (by SID: names are translated).
    $adminKeys = "$env:ProgramData\ssh\administrators_authorized_keys"
    Set-Content -Path $adminKeys -Value $keys -Encoding ascii
    Native { icacls $adminKeys /inheritance:r /grant '*S-1-5-32-544:F' /grant '*S-1-5-18:F' | Out-Null }
    if ($LASTEXITCODE -ne 0) { throw 'Could not protect the keys file' }
    # A standard (non-admin) account uses its own file instead.
    New-Item -ItemType Directory -Force -Path "$UserHome\.ssh" | Out-Null
    Set-Content -Path "$UserHome\.ssh\authorized_keys" -Value $keys -Encoding ascii
    New-ItemProperty -Path 'HKLM:\SOFTWARE\OpenSSH' -Name DefaultShell -PropertyType String -Force `
        -Value "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe" | Out-Null
    # Reachable only from the private Tailscale network.
    $rule = Get-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -ErrorAction SilentlyContinue
    if ($rule) { $rule | Set-NetFirewallRule -RemoteAddress '100.64.0.0/10' -Enabled True }
    else { New-NetFirewallRule -Name 'OpenSSH-Server-In-TCP' -DisplayName 'OpenSSH Server (sshd)' -Direction Inbound -Protocol TCP `
            -LocalPort 22 -Action Allow -RemoteAddress '100.64.0.0/10' | Out-Null }
    Restart-Service sshd

    if (-not $SkipRustDesk) {
        Say "RustDesk..."
        Winget 'RustDesk.RustDesk'
    }
    Say "Done." 'Green'
    exit 0
} catch {
    Say "Problem: $($_.Exception.Message)" 'Red'
    Start-Sleep -Seconds 8
    exit 1
}
