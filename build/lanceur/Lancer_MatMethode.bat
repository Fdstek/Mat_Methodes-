@echo off
rem Double-clic : installe (si besoin) la derniere version de Mat & Methode sur ce PC, puis l'ouvre.
rem Les donnees restent dans le dossier partage, a cote de ce fichier.
rem Le script lanceur.ps1 est lu puis execute comme une commande (et non comme un fichier) : Windows ne demande donc pas
rem de confirmation pour un script venu de SharePoint / Internet.
set "MM_PARTAGE=%~dp0"
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command "$d=$env:MM_PARTAGE.TrimEnd('\'); & ([scriptblock]::Create([IO.File]::ReadAllText((Join-Path $d 'lanceur.ps1'),[Text.Encoding]::UTF8)))"
