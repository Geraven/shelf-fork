# Plan de mise en œuvre

Conserver le modèle SQLite et les profils existants. Activer la vue collection physique dans les images Docker du fork, avec désactivation par variable d’environnement. Restreindre les formulaires sans effacer les valeurs masquées. Utiliser les catégories du catalogue et conserver le contexte de navigation.

Enrichissement en arrière-plan sur le Raspberry, un travail à la fois, par foyer. Réutiliser les fournisseurs avec vérification de l’ISBN et des parties. Rechercher une présentation de série distincte du texte des tomes. Protéger les modifications concurrentes et limiter les tentatives. Simuler indépendamment de la persistance. Ne pas versionner de données privées ni publier ni déployer.

Sources utilisées pour les notices françaises :
- https://www.transition-bibliographique.fr/wp-content/uploads/2025/05/B214_fre.pdf (214, indicateur 0 pour la publication)
- BnF et Sudoc (résumés UNIMARC 330), Google Books avec identifiant exact.
- Introduction de Wikipédia en français, avec titre, créateur et type de série concordants. Lien permanent et attribution sur la fiche.

L’image active SHELF_COLLECTION_MODE=1. Régler à 0 pour retrouver les options avancées. SHELF_DISABLE_METADATA_REFRESH=1 suspend le traitement. Les délais de sept jours après tentative et un jour après erreur sont en mémoire et repartent au redémarrage. Le retrait des options de gestion ne supprime ni les exemplaires ni le journal existants.

Pour US4, isoler chaque session caméra dans store.js. Réserver la recherche de secours à la vérification en ligne sans titre. Lire le JSON-LD Book de https://www.librairieclub.be/p/-{isbn13} avec contrôle strict de l’ISBN papier. Seul le numéro est envoyé, sans compte utilisateur. Les prix restent une étude de faisabilité.
