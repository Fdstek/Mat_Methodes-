# Construction reproductible de Mat & Méthode (Windows 11 64 bits, Python 3.12 64 bits ; 3.13 accepté).
#   powershell -ExecutionPolicy Bypass -File build\build.ps1     (ou double-clic sur build\Construire.bat)
# La fenêtre reste ouverte à la fin (Entrée pour fermer) ; tout le déroulé est aussi écrit dans build\build.log.
# Résultat : build\publication\  (MatMethode_<version>.zip + version.json + lanceur), à déposer sur SharePoint à côté du dossier donnees\.
#            (build\dist\MatMethode_*\ reste disponible pour un essai direct.)
$ErrorActionPreference = "Stop"
$Racine = Split-Path -Parent $PSScriptRoot
Set-Location $Racine
$Journal = Join-Path $Racine "build\build.log"
try { Start-Transcript -Path $Journal -Force | Out-Null } catch { }
$Ok = $false
try {

    # Python 3.12 conseillé ; 3.13 accepté. On cherche avec le lanceur « py », puis « python ».
    $Python = $null
    foreach ($v in @("3.12", "3.13")) {
        try { & py "-$v" -c "import sys" 2>$null; if ($LASTEXITCODE -eq 0) { $Python = @("py", "-$v"); break } } catch { }
    }
    if (-not $Python) {
        try {
            $ver = & python -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($LASTEXITCODE -eq 0 -and @("3.12", "3.13") -contains $ver) { $Python = @("python") }
        } catch { }
    }
    if (-not $Python) {
        Write-Host ""
        Write-Host "Python 3.12 (64 bits) est introuvable sur ce PC." -ForegroundColor Red
        Write-Host "Installez-le depuis https://www.python.org/downloads/windows/ (« Windows installer (64-bit) »)," -ForegroundColor Red
        Write-Host "en cochant « Add python.exe to PATH », puis relancez ce script dans une NOUVELLE fenêtre PowerShell." -ForegroundColor Red
        throw "Python 3.12 ou 3.13 introuvable"
    }
    Write-Host "Python utilisé : $($Python -join ' ')"

    Write-Host "1/6 Environnement virtuel (.venv-build, réutilisé s'il est déjà complet)"
    $Py = Join-Path $Racine ".venv-build\Scripts\python.exe"
    $Reutilise = $false
    if (Test-Path $Py) {
        try { & $Py -c "import PySide6, reportlab, docx, pdfplumber, openpyxl, pydantic, PyInstaller" 2>$null; if ($LASTEXITCODE -eq 0) { $Reutilise = $true } } catch { }
    }
    if ($Reutilise) {
        Write-Host "  Environnement existant réutilisé (aucun téléchargement nécessaire)."
    } else {
        if (Test-Path .venv-build) { Remove-Item -Recurse -Force .venv-build }
        $PyCmd = $Python[0]
        $PyArgs = @($Python | Select-Object -Skip 1) + @("-m", "venv", ".venv-build")
        & $PyCmd @PyArgs
        if ($LASTEXITCODE -ne 0 -or -not (Test-Path $Py)) { throw "Création de l'environnement virtuel impossible" }
    }

    Write-Host "2/6 Dépendances"
    $Empreinte = (Get-FileHash (Join-Path $Racine "requirements.txt") -Algorithm SHA256).Hash
    $Marque = Join-Path $Racine ".venv-build\requirements.sha"
    if ($Reutilise -and (Test-Path $Marque) -and ((Get-Content $Marque -Raw).Trim() -eq $Empreinte)) {
        Write-Host "  Dépendances déjà à jour : rien à télécharger."
    } else {
        Write-Host "  Téléchargement depuis internet (pypi.org)… si ça échoue : connecte-toi au réseau / VPN de l'entreprise, ou configure le proxy (HTTPS_PROXY)."
        & $Py -m pip install --default-timeout 60 --retries 5 -r requirements.txt pyinstaller
        if ($LASTEXITCODE -ne 0) { throw "pip install a échoué : pypi.org est injoignable depuis ce PC (réseau, VPN ou proxy). Relance quand la connexion fonctionne." }
        $Empreinte | Out-File -Encoding ascii $Marque
    }

    Write-Host "3/6 Tests"
    $env:QT_QPA_PLATFORM = "offscreen"
    & $Py -m pytest -q
    if ($LASTEXITCODE -ne 0) { throw "Les tests ont échoué : construction arrêtée" }
    Remove-Item Env:\QT_QPA_PLATFORM

    Write-Host "4/6 PyInstaller (--onedir --windowed)"
    & $Py -m PyInstaller --noconfirm --clean --distpath build\dist --workpath build\work build\MatMethode.spec
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller a échoué" }

    Write-Host "5/6 Empreinte SHA-256"
    $Dossier = Get-ChildItem build\dist -Directory | Where-Object { $_.Name -like "MatMethode_*" } | Select-Object -First 1
    $Exe = Join-Path $Dossier.FullName "MatMethode.exe"
    $Hash = (Get-FileHash $Exe -Algorithm SHA256).Hash
    "$Hash  MatMethode.exe" | Out-File -Encoding ascii (Join-Path $Dossier.FullName "MatMethode.exe.sha256")
    Write-Host "6/6 Publication : un seul .zip + version.json + lanceur"
    $Version = (& $Py -c "from mat_methode import VERSION; print(VERSION)").Trim()
    $Pub = Join-Path $Racine "build\publication"
    if (Test-Path $Pub) { Remove-Item -Recurse -Force $Pub }
    New-Item -ItemType Directory -Path $Pub | Out-Null
    $NomZip = "MatMethode_$Version.zip"
    $Zip = Join-Path $Pub $NomZip
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    [System.IO.Compression.ZipFile]::CreateFromDirectory($Dossier.FullName, $Zip, [System.IO.Compression.CompressionLevel]::Optimal, $false)
    $HashZip = (Get-FileHash $Zip -Algorithm SHA256).Hash
    # exe + env : lus par la Boîte à outils (widget) qui installe et lance l'appli ; {partage} = dossier partagé (données), {temp} = temp local
    $Json = [ordered]@{ version = $Version; zip = $NomZip; sha256 = $HashZip; date = (Get-Date -Format "yyyy-MM-dd HH:mm"); exe = "MatMethode.exe";
                        env = [ordered]@{ MATMETHODE_DOSSIER = "{partage}"; MATMETHODE_TEMP = "{temp}" } } | ConvertTo-Json
    [System.IO.File]::WriteAllText((Join-Path $Pub "version.json"), $Json, (New-Object System.Text.UTF8Encoding($false)))
    Copy-Item (Join-Path $Racine "build\lanceur\Lancer_MatMethode.bat") $Pub
    Copy-Item (Join-Path $Racine "build\lanceur\Lancer_MatMethode.vbs") $Pub
    Copy-Item (Join-Path $Racine "build\lanceur\lanceur.ps1") $Pub
    Write-Host ""
    Write-Host "Terminé : $Pub"
    Write-Host "SHA-256 de l'exe : $Hash"
    Write-Host "A FAIRE : copier le CONTENU de build\publication\ dans le dossier SharePoint (à côté de donnees\), en remplaçant l'ancien .zip et version.json."
    Write-Host "          Les collègues double-cliquent sur Lancer_MatMethode.vbs (sans fenêtre noire) : la nouvelle version s'installe toute seule chez eux."
    Write-Host "          Ne pas copier MatMethode.exe ni _internal\ dans SharePoint (ils sont dans le .zip). Ne pas écraser donnees\."
    $Ok = $true
}
catch {
    Write-Host ""
    Write-Host "ÉCHEC : $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Le détail est dans $Journal (à m'envoyer si besoin)." -ForegroundColor Red
}
finally {
    try { Stop-Transcript | Out-Null } catch { }
    Write-Host ""
    if ($Ok) { Write-Host "Construction réussie." -ForegroundColor Green } else { Write-Host "Construction NON terminée." -ForegroundColor Red }
    Read-Host "Appuie sur Entrée pour fermer cette fenêtre" | Out-Null
}
if (-not $Ok) { exit 1 }
