# Plan

Interroger le catalogue SRU de la BnF. Ne retenir que les notices imprimées
explicitement liées à une série numérotée. Regrouper les notices de la même
collection et valider sa correspondance avec les titres et numéros locaux
avant de l’afficher. Comparer les BD et comics avec Grand Comics Database et
retenir une liste plus étendue lorsqu’elle correspond à la même édition.
Identifier les bandes dessinées par le type ou l’étiquette de l’inventaire.
Utiliser Hardcover en secours lorsqu’il est configuré.

Réutiliser le cache et le rendu de comparaison existants, en indiquant la
provenance des notices. L’ouverture d’une page de saga déclenche la première
recherche ou renouvelle une liste datée d’au moins sept jours. L’index affiche les résultats déjà obtenus sans lancer de recherches
multiples. La BnF reçoit le nom de la série. Grand Comics Database reçoit
aussi la langue si la collection en indique une seule. Le rapprochement
avec les titres possédés se fait dans Shelf.

Le service laisse jusqu’à 15 secondes à la BnF par requête,
avec un maximum de 30 secondes pour la recherche dans chaque catalogue.

## Compteurs et achats

Rapprocher le catalogue et les achats avec la même liste de publications. Fournir des références attribuées pour les cycles dont les volumes sont vérifiés, conserver la recherche BnF/GCD pour le reste, et ignorer les entrées datées dans le futur.

File en mémoire par bibliothèque, un contrôle à la fois, sans écriture de résultats identiques. Vérifier la série Urban Comics par ISBN local, numéro et date éditeur. Source https://www.urban-comics.com/absolute-superman-tome-3/

Comparer les pages classiques et préfixées Urban Comics Nomad dans le même délai. Garder les contrôles du titre, du numéro, de la date, de la continuité et des ISBN. Vérification avec https://www.urban-comics.com/urban-comics-nomad-blackest-night-tome-1/ et https://www.urban-comics.com/urban-comics-nomad-blackest-night-tome-2/

Privilégier les ISBN confirmés au rang compatible avant les titres. Vérifier les liens « Année » chez Urban. Pour les tirages archivés, contrôler les ISBN de la collection sans ajouter de titres génériques au rapprochement des doublons. Conserver les URL des sources dans published_series.py.

### Dates de parution

Conserver les années BnF non ambiguës et les dates de vente GCD. Formater les métadonnées à la lecture sans requête réseau. Compléter le cache par ISBN ou par série et titre exacts pour les bibliographies françaises sans ISBN. Conserver les sources dans publication_dates.json et exclure les données locales provisoires. Ne pas modifier le cache enregistré.

### Aperçu en mode Vérifier

Réutiliser les rangées de « À acheter » une fois par série dans les données locales de vérification. Pour un autre ISBN, identifier la série à partir de la notice, consulter les références locales puis interroger les catalogues avec délai borné. Séparer la notice scannée des possessions réelles. Indiquer les listes partielles et les positions incertaines. Ne jamais écraser le verdict de possession par le résultat tardif d’un scan précédent. Conserver les droits de lecture du foyer actif et le préfixe Home Assistant.

### Disponibilité sur l’appareil

Préparer le service worker sous le préfixe de Shelf et le même index local lors de la visite. Rafraîchir après six heures à l’ouverture, au retour au premier plan ou à la reconnexion. Vérifier le foyer et le compte, purger la copie à la déconnexion et conserver la précédente en cas de panne. Le chargement à froid exige une origine sécurisée et le stockage du navigateur. Le conteneur Home Assistant reste indépendant.
