# My Money installer (Windows). Puts the skill in your Claude skills folder, then runs setup.
#   irm https://raw.githubusercontent.com/cercit/my-money-skill/main/install.ps1 | iex
# While the repo is private, testers who are signed in to gh can run this file directly.
$ErrorActionPreference = "Stop"
$dest = "$HOME\.claude\skills\money"

if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "Python is not installed. Get Python 3.10 or newer from python.org (tick 'Add to PATH'), then run this again."
    return
}
if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "Git is not installed. Get it from git-scm.com, then run this again."
    return
}

if (Test-Path "$dest\.git") {
    Write-Host "Updating $dest"
    git -C $dest pull --ff-only
} else {
    New-Item -ItemType Directory -Force (Split-Path $dest) | Out-Null
    $useGh = $false
    if (Get-Command gh -ErrorAction SilentlyContinue) {
        gh auth status *> $null
        if ($LASTEXITCODE -eq 0) { $useGh = $true }
    }
    if ($useGh) { gh repo clone cercit/my-money-skill $dest }
    else { git clone https://github.com/cercit/my-money-skill.git $dest }
}

python "$dest\scripts\setup.py"
