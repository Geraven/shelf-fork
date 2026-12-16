# Utilisation et recette

1. Sur une copie privée, démarrer Shelf deux fois pour vérifier la migration 128 et son idempotence. Contrôler items, item_copies et l'intégrité de SQLite. L'export portable historique ne transporte pas les profils, conserver la sauvegarde SQLite.
2. Ouvrir Séries, puis une fiche et Bibliographie et suivi. Choisir l'objectif, la fréquence et l'état éditorial. Les réglages conservent la liste courante. Une série clôturée reste exclue des achats.
3. Déplier Ajouter une référence ou utiliser Modifier. Attribuer une partie distincte à chaque volume. Un ISBN et une source HTTPS sont facultatifs. Vérifier la concordance des vues en tant que lecteur et éditeur.
4. Rechercher les nouveautés en mode manuel ou automatique. Consulter les propositions dans Séries. Confirmer le rang, la langue et la date avant de valider. Une édition française sans date est traitée comme publiée. Les VO et les dates futures restent hors des achats.
5. Contrôler le refus des écritures concurrentes et l'absence de réécriture des exemplaires. Exécuter les tests de séries, de contrôle en magasin et de rôles, puis le scénario Playwright mobile.
