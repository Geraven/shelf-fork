# Tâches — Scans ISBN en attente

- [x] T001 Isoler et conserver la préférence et les captures.
- [x] T002 Traiter les ISBN saisis en file, une seule fois par capture.
- [x] T003 Actualiser la couverture et le résumé de l’édition existante.
- [x] T004 Relier la préférence, la caméra et la file à la page Scan.
- [x] T005 Ajouter les vérifications API et Chromium du parcours.

## Correction de la capture sur le réseau local

- [x] T006 Proposer la capture photo et le décodage local du code-barres lorsque la vidéo n’est pas disponible. Réutiliser la file et le traitement ISBN existants.
- [x] T007 Vérifier la file avec un EAN-13 réel décodé dans un navigateur ouvert sur une origine HTTP non sécurisée. Vérifier également la vidéo en contexte sécurisé.

## Scan en série et reprise

- [x] T008 Rendre la file visible pendant le scan en série et proposer le démarrage, l’arrêt, la reprise et la saisie directe.
- [x] T009 Réconcilier la capture non confirmée après rechargement avec la clé d’idempotence.
- [x] T010 Vérifier plusieurs ISBN consécutifs, un rechargement avant confirmation et la file après l’arrêt.

## Retour sonore et déduplication

- [x] T011 Jouer un son pour une nouvelle capture confirmée et un son distinct en cas d’erreur.
- [x] T012 Bloquer les ISBN en double dans la page et la file persistante.
- [x] T013 Couvrir les sons, la capture en cours, les doublons après rechargement et la validation ISBN.

## Résolution francophone et quotas

- [x] T014 Séparer les pauses Google Books et signaler le quota dans la file.
- [x] T015 Intégrer le Sudoc en contrôlant l’ISBN de chaque notice et l’édition retenue.
- [x] T016 Valider la nouvelle source, la file, les régressions et les cinq ISBN de référence.

## Type des albums

- [x] T017 Reclasser les albums identifiés dans le catalogue actif sans fusionner les fiches.
- [x] T018 Préserver le choix automatique et appliquer le genre vérifié pendant le traitement de l’ISBN.
- [x] T019 Vérifier les catégories Romans, BD, Comics et Mangas ainsi que les choix manuels.
