# Lanceur de Mat & Méthode : installe en LOCAL (%LOCALAPPDATA%\MatMethode) la version publiée à côté de ce script, puis ouvre l'application.
#  - la 1re fois et à chaque nouvelle version : copie du .zip (un seul fichier, donc fiable avec OneDrive) puis décompression sur le disque du PC ;
#  - ensuite : ouverture directe depuis le disque local (quelques secondes), sans passer par OneDrive ni par l'analyse de milliers de fichiers ;
#  - les données (dossier donnees\) restent dans le dossier partagé, à côté de ce script.
$ErrorActionPreference = "Stop"
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.IO.Compression.FileSystem
# dossier partagé : transmis par Lancer_MatMethode.bat (le script est exécuté comme une commande, sans chemin propre)
if ($env:MM_PARTAGE) { $Partage = $env:MM_PARTAGE.TrimEnd('\') } else { $Partage = Split-Path -Parent $MyInvocation.MyCommand.Path }
$Base = Join-Path $env:LOCALAPPDATA "MatMethode"
$Apps = Join-Path $Base "app"
$Temp = Join-Path $Base "temp"
$Journal = Join-Path $Base "lanceur.log"
New-Item -ItemType Directory -Force -Path $Apps, $Temp | Out-Null

function Noter($texte) {
    try { Add-Content -Path $Journal -Encoding UTF8 -Value ("{0}  {1}" -f (Get-Date -Format "yyyy-MM-dd HH:mm:ss"), $texte) } catch { }
}
function Reessayer($etiquette, [scriptblock]$action) {
    # OneDrive peut encore télécharger / verrouiller le fichier : on réessaie quelques fois avant d'abandonner
    for ($i = 1; $i -le 6; $i++) {
        try { & $action; return } catch {
            Noter "$etiquette (essai $i/6) : $($_.Exception.Message)"
            if ($i -eq 6) { throw "Impossible d'accéder au fichier : $etiquette`n($($_.Exception.Message))`nVérifie que le dossier est entièrement synchronisé par OneDrive (coches vertes), ferme les autres Mat & Méthode ouverts, puis réessaie." }
            Start-Sleep -Seconds 5
        }
    }
}
function Numero($texte) {
    try { return [version]$texte } catch { return [version]"0.0" }
}
function Fenetre-Attente($texte) {
    $f = New-Object System.Windows.Forms.Form
    $f.Text = "Mat & Méthode"
    $f.StartPosition = "CenterScreen"
    $f.FormBorderStyle = "FixedDialog"
    $f.ControlBox = $false
    $f.TopMost = $true
    $f.ClientSize = New-Object System.Drawing.Size(460, 90)
    $l = New-Object System.Windows.Forms.Label
    $l.Text = $texte
    $l.AutoSize = $false
    $l.Dock = "Fill"
    $l.TextAlign = "MiddleCenter"
    $l.Font = New-Object System.Drawing.Font("Segoe UI", 10)
    $f.Controls.Add($l)
    $f.Show()
    [System.Windows.Forms.Application]::DoEvents()
    return $f
}

$Verrou = New-Object System.Threading.Mutex($false, "MatMethodeInstallation")
$Attente = $null
$Ok = $false
try {
    # une seule installation à la fois sur ce PC (deux double-clics rapprochés)
    if (-not $Verrou.WaitOne(180000)) { throw "Une autre installation de Mat & Méthode est en cours sur ce PC. Réessaie dans une minute." }

    # nettoyage automatique des restes d'installations ratées (dossier .tmp, version sans ok.txt = jamais terminée, zip abandonné)
    # ne touche jamais une version complète (marqueur ok.txt), donc jamais une version en cours d'utilisation
    try {
        Get-ChildItem -Path $Apps -Directory -ErrorAction SilentlyContinue | Where-Object {
            $_.Name -like "*.tmp" -or -not (Test-Path (Join-Path $_.FullName "ok.txt")) } | ForEach-Object {
            Noter "Nettoyage : $($_.Name)"
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $_.FullName }
        Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $Base "telechargement.zip")
    } catch { Noter "Nettoyage : $($_.Exception.Message)" }

    $Publiee = $null
    try { $Publiee = Get-Content -Path (Join-Path $Partage "version.json") -Raw -Encoding UTF8 | ConvertFrom-Json } catch { Noter "version.json illisible : $($_.Exception.Message)" }
    $Prets = @(Get-ChildItem -Path $Apps -Directory -ErrorAction SilentlyContinue | Where-Object { Test-Path (Join-Path $_.FullName "ok.txt") } |
        Sort-Object { Numero $_.Name } -Descending)

    if ($Publiee -and $Publiee.version) {
        $Version = [string]$Publiee.version
        $Dest = Join-Path $Apps $Version
        if (-not (Test-Path (Join-Path $Dest "ok.txt"))) {
            $Attente = Fenetre-Attente "Installation de la version $Version sur ce PC (une seule fois)…`nPatiente environ 30 secondes."
            Noter "Installation de la version $Version"
            $Zip = Join-Path $Partage ([string]$Publiee.zip)
            if (-not (Test-Path $Zip)) { throw "Le fichier $($Publiee.zip) est introuvable dans le dossier partagé (synchronisation OneDrive en cours ?)." }
            $Copie = Join-Path $Base "telechargement.zip"
            Remove-Item -Force -ErrorAction SilentlyContinue $Copie
            Reessayer $Zip { Copy-Item -Path $Zip -Destination $Copie -Force }      # force aussi OneDrive à télécharger le fichier
            if ($Publiee.sha256) {
                $Empreinte = (Get-FileHash -Path $Copie -Algorithm SHA256).Hash
                if ($Empreinte -ne ([string]$Publiee.sha256).ToUpper()) { throw "Le fichier de mise à jour est incomplet (synchronisation OneDrive en cours). Réessaie dans quelques minutes." }
            }
            # décompression DIRECTEMENT dans le dossier final (pas de renommage : l'antivirus qui analyse les fichiers neufs bloque souvent
            # le renommage d'un dossier -> « accès refusé ») ; ok.txt est écrit en dernier : sans lui, la version n'est pas considérée comme installée
            if (Test-Path $Dest) { Reessayer $Dest { Remove-Item -Recurse -Force $Dest } }
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue "$Dest.tmp"      # reste d'une ancienne tentative
            Reessayer $Dest { [System.IO.Compression.ZipFile]::ExtractToDirectory($Copie, $Dest) }
            Set-Content -Path (Join-Path $Dest "ok.txt") -Value $Version -Encoding ASCII
            Remove-Item -Force -ErrorAction SilentlyContinue $Copie
            # on garde les 2 versions les plus récentes (une ancienne peut encore tourner chez quelqu'un qui n'a pas fermé l'appli)
            $Tous = @(Get-ChildItem -Path $Apps -Directory | Sort-Object { Numero $_.Name } -Descending)
            if ($Tous.Count -gt 2) { $Tous | Select-Object -Skip 2 | ForEach-Object { Remove-Item -Recurse -Force -ErrorAction SilentlyContinue $_.FullName } }
            Noter "Version $Version installée"
        }
    }
    elseif ($Prets.Count -gt 0) {
        $Dest = $Prets[0].FullName
        Noter "Dossier partagé illisible : ouverture de la version locale $($Prets[0].Name)"
    }
    else {
        throw "Impossible de lire version.json dans le dossier partagé et aucune version n'est installée sur ce PC.`nVérifie que le dossier est bien synchronisé (coches vertes dans l'Explorateur)."
    }

    $Exe = Join-Path $Dest "MatMethode.exe"
    if (-not (Test-Path $Exe)) { throw "MatMethode.exe est introuvable dans $Dest" }
    $env:MATMETHODE_DOSSIER = $Partage      # les données restent dans le dossier partagé
    $env:MATMETHODE_TEMP = $Temp            # fichiers temporaires en local
    Start-Process -FilePath $Exe -WorkingDirectory $Dest
    $Ok = $true
}
catch {
    Noter "ÉCHEC : $($_.Exception.Message)  |  $($_.InvocationInfo.PositionMessage)"
    [System.Windows.Forms.MessageBox]::Show("Mat & Méthode n'a pas pu démarrer :`n`n$($_.Exception.Message)`n`nDétail : $Journal", "Mat & Méthode", "OK", "Error") | Out-Null
}
finally {
    if ($Attente) { try { $Attente.Close() } catch { } }
    try { $Verrou.ReleaseMutex() } catch { }
}
if (-not $Ok) { exit 1 }
