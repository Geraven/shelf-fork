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
