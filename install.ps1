# Install this folder for the current Windows user. Never replace an existing skill.
[CmdletBinding(SupportsShouldProcess=$true)]
param([string]$SkillsRoot = (Join-Path $HOME '.agents\skills'))
$ErrorActionPreference = 'Stop'
$name = 'academic-pdf-zh-translator'
$base = [System.IO.Path]::GetFullPath($SkillsRoot)
$target = Join-Path $base $name
$manifest = @('SKILL.md','README.md','requirements.txt','install.ps1','agents\openai.yaml','assets\style.json','references\translation.md','references\layout.md','references\terms.tsv','scripts\paper.py','scripts\analyze.py','scripts\publish.py','scripts\typeset.py','tests\test_workflow.py','scripts\doctor.py','references\exchange.md','platforms\codex.md','platforms\claude-code.md','platforms\trae.md','platforms\doubao.md','platforms\deepseek-harness.md','tools\portable.py','build-windows.cmd','tests\test_portability.py','tests\verification.md')
foreach ($relative in $manifest) {
    $source = Join-Path $PSScriptRoot $relative
    if (-not (Test-Path -LiteralPath $source -PathType Leaf)) { throw "Missing required file $relative" }
}
if (Test-Path -LiteralPath $target) { throw "Already present. No files were overwritten. $target" }
if ($PSCmdlet.ShouldProcess($target, 'Install academic-pdf-zh-translator')) {
    if (-not (Test-Path -LiteralPath $base)) { New-Item -ItemType Directory -Path $base -Force | Out-Null }
    $staging = Join-Path $base ('.partial-' + [guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $staging | Out-Null
    foreach ($relative in $manifest) {
        $source = Join-Path $PSScriptRoot $relative
        $file = Join-Path $staging $relative
        $parent = Split-Path $file -Parent
        if (-not (Test-Path -LiteralPath $parent)) { New-Item -ItemType Directory -Path $parent -Force | Out-Null }
        Copy-Item -LiteralPath $source -Destination $file
        if ((Get-FileHash -LiteralPath $source).Hash -ne (Get-FileHash -LiteralPath $file).Hash) { throw "Copy verification failed for $relative" }
    }
    if ((Split-Path (Resolve-Path -LiteralPath $staging).Path -Parent) -ne (Resolve-Path -LiteralPath $base).Path) { throw 'Unexpected staging path' }
    Rename-Item -LiteralPath $staging -NewName $name
    Write-Output "Installed and verified $target"
}
