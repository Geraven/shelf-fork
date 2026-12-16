# Tâches

## Recherche et rapprochement

- [x] T001 [US1] Lire et rapprocher les notices de la BnF et de Grand Comics Database dans app/services/series_reference.py.
- [x] T002 [US1] Intégrer la recherche et la provenance dans app/routers/series.py et app/services/series_completeness.py.

## Affichage

- [x] T003 [US2] Lancer la recherche à l’ouverture d’une saga et afficher ses résultats avec les composants existants.
- [x] T004 Vérifier les tests ciblés et comparer quatre recherches réelles à l’inventaire.

## Compter les volumes parus

- [x] T005 Alimenter le catalogue et les achats à partir de références sourcées par saison ou édition.
- [x] T006 Rapprocher les titres non numérotés et compter les parties séparément.
- [x] T007 Vérifier le catalogue, les achats et les sources sur les cas signalés.

- [x] T008 Vérifier les éditions Urban Comics et le rafraîchissement automatique et manuel avec progression et conservation des résultats.

- [x] T009 Reconnaître la collection Nomad, tester les deux éditions de Blackest Night, les erreurs réseau et les conflits de collection. Validation sur 174 tests ciblés.

- [x] T010 Étendre le contrôle aux autres collections, tester le refus des éditions mixtes, les titres traduits, les liens annuels et les lacunes du catalogue BnF.

- [x] T011 Afficher la parution des tomes non possédés. Tester les dates partielles, les éditions, les souhaits, le CSV et les deux vues.

- [x] T012 Tester les séries connues et nouvelles, les parties, les autres éditions, les délais et l’absence d’écriture. Vérifier la lisibilité mobile, le centrage, le changement de scan et le cache hors connexion.

- [x] T013 Vérifier sous Chromium la première connexion sans ouvrir Vérifier, le démarrage hors ligne, l’expiration, le retour en ligne et la déconnexion.

Contrôle T013 sur serveur temporaire arrêté après la première connexion et nouvel onglet hors ligne. 20 tests Chromium et 109 tests de service et de configuration réussis. Le démarrage hors ligne du panneau Home Assistant reste à valider sur téléphone.
