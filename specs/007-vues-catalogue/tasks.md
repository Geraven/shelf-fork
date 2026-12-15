# Tâches

- [x] T001 Ajouter la navigation et les trois modes du catalogue avec les métadonnées.
- [x] T002 Ajouter À acheter et la frise des volumes à la fiche de série.
- [x] T003 Vérifier les résultats filtrés, les lacunes au milieu et en fin de série et le préfixe Ingress.

Validation initiale locale : 93 tests Python et 10 parcours Chromium ciblés réussis.

## Phase 2: Convergence

- [x] T004 Isoler les résultats de la pagination Ingress des titres créés par les autres tests.
- [x] T005 Indiquer le mode hors ligne lorsque Shelf est injoignable, puis vérifier le retour en ligne.

Validation après correction : 25 scénarios Ingress et séries, 18 scénarios PWA et 91 tests Python réussis. Le scénario de reconnexion vérifie aussi la réponse du serveur après le retour du réseau.

## Phase 3 : Intégration de la maquette validée

- [x] T006 Intégrer le menu principal adaptatif et conserver l’accès aux outils avancés et au compte.
- [x] T007 Reprendre la grille, l’index et le tableau triable sur les pages du catalogue et à l’accueil.
- [x] T008 Reprendre les fiches et le tableau d’achats de la maquette avec des métadonnées, des frises et des liens réels.
- [x] T009 Comparer le rendu dans Chromium aux deux tailles visées et vérifier les parcours sous Ingress.

## Phase 4 : Navigation et style communs

- [x] T010 Étendre le gabarit et les menus de la Bibliothèque aux outils et à l’administration.
- [x] T011 Harmoniser le catalogue avancé, le journal, les statistiques et les réglages. Clarifier les deux outils spécialisés et retirer le doublon de la navigation.
- [x] T012 Vérifier le retour à l’accueil, le thème, les routes Ingress et les fonctions existantes.

Validation locale de la phase 4 : 65 parcours Chromium sur le dernier rendu, dont la navigation sous Ingress et la librairie hors ligne. La suite de mise en page a couvert six largeurs de 320 à 1024 pixels. 81 tests Python ciblés validés après les derniers ajustements visuels.

## Phase 5 : Navigation mobile compacte

- [x] T013 Mettre en place les onglets mobiles et vérifier leur géométrie, l’accès à À acheter et le retour à l’accueil sous Ingress.

Validé dans Chromium. Douze parcours couvrent la rangée sur mobile, les six onglets visibles à 390 px en français, le défilement à 320 px et la navigation sous Ingress.

## Phase 6 — Tout, Séries et retours contextuels

- [x] T014 Ajouter Tout et Séries au menu, puis filtrer la vue Séries par rayon.
- [x] T015 Propager le contexte du catalogue et de Séries jusque dans les fiches et les retours.
- [x] T016 Ajouter les vignettes dans Liste et stabiliser l’ordre des ajouts récents.
- [x] T017 Vérifier les parcours catalogue, Séries, lots d’albums et le préfixe Ingress.

Validation locale de la phase 6. Onze parcours Chromium ont couvert les menus, les filtres et la navigation avec le préfixe Ingress simulé. Le parcours de la frise chargée depuis une référence a également été rejoué. Les tests de navigation serveur couvrent les retours du catalogue et de Séries.

## Phase 7 — Retours après une action

- [x] T018 Préserver les retours des fiches pendant les modifications et les changements de couverture.
- [x] T019 Vérifier les liens de série, les statuts, les prêts et les actions connexes sous Ingress.

Validation locale de la phase 7. Le parcours Romans → La Reine Faucon → Le Faucon éternel a été rejoué dans Chromium sous Ingress après téléversement d’une couverture et changement de statut. Les tests serveur couvrent les quatre variantes de couverture, les prêts et la suppression du dernier tome.

## Phase 8 — Parcours transversaux

- [x] T020 Rétablir les retours des fiches ouvertes depuis les outils, le journal et les vues de suivi.
- [x] T021 Préserver le contexte du catalogue avancé et le retour depuis la localisation physique.
- [x] T022 Parcourir les fonctions principales et vérifier les régressions sous Ingress.

Validation de la phase 8 sous Chromium et Ingress simulé. La passe de 156 scénarios a couvert la navigation, le catalogue, les séries, les fiches, les exemplaires, le journal, les prêts, la qualité, le rangement et le mode librairie. Les parcours modifiés et les deux scénarios à remettre en phase avec le menu et la pagination ont été rejoués. Les tests serveur vérifient aussi les vues spécialisées d’inventaire, de musique et de périodiques.
- [x] T023 Charger à la demande les couvertures des tomes manquants dans la fiche, le détail et À acheter, avec repli sur le titre.
- [x] T024 Clôturer ou reprendre les achats par série sans modifier la complétude, les volumes ni les filtres.

- [x] T025 Ajouter le raccourci Vérifier et tester la consultation sans ajout et les conflits de tomes.
- [x] T026 Afficher toutes les couvertures sans série sur plusieurs lignes, compteur et liste issus des mêmes fiches. Test sur 26 livres.
- [x] T027 Reconnaître le titre long de L’Héritage IV (notice BnF du scan 9782747028554) dans le catalogue et les achats.
