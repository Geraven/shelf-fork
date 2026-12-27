# Validation
- [x] T001 US1 Stabiliser les champs et alléger fiche, édition et scan. Vérifier les valeurs absentes, la lecture et la conservation des données.
- [x] T002 US2 Sélection avant calcul, pagination, retour, tests de catégorie et absence de requêtes inutiles.
- [x] T003 US3 Sources, contrôle d’édition, essais à blanc, tâche périodique, protection des corrections et tests de non-régression.

## Vérifications du 17 décembre 2026

- Tests ciblés sur bases temporaires, dont test_physical_collection.py, scénarios CSV provisoire, ISBN multiples, tome ou langue incompatibles, modification concurrente et recherche manuelle.
- Chromium mobile simulé à 375 px (test_collection_profile.py), contrôle des liens Ingress, compilation CSS et contrôle de syntaxe JavaScript.
- Simulation en lecture seule sur 12 fiches incomplètes et 10 grandes séries. Suggestions pour 11 éditeurs, 11 années, 4 résumés de livres, 2 paginations et 7 présentations de séries. Échantillon ciblé sans clé Google, avant le dernier durcissement des contrôles Google. Aucune extrapolation au catalogue.
- Aucun déploiement. À l’activation, les services externes reçoivent les ISBN recherchés et Wikipédia les noms des séries. Seules les métadonnées manquantes sont complétées.

- [x] US4 Vérifier les verdicts, la traduction, le secours par ISBN et l’arrêt après lecture avec les deux moteurs dans les tests de la boutique.
