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
