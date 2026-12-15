# Plan

Conserver le catalogue avancé et l’accueil existants. Ajouter une vue serveur navigable par catégorie qui réutilise la classification du catalogue et les séries de la bibliothèque active. Regrouper les titres par série, garder les titres indépendants et paginer les résultats. Mémoriser le mode via un cookie de préférence. Recalculer les acquisitions à partir des tomes locaux et des références déjà vérifiées. Garder la recherche et les actions existantes de la fiche série. Valider les liens sous Ingress et les trois rendus.

Intégration de la maquette validée. Fournir un habillage commun aux pages d’accueil, de catalogue, d’achats et aux fiches, dans les templates et la feuille de style existants. Préserver les outils avancés et le menu du compte à partir des entrées autorisées de Shelf. Utiliser uniquement des destinations de retour connues. Comparer les écrans de test basés sur un échantillon de la maquette à 1440 × 940 et 390 × 844 avec les parcours de production simulés sous Ingress.

## Extension aux outils et à l’administration

Partager le gabarit et les couleurs entre les écrans applicatifs. Conserver la page de vérification en librairie autonome pour le cache hors ligne et lui appliquer la même palette, les mêmes titres et un retour direct. Réutiliser la liste des destinations autorisées pour Outils et Compte. Respecter les URL existantes et les jetons de thème communs. Vérifier les parcours sur téléphone et ordinateur sous Ingress, le catalogue avancé, le journal, les statistiques, les permissions et le mode hors ligne.

Sur téléphone, transformer la grille des catégories en une ligne de liens. Donner à chaque lien une zone tactile d’au moins 44 px et remettre le lien actif dans la partie visible après une navigation, sans faire défiler la page.

## Navigation contextuelle

Réutiliser les pages et les filtres existants. Construire les destinations de retour à partir d’une section autorisée et de paramètres connus, avec le nom de la série encodé dans le chemin local. Transmettre le même contexte aux liens détaillés et à la frise. Garder le fonctionnement avec le préfixe Ingress. Vérifier les deux hiérarchies et la restauration des filtres.

Réutiliser le contexte validé du catalogue dans les redirections de couverture et de prêt. Les actions HTMX restées sur place conservent l’URL. Les retours après suppression ou dissolution mènent à une page encore disponible.

## Parcours transversaux

Recenser les liens de fiches et les retours des outils. Réutiliser le registre de destinations et de filtres, y compris pour les fragments rechargés. Vérifier les parcours sur le site préfixé et les routes hors contexte.

Réutiliser /store?check=1 et son index hors ligne. En ligne, comparer les métadonnées exactes par auteur, œuvre et tome. Isoler la file d’envies.
