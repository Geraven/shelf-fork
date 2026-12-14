# Plan — Scans ISBN en attente

- Ajouter des migrations SQLite pour la préférence et la file, isolées par utilisateur et bibliothèque.
- Réutiliser la validation ISBN, l’ajout de fiche et la création d’exemplaires de Shelf. Écrire le résultat du traitement dans la même transaction que la modification du catalogue.
- Actualiser les deux champs indépendamment à partir de la recherche ISBN. Télécharger l’image à part et n’appliquer le résultat qu’après avoir revérifié la fiche.
- Relier la capture différée et le traitement par lot à la page Scan. Conserver les autres modes et les règles de navigation sous le préfixe Home Assistant.
- Confirmer les nouvelles captures par un son après leur enregistrement, signaler les erreurs par un autre son et comparer les ISBN normalisés dans la file locale et la file SQLite.
- Vérifier les droits, la reprise, les doublons, l’actualisation partielle et le parcours Chromium avec un rappel caméra simulé.
