' Double-clic : installe (si besoin) la derniere version de Mat & Methode sur ce PC, puis l'ouvre.
' Aucune fenetre de commande : le script est lance en mode cache. Les donnees restent dans le dossier partage (a cote de ce fichier).
' lanceur.ps1 est lu puis execute comme une commande : pas d'avertissement de securite pour un fichier venu de SharePoint.
Dim sh, fso, dossier, cmd
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
dossier = fso.GetParentFolderName(WScript.ScriptFullName)
sh.Environment("Process")("MM_PARTAGE") = dossier
cmd = "powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -Command " & _
  """$d=$env:MM_PARTAGE.TrimEnd('\'); & ([scriptblock]::Create([IO.File]::ReadAllText((Join-Path $d 'lanceur.ps1'),[Text.Encoding]::UTF8)))"""
sh.Run cmd, 0, False
