# Plan — Scans ISBN en attente

- Ajouter des migrations SQLite pour la préférence et la file, isolées par utilisateur et bibliothèque.
- Réutiliser la validation ISBN, l’ajout de fiche et la création d’exemplaires de Shelf. Écrire le résultat du traitement dans la même transaction que la modification du catalogue.
- Actualiser les deux champs indépendamment à partir de la recherche ISBN. Télécharger l’image à part et n’appliquer le résultat qu’après avoir revérifié la fiche.
- Relier la capture différée et le traitement par lot à la page Scan. Conserver les autres modes et les règles de navigation sous le préfixe Home Assistant.
- Confirmer les nouvelles captures par un son après leur enregistrement, signaler les erreurs par un autre son et comparer les ISBN normalisés dans la file locale et la file SQLite.
- Isoler la pause Google Books par clé et distinguer les limites de requêtes dans la file. Tester les appels JSON et binaires soumis à la même pause.
- Après une recherche BnF sans notice, utiliser le service ISBN du Sudoc et vérifier les identifiants de la notice UNIMARC avant de retenir ses champs. Pour les fiches existantes, employer le Sudoc pour les détails manquants de la même édition.
- Vérifier les droits, la reprise, les doublons, l’actualisation partielle et le parcours Chromium avec un rappel caméra simulé.

Conserver le choix automatique dans la file et exploiter les indices de genre explicites des notices ISBN. Réutiliser les catégories et les tags du catalogue afin que les albums franco-belges déjà vérifiés apparaissent dans la vue BD.
