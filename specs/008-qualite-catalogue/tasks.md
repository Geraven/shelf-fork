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
