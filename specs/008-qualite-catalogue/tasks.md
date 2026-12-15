# Tâches

- [x] T001 Rapprocher les ISBN scannés des fiches sans ISBN et compléter les champs manquants.
- [x] T002 Étendre la vérification du catalogue aux correspondances, aux autres éditions et aux fiches incomplètes.
- [x] T003 Tester les régressions et inspecter les cas connus dans le catalogue actif sans modifier ses fiches.

Validé avec 239 tests Python ciblés et 14 parcours Chromium. La normalisation des ligatures et le rapprochement final ont été revérifiés dans une suite ciblée de 145 tests. Le catalogue actif a été inspecté en lecture seule.

## Comparaison des éditions et couvertures

- [x] T004 Partager les couvertures et les trois décisions entre les groupes.
- [x] T005 Relancer les couvertures depuis la comparaison et vérifier les sources.
- [x] T006 Tester les décisions, la validation persistante et la recherche des couvertures.

Validé avec 134 tests Python et 11 parcours Chromium, dont les couvertures côte à côte, le retour arrière de la validation, la corbeille et le passage sous Ingress.

## Protection des tomes

- [x] T007 Conserver les titres de partie et numéros explicites des notices BnF et Sudoc.
- [x] T008 Afficher les numéros dans la comparaison et protéger les actions contre les regroupements de tomes distincts.
- [x] T009 Vérifier les titres partagés, les rééditions, l’actualisation et les actions serveur.

## Numéros bibliographiques et parties

- [x] T010 Vérifier l’ensemble des groupes d’éditions et compléter les références certaines par ISBN.
- [x] T011 Conserver le numéro de partie et le rang de série lors de l’import et de l’actualisation.
- [x] T012 Tester les nombres explicites, les chiffres romains et les parties à un même rang de série.
- [x] T013 Signaler les éditions à comparer quand un scan omet la tomaison et qu’un seul tome correspond au titre et à l’auteur. Vérifier les titres génériques, les tomes concurrents et les homonymes.
- [x] T014 Rapprocher les formes titre/sous-titre, série/tome et titre de référence. Distinguer les parties vérifiées des Archives de Roshar dès le scan et dans les actions sur les doublons.
- [x] T015 Auditer les scans enregistrés et les imports sans ISBN. Corriger les paires confirmées en conservant la fiche importée et ses exemplaires.

Pour la réconciliation des imports sur photo, un reçu de scan confirme l’ISBN de l’exemplaire. Un ISBN déduit de la tranche reste provisoire. Avant toute substitution, vérifier le titre et la partie auprès d’une référence bibliographique et confirmer que l’ancien ISBN n’a pas été scanné. Sauvegarder la base et la liste des opérations, puis conserver les exemplaires et leurs emplacements.

Validation du 15 décembre 2026 avec 138 tests ciblés sur les scans, les doublons, les séries et les références bibliographiques.

- [x] T016 FR-007 Protéger les scans et la vérification des ISBN CSV non confirmés.
- [x] T017 FR-008 Distinguer les volumes à l’import et avant les actions groupées.
- [x] T018 FR-009 Tester les titres partagés, parties et variantes de recherche.


Validation locale sur données synthétiques uniquement. Les lots de 192 tests (séries et catalogue), 125 et 179 tests (imports, scans, qualité et magasin), puis 81 tests (corbeille et parcours associés) se recoupent. Contrôles de syntaxe JavaScript, traductions et version du cache réussis. Aucun test navigateur ou en production.

- [x] T019 FR-007 Reconnaître les scans terminés avec actualisation et vérifier les limites par fiche, ISBN et état du reçu. Validation avec 37 tests et une simulation de 308 fiches incluant 14 actualisations.

## Étape ultérieure indépendante
Avant tout changement de données, préparer sur une copie un inventaire par fiche des codes et des reçus, y compris les anciennes fiches en corbeille. Contrôler les codes imprimés et les titres, auteurs, parties et exemplaires. Un reçu de doublon seul ne confirme pas une édition. La confirmation de l’ISBN ne garantit pas les autres métadonnées. Comparer les couvertures, descriptions et éditions. Conserver les décisions humaines, prêts, lectures et emplacements. Présenter les opérations proposées et les incertitudes avant correction. Prévoir sauvegarde restaurable et comparaison avant/après.

- [x] T020 FR-010 Tester la réimportation en modes ajout et mise à jour avant déploiement. Validation sur 179 tests ciblés.

- [x] T021 FR-011 Tester la numérotation décalée, les ISBN formatés et les codes provisoires avant la mise en service. Validation sur 71 tests ciblés.
