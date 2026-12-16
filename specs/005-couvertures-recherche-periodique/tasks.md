# Tâches

- [x] T001 Mettre en pause les sources qui répondent par HTTP 429.
- [x] T002 Ajouter la recherche de couverture vérifiée via GCD et le rapprochement prudent.
- [x] T003 Assurer la relance durable et limitée des fiches qui restent sans couverture.
- [x] T004 Vérifier le chemin automatique, le rapprochement et les régressions.
- [x] T005 Ajouter les couvertures ePagine par ISBN exact et tester un succès ainsi que le repli en présence de son image générique.
- [x] T006 Étendre le sélecteur manuel aux résultats par titre, conserver les vignettes existantes et distinguer l’origine des résultats dans les deux parcours.
- [x] T007 Utiliser la série ou l’auteur pour filtrer les résultats élargis et tester les titres homonymes et les autres tomes de la série.
- [x] T008 Accepter les couvertures jusqu’à 32 Mio, optimiser les images statiques sans recadrage et préserver les petits fichiers.

- [x] T009 Conserver les originaux optimisés sur disque, plafonner le cache des couvertures à 64 Mio par processus et versionner les URL privées par utilisateur et bibliothèque. Vérifier le remplacement, les droits et l’éviction. Générer les vignettes des tomes manquants sans fichier temporaire.

- [x] T010 Dimensionner les couvertures dans app/services/cover_image.py et préserver les originaux.
- [x] T011 Réduire les lectures répétées dans app/database.py et app/routers/cover_files.py avec contrôle des droits et des versions.
- [x] T012 Vérifier le cache dans tests/e2e/test_gallery_cache.py et mesurer les deux versions sur le Raspberry.
