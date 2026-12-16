# Récupération des couvertures

- Rechercher régulièrement les couvertures absentes des livres, BD et mangas, y compris les anciens imports. Reprendre après un redémarrage, sans relancer en boucle une fiche ni remplacer une couverture posée à la main.
- Lors d’une réponse HTTP 429 de Google Books, respecter le délai annoncé, poursuivre avec les autres sources et retenter automatiquement les fiches éligibles.
- Rechercher aussi dans Grand Comics Database. Vérifier la série, la langue, le numéro et le titre, ainsi que l’ISBN lorsqu’il est connu. Une édition incertaine reste à vérifier manuellement.
- Consulter ePagine par ISBN exact pour les groupes d’enregistrement 978-2 et 979-10. Écarter l’image PNG de remplacement, même avec une réponse HTTP 200, puis poursuivre la recherche auprès des autres sources. Temporiser les appels et respecter les réponses HTTP 429.
- Dans le sélecteur manuel, présenter séparément les résultats obtenus via l’ISBN et ceux obtenus par titre. Le bouton « Étendre la recherche » lance une recherche par titre et ajoute les nouvelles images à la galerie en supprimant les répétitions. La recherche fonctionne aussi quand l’ISBN ne donne aucune image. Lorsque la série ou l’auteur est connu, les résultats élargis doivent correspondre au titre du volume et corroborer au moins une de ces informations. Une recherche par titre seul reste possible lorsque la fiche ne contient ni série ni auteur.
- La recherche respecte les bibliothèques et les refus manuels existants. Un échec ne modifie ni la fiche ni ses exemplaires.

## Défilement des galeries
Pour les listes et les galeries, charger une image proportionnée et conserver le fichier complet sur la fiche. Un changement de fichier, de foyer ou de lecteur invalide l’URL. Les droits restent vérifiés à chaque requête serveur.
