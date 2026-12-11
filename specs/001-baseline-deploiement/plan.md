# Plan de la première version

- Base logicielle Shelf 0.123.0. Le fork GitHub suit le dépôt amont et le dossier Windows sert au développement.
- Déploiement d’image ARM64 déjà construite depuis la version amont correspondante. Compose utilisera l’image identifiée, des journaux limités et un volume de données persistant.
- Utiliser le formulaire de mise en service et l’import CSV natifs. Relire le catalogue avec l’export natif et créer le deuxième exemplaire via la gestion d’exemplaires.
- Reprendre Ingress Home Assistant avec le préfixe du panneau. Adapter uniquement les directives de cadrage à la même origine. Valider la configuration puis contrôler le panneau et la persistance.
- Conserver les données de l’utilisateur hors GitHub.
