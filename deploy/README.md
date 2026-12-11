# Déploiement de Shelf Fork

Le développement se fait sous Windows dans ce dépôt. La base initiale utilise
l’image publiée par Shelf pour la version 0.123.0. Le Raspberry récupère l’image
et conserve ses données dans le volume Compose `catalogue`.

Dans `deploy/.env`, renseigner `SHELF_BIND_IP` avec l’adresse LAN du Raspberry
et `SHELF_HA_IP` avec celle du serveur Home Assistant. `SHELF_IMAGE` permet
d’utiliser un digest ou une image publiée par le fork. Démarrer avec
`docker compose -f compose.yaml up -d` depuis le répertoire `deploy`.

Dans Home Assistant, reprendre le bloc `bibliotheque` du fichier d’exemple
sous la clé `ingress` existante. Le proxy transmet les requêtes à Shelf et
autorise la page à s’afficher dans un cadre de la même origine. Shelf garde
sa connexion locale et le préfixe du panneau isole ses cookies.

La base, les identifiants, les photos, les CSV privés et les sauvegardes
restent hors GitHub. Utiliser l’export sauvegarde de Shelf pour récupérer
une sauvegarde sur un autre disque.
