# My Money installer for Windows. Puts the app in your home folder (my-money), then runs setup,
# which adds the money skill to Claude Code, Codex and/or Antigravity (whichever you have).
#   irm https://raw.githubusercontent.com/cercit/my-money-skill/main/install.ps1 | iex
# While the repo is private, testers signed in to gh can download this file and run it.
$ErrorActionPreference = "Stop"
$dest = "$HOME\my-money"

$py = $null
foreach ($c in @("python", "py")) { if (Get-Command $c -ErrorAction SilentlyContinue) { $py = $c; break } }
if (-not $py) {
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
    $useGh = $false
    if (Get-Command gh -ErrorAction SilentlyContinue) {
        gh auth status *> $null
        if ($LASTEXITCODE -eq 0) { $useGh = $true }
    }
    if ($useGh) { gh repo clone cercit/my-money-skill $dest }
    else { git clone https://github.com/cercit/my-money-skill.git $dest }
}

& $py "$dest\scripts\setup.py"
