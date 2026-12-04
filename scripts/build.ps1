# scripts/build.ps1
# Build + zip d'une (ou des) marque(s) Anonymator.
#   .\scripts\build.ps1 cap | cuma | dev | all [-HorsRelease]
#
# Un build cap / cuma / all est une release : il doit sortir du commit qui porte
# le tag v<version>, sans fichier modifie (python -m anonymator.release check).
# -HorsRelease passe outre pour un essai : l'archive est alors marquee
# « -hors-release » et ne doit pas etre diffusee.
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('cap', 'cuma', 'dev', 'all')]
    [string]$Brand,
    [switch]$HorsRelease
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
$python = Join-Path $root '.venv\Scripts\python.exe'
$spec = Join-Path $root 'anonymator.spec'

# Version lue depuis anonymator/__init__.py (source de vérité unique)
$initPy = Join-Path $root 'anonymator\__init__.py'
$version = (Select-String -Path $initPy -Pattern '__version__\s*=\s*"([^"]+)"').Matches[0].Groups[1].Value

# Garde-fou : la version affichee par l'exe (__version__) doit etre celle du
# code compile. Refus si le commit ne porte pas le tag v$version ou si des
# fichiers suivis sont modifies.
$suffix = ''
if ($Brand -ne 'dev') {
    if ($HorsRelease) {
        $suffix = '-hors-release'
        Write-Warning "Build hors release : archive marquee '$suffix', a ne pas diffuser."
    } else {
        Push-Location $root
        try { & $python -m anonymator.release check } finally { Pop-Location }
        if ($LASTEXITCODE -ne 0) {
            throw "Build refuse (voir ci-dessus). Pour un simple essai : .\scripts\build.ps1 $Brand -HorsRelease"
        }
    }
}

$meta = @{
    cap  = @{ exe = 'capnonyme';  zip = "CAPnonyme-v$version$suffix.zip" }
    cuma = @{ exe = 'cumanonyme'; zip = "CumAnonyme-v$version$suffix.zip" }
    dev  = @{ exe = 'anonymator'; zip = $null }
}
$targets = if ($Brand -eq 'all') { @('cap', 'cuma') } else { @($Brand) }

foreach ($b in $targets) {
    Write-Host "== Build $b (v$version) =="
    $env:ANONYMATOR_BUILD_BRAND = $b
    & $python -m PyInstaller --noconfirm $spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller a echoue pour la marque '$b'" }

    $zip = $meta[$b].zip
    if ($zip) {
        $distDir = Join-Path $root "dist\$($meta[$b].exe)"
        # LICENSE visible a la racine du dossier distribue (AGPL) - cf. docs/RELEASE.md.
        # Le .spec le place dans _internal\ ; on le copie a cote de l'exe avant de zipper.
        $lic = Join-Path $distDir '_internal\LICENSE'
        if (Test-Path $lic) { Copy-Item $lic (Join-Path $distDir 'LICENSE') -Force }
        # Jeu d'exemples (donnees fictives) visible a la racine, a cote de l'exe :
        # l'utilisateur peut essayer l'app tout de suite. L'app ne les lit pas au
        # runtime, inutile donc de les enfouir dans _internal via le .spec.
        $examples = Join-Path $root 'exemples'
        if (Test-Path $examples) {
            Copy-Item $examples (Join-Path $distDir 'exemples') -Recurse -Force
        }
        $zipPath = Join-Path $root "dist\$zip"
        if (Test-Path $zipPath) { Remove-Item $zipPath -Force }
        Compress-Archive -Path $distDir -DestinationPath $zipPath
        Write-Host "Zip cree : $zipPath"
    }
}
Remove-Item Env:\ANONYMATOR_BUILD_BRAND -ErrorAction SilentlyContinue
Write-Host "Termine."
