@echo off
rem Double-clic : installe (si besoin) la derniere version de Mat & Methode sur ce PC, puis l'ouvre.
rem Les donnees restent dans le dossier partage, a cote de ce fichier.
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0lanceur.ps1"
