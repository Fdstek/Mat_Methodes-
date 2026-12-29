# Mat & Méthode — mémo pour Claude Code

Application de bureau Windows 11 (Python, PySide6) livrée en `.exe` portable sur SharePoint.
Elle sert à décrire une manip de prétraitement étape par étape (le flux), puis à générer le « Matériel et méthodes »
(sections 2.1 à 2.4), le PDF du rapport (avec le schéma du flux), le Word, et le PDF « Protocole » (document de paillasse, onglet Protocole).
Les données sont partagées entre plusieurs utilisateurs.
Utilisateur : Pierre BURGUN, technicien de labo, francophone. **Toute l'interface, les documents et les réponses sont en français**, sans jargon.
Le cahier des charges complet est dans `docs/cahier_des_charges/`.

## Règles de travail
- Branche de développement : `claude/new-session-d3mduz`. Pull request vers `main` **seulement sur demande**.
- L'utilisateur fusionne souvent `main` dans la branche : avant de pousser, faire `git fetch origin claude/new-session-d3mduz`, puis un rebase, puis un push normal. **Jamais de force-push** (il a déjà été refusé).
- Après chaque modification :
  `ruff check . && QT_QPA_PLATFORM=offscreen python3 -m pytest -q` (environ 117 tests, à peu près 100 s, tous verts attendus).
- Dans un conteneur neuf, installer d'abord :
  `pip install --break-system-packages -r requirements.txt PySide6 pytest-qt ruff pyinstaller openpyxl`
  puis `apt-get install -y libegl1 libgl1 libxkbcommon0 libfontconfig1 libdbus-1-3`.
- Pour les captures Qt hors écran : appeler `QTest.qWait(...)` avant `grab()`. Pour vérifier qu'il n'y a pas de débordement horizontal, comparer `minimumSizeHint().width()` à la largeur disponible.
- `widgets.bouton()` double déjà les `&` : y écrire `&` ; seul un `setText` direct sur un QPushButton (ex. le menu) demande `&&`. Dans le QSS, cibler les widgets par `#objectName` pour éviter les fuites de style.
- Après une PR : s'abonner (`subscribe_pr_activity`) et programmer une vérification avec `send_later` (environ 50 min) ; l'annuler une fois la PR fusionnée.

## Pile technique
- Python 3.12 ou 3.13, PySide6 avec une feuille de style Fluent maison (`ui/theme.py`, aucune bibliothèque GPL), pydantic v2.
- reportlab (PDF), python-docx et Pillow (Word, image du flux), pdfplumber (extraction), openpyxl (Scirius), pywin32 (Excel COM, Windows seulement).
- Construction : `build/build.ps1`, enregistré en **UTF-8 avec BOM et en CRLF**. Il garde la fenêtre ouverte à la fin et écrit `build\build.log` ; `build\Construire.bat` le lance par double-clic. Il cherche `py -3.12`, puis `py -3.13`, puis `python`, crée un venv, lance pytest, puis PyInstaller avec `build/MatMethode.spec` (`--onedir --windowed`).
  Le résultat est `build\dist\MatMethode_1.0\` (essai direct) et surtout `build\publication\` : `MatMethode_<version>.zip` + `version.json` (version, zip, sha256, date) +
  `Lancer_MatMethode.vbs` (sans fenêtre noire ; le `.bat` identique reste en secours) + `Lancer_MatMethode.bat` + `lanceur.ps1` (sources dans `build/lanceur/`, UTF-8 avec BOM et CRLF). Tout nouveau fichier de `mat_methode/data/` doit être ajouté au `.spec`.
- Distribution (depuis la 1.14.0) : on dépose sur SharePoint, à côté de `donnees\`, le CONTENU de `build\publication\` (plus de dossier `_internal` de milliers de fichiers :
  OneDrive les téléchargeait un par un, 25 min d'ouverture ou échec). Les collègues double-cliquent `Lancer_MatMethode.vbs` : `lanceur.ps1` installe le zip dans
  `%LOCALAPPDATA%\MatMethode\app\<version>` (marqueur `ok.txt`, 2 versions gardées, empreinte SHA-256 contrôlée, verrou `MatMethodeInstallation`), puis lance l'exe avec
  `MATMETHODE_DOSSIER` (= dossier partagé, données) et `MATMETHODE_TEMP` (temp local). Le `.bat` lit `lanceur.ps1` et l'exécute comme une commande (`-Command`, dossier partagé transmis par `MM_PARTAGE`) : pas d'avertissement « script non approuvé » (marque Internet des fichiers SharePoint). Hors ligne : ouvre la dernière version locale. `mise_a_jour.py` : l'appli compare sa
  version à `version.json` et prévient (message non bloquant, `__main__.prevenir_mise_a_jour`). Le lanceur n'a pas pu être exécuté sous Linux : à vérifier sous Windows.

## Données (à côté de l'exe, sans base SQLite)
- `donnees\reglages.json` : écriture atomique, contrôle de `rev`, fusion à trois voies (`storage/fusion.py`, `LISTES`).
- `donnees\manips\<id>\vNNNNNN_<poste>_<alea>.json` : **un fichier par version, jamais réécrit** (`storage/versions.py`) ; chaque fichier commence par `"parents"` ; la version courante est celle dont aucune autre ne découle ; deux versions courantes = conflit à trancher (`Stockage.versions_en_conflit / resoudre_conflit`, dialogue `choisir_version`) ; élagage à 25 versions ; l'ancien format (`<id>.json`) est converti au 1er lancement (originaux dans `manips\_ancien`).
- `verrous\` (battement de 30 s, expiration à 3 min), `preferences\<user>.json`, `sauvegardes\AAAA-MM-JJ` (gardées 10 jours).
- `exports\Protocoles\` et `exports\bug\` (export « Bugs et idées » ; les données JSON vont dans `exports\` ; partagés, pas de dossier par personne ; le document s'ouvre après l'export). On y trouve aussi `cache\` (Scirius, 30 min), `logs\` et `temp\` (TMP et TEMP y sont redirigés).
- `SCHEMA_DONNEES = 22` (5-6 : états, commentaire d'échantillon ; 7 : statuts fixes Brouillon / Validée / En cours / Réalisée / Annulée, `Reglages.ordre_protocoles` ; 8 : `Reglages.ordre_tags` ; 9 : `Reglages.couleurs_tags` ; 10 : `Reglages.couleurs_types` ; 11 : `Contexte.emplacement` ; 12 : `Manip.statuts` (historique des statuts) ; 13 : `Contexte.experience`, `Contexte.attribue`, `Personne.manipule` ; 14 : `Personne.fait_mm`, `Demande.tags` ; 15 : `Manip.paralleles`, `Etape.parallele_id / voie_id`, `ReactifEtape.unite`, `Reglages.unites_reactifs / vitesses_agitation` ; 16 : `Operation.defauts`, `Reglages.vitesses_rcf / unites_duree`, `Etape.duree_unite / vitesse_unite` ; 17 : `Voie.part / part_unite / autres`, `Etape.apports` ; 18 : manips en un fichier par version ; 19 : `Reglages.conditions_materiel` ; 20 : `Communes.vitesse_unite` ; 21 : `ReactifEtape.contact / consigne` ; 22 : `Reglages.modeles_grandes_etapes`) (dans `mat_methode/__init__.py`). Une version plus ancienne de l'application refuse un fichier plus récent. Incrémenter ce numéro à chaque ajout de champ persistant.
- Identité : l'IGG est lu dans le chemin OneDrive ou dans USERPROFILE (`C:\Users\<IGG>`), en majuscules. Le nom affiché vient de `reglages.personnes`.

## Carte du code (`mat_methode/`)
- `domain/models.py` : `Reglages` (personnes, labos, analyses, opérations, matériels, réactifs, volumes, grandes étapes, catégories « À faire », Scirius), `Manip`, `Etape` (avec `groupe_id`), `Groupe` (grande étape), `Tache`, `RapportEmis`.
- `domain/regles.py` : étiquettes S + n° d'étape (S2, S3a…), grandes étapes (`blocs`, `creer_groupe`, `placer_dans_groupe`…), copie des conditions de l'étape précédente, référence automatique `PB-2026-10-31-01` (initiales du donneur d'ordre), `dupliquer`, avertissements.
- `domain/reglages_ops.py` : renommer, ajouter ou supprimer les éléments des Réglages ; « non réalisée » ; archivage.
- `domain/journal.py` : modifications après le lancement d'une manip.
- `report/rapport.py` (texte 2.1 à 2.4, **une idée par ligne** séparée par `\n`), `report/html.py`.
- `exports/pdf.py` (`ecrire_pdf`, `word.py`, `report/html.py`, `markdown` : **plus appelés par l'interface** depuis 1.14.0, code conservé car `protocole.py` réutilise les blocs communs) (blocs communs : `styles`, `document`, `cartouche`, `Flux`…), `exports/protocole.py` (Protocole de paillasse : échantillons dans chaque phase, cases à remplir à la main), `exports/word.py`, `exports/echange.py` (JSON).
- `scirius_sql.py` : **source principale** = extraction de la base STARLIMS, fichier `stock_items.csv` du dossier DataScirius (le même que le logiciel
  Fractionnement ; port de son `export_scirius.py` et `scirius_csv.py`). Dossier cherché : préférence `Reglages.scirius_fichier` (dossier ou .csv), puis `…\DataScirius`
  voisin de l'application (jusqu'à 4 niveaux au-dessus), puis `BioHub - Pretreatement\25-Outils\DataScirius` sous le OneDrive. `mettre_a_jour_csv` interroge la base
  (pyodbc, requête SQL identique) avec `Scirius_PROD.env` du même dossier (jamais dans le dépôt) : écriture atomique, verrou `export.lock`, jamais de remplacement si
  la base ne renvoie rien, journal `maj_scirius.log`. Mise à jour automatique au préchargement si le CSV a plus de `SCIRIUS_MAJ_HEURES` (4 h) ; boutons
  « Mettre à jour depuis la base Scirius » (recherche Scirius, Réglages) ; `MatMethode.exe --maj-scirius` (sans fenêtre, tâche planifiée). Tests : fausse base `FauxPyodbc`.
- `scirius.py` : `SourceScirius.lire` essaie d'abord l'extraction (`scirius_sql`), puis, **en secours**, le classeur `Suivi enregistrements scirius.xlsx`
  (feuille « Suivi General », en-tête en ligne 8 ; fichier choisi, fichier synchronisé, Excel COM, copie partagée).
  - Le n° Scirius est « N° Stock item » (CSV) ou « Stock Item » (classeur) ; le nom vient de « Product name » (CSV), ou du classeur : « Product Name souhaité » puis « Nom du produit ».
  - Filtre par défaut sur les destinataires C.LACOUX et P.BURGUN ; `dest_correspond` accepte aussi « Pierre BURGUN » / « BURGUN Pierre » (la base écrit le nom complet).
  - Le projet de référence est `Fdstek/Fractionnement`.
- `storage/` : chemins, stockage, fusion.
- `ui/` :
  - `fenetre.py` : navigation et exports ;
  - menu : Mat & Méthode (`page_manips.py` : onglets Manips / Réalisés / Archivées ; **on n'archive que depuis ici**) › Édition (`page_flux.py`) ;
    Protocole (`page_listes.PageProtocoles` : onglets À réaliser / Réalisés) › Édition (`page_protocole.py`, aperçu ou « Modifier » avec un 2e `PageFlux`) ;
    Suivi (`page_suivi.py`) ; Réglages. **Plus de page Rapport** (supprimée en 1.14.0) ;
  - statuts fixes dans `domain/models.py` (`STATUTS`, `STATUTS_DEFINITION`, `STATUTS_PROTOCOLE`, anciens états convertis à la lecture) ;
    `regles.protocoles / changer_statut / deplacer_protocole` ; `Controleur.changer_statut` (« En cours » lance la manip ; **« Réalisée » refusé sans n° d'expérience**) ;
  - `page_manips.py` : liste « Définition Mat & Méthode » (colonne Statut) ;
  - `page_flux.py` : édition du flux, Scirius, réactifs, matériel, « À faire » ; `contexte` (definition / protocole), `consultation`
    (vue en lecture via `widgets.figer`, sauf `edition` = « Modifier »), bandeau de statut ;
  - `Fenetre.choix` : manip choisie par section ; une sous-section n'est active qu'après « Ouvrir » dans sa liste (`choisie`) ;
  - `page_rapport.py` : seulement les cartes de Protocole › Édition (résultats d'analyses, figures ana explorer, photos SamplesTEK, `ligne_emis`) ;
  - `page_protocole.py` : même vue que Flux en lecture (2e `PageFlux`, contexte protocole) ; Modifier, statut et export dans le bandeau fixe ;
  - `page_reglages.py` : cartes des Réglages (ordre par personne : préférence `ordre_reglages`) ;
  - `colonnes.py` : colonnes communes des tableaux (donneur d'ordre, type, tags) ;
  - `widgets.py` : `SansMolette`, `ListeSaisie`, `ChipSupprimable`, `Expander` ;
  - `dialogues.py`, `controleur.py`.
- `tests/` : pytest et pytest-qt. Les références `docs/cahier_des_charges/exemples/rapport_attendu.md/.html` sont à régénérer si le texte du rapport change.

## État au 08/12/2026
- Lots livrés et fusionnés jusqu'à la PR n° 42 ; la construction de l'exe sous Windows réussit (02/11).
- Lot du 04/11 11h38 (écran d'ouverture `ui/demarrage.py` ; historique des statuts `Manip.statuts`, `regles.noter_statut`,
  `reglages_ops.texte_statut / journal_complet`, bandeau, Rapport, journal, export JSON « statuts », PDF / Word / protocole
  « Historique des statuts ») : poussé sur la branche.
- Lot du 04/11 18h20 (version 1.1.0) : journal « Bugs et idées » (`domain/demandes.py`, `storage/demandes.py`, `ui/page_demandes.py`, dossier
  `donnees\demandes`, export .md) ; n° d'expérience et « Attribuée à » (`Personne.manipule` = en tête de liste) ; filtres à choix multiples
  (`colonnes.Filtres`, `ListeMulti`) dans Définition, Protocole, Rapport ; colonne « Étapes » (`regles.reperes_etapes`) ; duplicata = donneur d'ordre
  de la personne connectée ; `VERSION`, `DATE_VERSION`, `NOUVEAUTES` dans `mat_methode/__init__.py` (à mettre à jour à chaque lot) ; écran d'ouverture
  affiché avant les modules lourds : poussé sur la branche.
- Lot du 04/11 19h33 (version 1.1.1) : menu « Mat & Méthode › Édition » (icônes dessinées par `fenetre.icone_menu`, volet de 215 px) ;
  prénoms (`texte.prenom`) et tags de couleur pour donneur / attribué / étapes ; `ListeMulti` à cases dans le menu (reconstruction à la fermeture) ;
  « Fait des manips » remonte la personne dans `Reglages.personnes` ; Bugs et idées : export des seules « Nouvelle » (fichier daté) puis
  statut « À vérifier » (ancien « En cours » converti) : poussé sur la branche.
- Lot du 04/11 20h48 (version 1.2.0) : glisser-déposer (`ui/glisser.py` : `Poignee`, `rendre_cible`, `rendre_source` ; `regles.deplacer_etape_vers /
  deplacer_groupe_vers / deplacer_echantillon_vers`) ; `colonnes.resume_manip` partagé par Mat & Méthode et Protocole ; `bloc_a_faire` dans les PDF / Word
  (clé JSON `a_faire`) ; demandes : tags `MENUS_DEMANDE`, modification, consigne dans le .md ; `Filtres.barre` (rangées de tags donneur / attribué) ;
  `Personne.fait_mm` / `Reglages.donneurs_proposes` : poussé sur la branche.
- Lot du 05/11 (version 1.3.0) : étapes en parallèle (`Manip.paralleles` : `Parallele` à 2-4 `Voie` ; `Etape.parallele_id / voie_id` ; un bloc est
  d'un seul tenant dans `Manip.etapes`, classé par voie, `regles.normaliser` ; `regles.segments / creer_parallele / placer_dans_voie /
  sortir_de_parallele / defaire_parallele` ; jamais dans une grande étape) ; l'étape qui suit le bloc les réunit ; disposition du schéma
  `exports/disposition.py` (PDF `Flux`, Word `image_flux`, schéma réduit pour tenir sur une page) ; texte du rapport (`phrase_paralleles`, « voie A, en
  parallèle », « réunion des voies A et B ») ; éditeur : `PageFlux._bloc_parallele`, choix « Où ajouter l'étape ? » (`voie_cible`).
  Unités des réactifs (`ReactifEtape.quantite_complete`) et vitesses d'agitation (`ChoixVitesse`) gérées dans Réglages : poussé sur la branche.
- Lot du 05/11 10h28 (version 1.4.0) : menu d'ajout d'opération sous l'endroit concerné (`PageFlux._panneau_ajout / _ligne_avec_menu`) ; matière par voie
  (`Voie.part`, `Matiere`, `Etape.apports`, `domain/volumes.py` : `volumes_par_etape`, tableau « Volumes par étape », `_carte_matiere_voie`,
  `_panneau_convergence`) ; `reperes_etapes` inclut les voies (« ∥A ») ; unités de durée (`DUREES`, `Etape.duree_unite`), vitesses en g
  (`Etape.vitesse_unite`, `Reglages.vitesses_rcf`), conditions par défaut des opérations (`Operation.defauts`, `regles.appliquer_defauts_operation`,
  `dialogues.conditions_operation`) : poussé sur la branche.
- Lot du 05/11 (version 1.5.0) : fin des copies de conflit OneDrive (`storage/versions.py`, `Stockage.tetes / lister / enregistrer_manip /
  migrer_ancien_format / resoudre_conflit`, `Controleur.resoudre_conflit`, `PageManips._choisir_version`) : poussé sur la branche.
- Lot du 05/11 11h25 (version 1.6.0) : consigne / remarque d'étape dans les cartes du flux et les PDF ; `Phase.parallele / reunion` (détail du flux
  des PDF) ; boutons à côté du titre (`Fenetre._boutons_titre`) ; « Bugs et idées » dans une fenêtre flottante (`Fenetre._fenetre_demandes /
  ouvrir_demandes`, `Qt.Tool`) ; `MENUS_DEMANDE` avec les sous-menus ; `Reglages.conditions_materiel` (`reglages_ops.appliquer_conditions_materiel`,
  carte Réglages › Conditions par matériel) ; tableau de matières `PageFlux._table_matieres` (réactifs d'étape et `Voie.autres` = `ReactifEtape` avec `reference`) : poussé sur la branche.
- Lot du 05/11 (version 1.7.0) : départ par voie quand un bloc en parallèle ouvre le flux (`regles.bloc_au_depart / synchroniser_depart`,
  `volumes.volume_depart_voie`, ids `depart:<voie>` dans `PageFlux.ordre`, `_carte_depart_voie`, `_lignes_matiere_recue`, matière reçue dans
  l'éditeur de la 1re étape de chaque voie) ; schéma des PDF / Word : cartes virtuelles « Départ · voie X » (`pdf.avec_departs`), cadre
  « EN PARALLÈLE », flèches ENTRÉE → cartes → SORTIE : poussé sur la branche.
- Lot du 05/11 (version 1.7.1) : unité de vitesse tr/min ou RCF (g) pour toute agitation (`PageFlux._conditions`, conditions communes :
  `Communes.vitesse_unite`, `_vitesse_commune`) : poussé sur la branche.
- Lot du 05/11 (version 1.8.0, schéma 21) : `ReactifEtape.contact / consigne` (flux, JSON `reactifs_detail`, PDF / Word en puces) ; phases du JSON : `n`,
  `depart_voie` (« Départ · voie X » par voie quand un bloc ouvre le flux), `entree_voies` (échantillons d'entrée seuls) ; `pdf.COULEURS_VOIES` (une couleur par
  voie dans le schéma) ; `volumes.volume_reactifs` (réactifs liquides de l'étape ajoutés au volume, résumé dans `_panneau_convergence`) ; `reglages_ops.auteur`
  (initiales, « ? » si IGG inconnu) ; export « Bugs et idées » avec dossier `<nom>_pieces` ; `colonnes.Pilule(rayon)` pour les tags : poussé sur la branche.
- Lot du 05/11 (version 1.8.1) : `PageFlux._epingler` (colonne « Ton flux » épinglée, suit le défilement de la page) ; `pdf.couleur_phase` (couleur de voie
  dans le détail par phase) ; `ReactifEtape.contact_unite / contact_complet` : poussé sur la branche.
- Lot du 05/11 (version 1.8.2) : `PageFlux._zone_flux` en `widgetResizable` + recalcul de la hauteur à chaque changement de la colonne (cartes écrasées
  après ajout d'un échantillon) ; `widgets.ambre` passe à la ligne si le texte est long : poussé sur la branche.
- Lot du 05/11 (version 1.8.3) : `colonnes.Filtres.statut` (liste à choix multiples « Tous les statuts », par libellé) : poussé sur la branche.
- Lot du 05/11 (version 1.8.4) : carte « Réunion · voies A + B » (`echange.reunion_volumes`, `pdf.avec_departs`, `PageFlux._carte_reunion`).
- Lot du 05/11 (version 1.9.0, schéma 22) : modèles de grandes étapes (`models.ModeleGrandeEtape`, `Reglages.modeles_grandes_etapes`, `regles.modele_depuis_groupe /
  appliquer_modele`, `reglages_ops.enregistrer_modele / renommer_modele / supprimer_modele`, bouton ★ de la grande étape, choix `mo:<nom>` dans « Où ajouter l'étape ? », carte Réglages).
- Lot du 05/11 (version 1.9.1) : `PageFlux._epingler` fixe `contenu.setMinimumHeight(totalHeightForWidth(largeur réelle))` (cartes du flux écrasées sous Windows).
- Lot du 05/11 (version 1.9.2) : `PageFlux._figer_hauteurs` (hauteur minimale explicite des cartes et cadres du flux) ; flèches du schéma PDF (`Flux.draw` : ENTRÉE sous les
  pastilles d'entrée, retour à la ligne au milieu de l'espace, SORTIE vers le haut du libellé).
- Lot du 06/11 (version 1.9.3) : `Phase.reunion_voies` (fiche « Réunion · voies A + B » dans le détail par phase, JSON `reunion_voies`, `pdf.couleur_phase` en vert) ;
  `volumes.reunion_volumes` (déplacée depuis `echange`) ; carte du flux en vert (`PageFlux._carte_reunion`).
- Lot du 06/11 (version 1.9.4) : modèles en tête de « Où ajouter l'étape ? » ; pastille des demandes « Nouvelle » (`Fenetre.maj_pastille_demandes`, `PageDemandes.changement`,
  relecture chaque minute) ; export « Bugs et idées » dans `donnees\exports\bug` (avec des photos : un dossier au nom du .md contient le .md et les photos) ;
  `regles.avertissements` : même n° Aramis dans la même étape = normal, dans des étapes différentes = erreur, n° Scirius en double = toujours une erreur.
- Lot du 09/11 (version 1.10.0, pas de changement de schéma) : résultats d'analyses d'ana explorer (`mat_methode/analyses_ptt.py` : classeur
  « Récapitulatif Analyses PTT.xlsm », onglet « Suivi analyses », en-tête repérée par « N° expérience » + « Produit », unités sur la ligne au-dessus ;
  une ligne par échantillon et par labo, réunies par n° Aramis (sinon n° Scirius exact) ; **depuis la 1.16.0 la recherche se fait par le seul n° d'expérience** (`Resultats.par_experience`, `pour_export(experience, prelevements)`) ; chlore d'ATCO, colonnes BV « Phosphore2 »… en secours ;
  sources : préférence `analyses_fichier` (propre au poste), `%LOCALAPPDATA%\PTTAnalysisExplorer\settings.json` (clé `workbook`), OneDrive ;
  cache `donnees\cache\Cache_Analyses_PTT.json`) ; `Controleur.lire_analyses / resultats_manip / precharger_analyses` (signal `analyses_pretes`) ;
  clé JSON `resultats` ajoutée par `Fenetre._ajouter_resultats` ; `pdf.bloc_resultats` (rapport et protocole), tableau Word, ligne « Résultats Sx » dans les
  phases du protocole ; `page_rapport.carte_resultats` (Rapport et Protocole) ; carte Réglages « Résultats d'analyses ». Tests : `MATMETHODE_SANS_ANALYSES`.
- Lot du 09/11 (version 1.10.1) : tableaux de résultats en « une ligne par échantillon, une colonne par analyse » (`analyses_ptt.tableaux`, coupés toutes les 7
  analyses, 6 dans le Word) ; colonne du flux : ligne « ✓ Phosphore 12,5 ppm · … » sous la pastille (`PageFlux._resultats_flux`, `ligne_resultats`,
  objectName `resultatsEch`, 4 analyses, toutes en infobulle ; colonne seule redessinée par `PageFlux._analyses_lues`).
- Lot du 10/11 (version 1.11.0, pas de changement de schéma ; va avec ana explorer V48, dépôt `Fdstek/ana-explorer`) : lien avec ana explorer
  (`mat_methode/lien_ana.py`) : bouton « 🔎 ana explorer » à côté du n° d'expérience (`PageFlux._ouvrir_ana`, propriété `garder` = actif en lecture) ->
  `%LOCALAPPDATA%\PTTAnalysisExplorer\lien_matmethode\demande.json` (recherche, manip, dossier de retour) ; ana explorer est lancé s'il n'a pas de signe
  de vie récent (`instance.json`, < 15 s) avec le programme de la préférence `ana_explorer_exe` ou la clé `exe` de ses réglages. Retour : PNG + fiche .json
  dans `donnees\analyses\<id manip>\` (`lien_ana.figures / retirer` -> sous-dossier `retirees`) ; `Controleur.figures_ana`, signal `figures_changees`
  (vérification toutes les 3 s) ; `page_rapport.carte_figures` (Rapport et Protocole) ; clé JSON `figures_ana`, `pdf.bloc_figures` (rapport et protocole), images Word.
- Lot du 10/11 (version 1.12.0, pas de changement de schéma) : photos SamplesTEK (dépôt `Fdstek/SamplesTEK-`, non modifié) : `mat_methode/photos_samplestek.py`
  lit en lecture seule `<dossier SamplesTEK>\echantillons.db` (table `photos` : `sample_id` = n° lu sur le QR code, comparé au n° Aramis en majuscules sans espaces ;
  photo retrouvée par son nom sous le dossier si elle a été déplacée) ; dossier = préférence `samplestek_dossier`, sinon `C:\PhotosEchantillons` ;
  `Controleur.photos_samplestek`, `page_rapport.carte_photos / vignette` (Rapport et Protocole), clé JSON `photos` (avec `miniature` réduite dans
  `donnees\temp\photos`), `pdf.bloc_photos` (rapport et protocole), tableau d'images Word ; carte Réglages « Photos SamplesTEK ». Tests : `MATMETHODE_SANS_PHOTOS`.
- Lot du 24/11 (version 1.12.1) : `regles.dupliquer` garde la liste « À faire » (nouveaux identifiants des points).
- Lot du 02/12 (version 1.13.0, pas de changement de schéma) : extraction Scirius depuis la base STARLIMS (`scirius_sql.py`, `SourceScirius`, `Controleur.maj_scirius / scirius_maj_necessaire /
  dossier_scirius`, `dialogues.chercher_scirius(maj=…)`, `dialogues.attendre_fil`, carte Réglages « Fichier Scirius », `--maj-scirius` dans `__main__`, dépendance `pyodbc` sous Windows).
- Lot du 02/12 (version 1.13.1) : `scirius_sql.dossiers_csv` : un dossier ou .csv choisi dans les Réglages est le SEUL utilisé s'il existe ; `Controleur.scirius_maj_necessaire` regarde le CSV de ce dossier ;
  `tests/conftest.py` : `sans_onedrive_reel` (les tests ne lisent jamais le vrai OneDrive du poste ; `scirius_sql` appelle `scirius.racines_onedrive` par le module pour qu'on puisse le remplacer).
- Lot du 08/12 (version 1.14.0, pas de changement de schéma) : lanceur + installation locale + mises à jour automatiques (voir « Distribution » ci-dessus) ;
  `chemins.dossier_application` lit `MATMETHODE_DOSSIER` même en exe, `preparer_temp` lit `MATMETHODE_TEMP` ; `build.ps1` étape 6/6.
- Lot du 10/12 (version 1.15.0, pas de changement de schéma) : onglet Réalisés dans Mat & Méthode (`PageManips.onglet`, `_onglet_de`) ; Protocole : Clôturés -> Réalisés (`PageProtocoles.realises`, statut Réalisée seulement) ;
  n° d'expérience obligatoire pour « Réalisée » (`Controleur.changer_statut`) ; `reglages_ops.archiver_ou_restaurer` rend le statut d'avant l'archivage ; suppression de `PageRapports`, `PageRapport`, du menu Rapport, des exports PDF / Word / texte
  (`Fenetre.exporter_fichier` : seulement « protocole » et « json », `dialogues.FORMATS`) ; `PageProtocole.journal` (bouton « Voir le journal ») ; `regles.rapports_clotures` supprimée.
- Lot du 11/12 (version 1.16.0, pas de changement de schéma) : résultats d'analyses par n° d'expérience uniquement (`analyses_ptt.cle_experience`, `lire_classeur` garde `experience` et `produit`, `VERSION_CACHE` 2,
  `Resultats.pour_export(experience, prelevements)` : une entrée par échantillon, étiquetée S1… si son n° Aramis correspond, sinon son n° Aramis) ; `Controleur._verifier_analyses` (minuteur de 60 s : relit le classeur quand sa date ou sa taille change,
  signal `analyses_pretes`) ; `Controleur.resultats_manip(prelevements, experience)` ; carte Résultats : message sans n° d'expérience.
- Lot du 12/12 (version 1.17.0, pas de changement de schéma) : Protocole › À réaliser : glisser-déposer (`Poignee("protocole")`, `regles.deplacer_protocole_vers`), menu « Trier » (`regles.trier_protocoles`, `CRITERES_TRI_PROTOCOLES`),
  barre de recherche `PageProtocoles.recherche` (`filtres_et_recherche`, Ctrl+F) sur les deux onglets.
- Lot du 29/12 (version 1.18.0, pas de changement de schéma) : page « Suivi » (menu entre Protocole et Réglages, `ui/page_suivi.py`, calculs dans `domain/suivi.py`) : période (mois entiers, seulement
  pour Réalisée / Annulée), `Filtres.barre(statuts=False)`, chiffres clés, barres par tag (`BarreStatuts`, ligne « Sans tag »), `Histogramme` par mois, « À surveiller » (`JOURS_SURVEILLER` = 14).
  Archivée = statut d'avant l'archivage (`statut_effectif`, non comptée s'il est inconnu) ; annulées hors du % ; sans historique, l'ancienneté part de `maj` (« au moins »).
- À vérifier par l'utilisateur sous Windows :
  - le lanceur : 1re installation (≈ 30 s), ouvertures suivantes rapides, mise à jour après publication d'une nouvelle version, message « Mise à jour disponible » ;
  - la lecture réelle du classeur des analyses (Réglages › Résultats d'analyses › « Tester la lecture ») ;
  - les photos SamplesTEK (Réglages › Photos SamplesTEK › « Tester ») : le n° lu sur le QR code doit être le n° Aramis ;
  - l'icône dans la barre des tâches (voir `donnees\logs` : ligne « Icône : … ») ;
  - la lecture réelle de Scirius (Réglages › Fichier Scirius › « Mettre à jour depuis la base Scirius » puis « Tester la lecture ») : pilote ODBC SQL Server, `Scirius_PROD.env`, réseau / VPN ;
  - la police Segoe UI dans les PDF.
- L'utilisateur envoie ses demandes sous forme de fichiers markdown « Correctifs à faire ». Les traiter point par point, envoyer des captures ou des PDF d'exemple, puis proposer la PR.
