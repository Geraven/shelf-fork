# Plan

Ajouter une date de prochaine recherche aux fiches SQLite. Le worker existant prend de petits lots, un par bibliothèque toutes les trente minutes, et réserve les recherches avant le réseau. Une fiche vérifiée sans résultat peut être retentée le lendemain. Réutiliser la vérification des images et le stockage atomique de Shelf, avec une zone temporaire avant la confirmation.

Ajouter une pause partagée après HTTP 429 pour Google Books et Grand Comics Database. Réutiliser le catalogue de séries de GCD pour trouver une image de BD d’édition confirmée. Pour un ISBN, garder les autres sources existantes et n’autoriser que le résultat Google du même ISBN. Sans ISBN, vérifier l’identité des résultats avant d’écrire une image.

Tester le quota, les éditions concurrentes et la reprise de la relance.
