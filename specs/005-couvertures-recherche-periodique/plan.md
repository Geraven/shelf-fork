# Plan

Ajouter une date de prochaine recherche aux fiches SQLite. Le worker existant prend de petits lots, un par bibliothèque toutes les trente minutes, et réserve les recherches avant le réseau. Une fiche vérifiée sans résultat peut être retentée le lendemain. Réutiliser la vérification des images et le stockage atomique de Shelf, avec une zone temporaire avant la confirmation.

Ajouter une pause partagée après HTTP 429 pour Google Books et Grand Comics Database. Réutiliser le catalogue de séries de GCD pour trouver une image de BD d’édition confirmée. Pour un ISBN, garder les autres sources existantes et n’autoriser que le résultat Google du même ISBN. Sans ISBN, vérifier l’identité des résultats avant d’écrire une image.

Tester le quota, les éditions concurrentes et la reprise de la relance.

## Mesures du 16 décembre 2026
Servir des variantes 120 et 240 px dans le même budget mémoire. Limiter le décodage à deux opérations simultanées et conserver le fichier original s’il est plus petit. Réutiliser sous Linux une connexion SQLite de lecture par fil, sans réutiliser le contexte de visibilité. Aucun fichier dérivé sur la carte SD.

Comparer la version 23dd860 et la nouvelle image dans deux conteneurs temporaires sur le même Raspberry. Même copie de SQLite et des JPEG en mémoire, une instance Uvicorn locale, 24 premières couvertures de la galerie, six requêtes simultanées avec session authentifiée. Premier lot en 935 puis 416 ms. Lots suivants en 915 à 1091 puis 192 à 197 ms. Volume transféré de 1 315 125 à 477 455 octets. Les mesures excluent le chargement du HTML, Home Assistant et le réseau du téléphone.
