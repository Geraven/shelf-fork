# Qualité du catalogue et actualisation des ISBN

- FR-001 : En mode Actualiser la fiche, rechercher d’abord l’édition par ISBN. Pour un ISBN absent du catalogue, réutiliser une fiche physique sans ISBN si le titre complet et l’auteur concordent et que la cible est unique. Si l’auteur de la fiche manque, permettre son ajout lorsque le titre identifie une seule fiche sans ISBN et que la source fournit l’auteur.
- FR-002 : Préserver chaque ISBN existant. Si le titre et l’auteur concordent mais que l’édition enregistrée a déjà un autre ISBN, créer une fiche pour le nouvel ISBN. Une identité incertaine doit rester dans la file et ne doit modifier aucune fiche.
- FR-003 : Conserver les exemplaires, le rangement et les informations saisies. Renseigner les champs manquants disponibles pour l’édition, notamment le titre, l’auteur, l’année de parution, l’éditeur et la pagination. Les modes de vérification et d’ajout de copies gardent leur fonctionnement.
- FR-004 : Dans Outils, le propriétaire peut voir les correspondances entre fiches avec et sans ISBN, les éditions identifiées par des ISBN différents et les fiches où il manque un titre, un auteur ou un ISBN. Il peut ouvrir la fiche à corriger. Aucune fusion n’est automatique.

- FR-005 : Présenter les couvertures côte à côte et donner les mêmes choix pour les doublons et les éditions à ISBN différents. Garder seulement la fiche sélectionnée envoie les autres en corbeille. Fusionner conserve les exemplaires sous la fiche sélectionnée, avec son ISBN. Valider toutes les fiches les conserve et retire leur groupe de la liste à vérifier. Une validation est réversible et une nouvelle fiche doit faire réapparaître le groupe.
- FR-006 : Permettre de relancer les couvertures manquantes depuis la comparaison. La recherche automatique peut réutiliser une couverture locale de la même édition et vérifier un tome selon sa série et son numéro. Une correspondance incertaine reste à vérifier.

Une comparaison de titres distingue les tomes dont le numéro est explicite, même quand les titres et les auteurs concordent. Les cartes indiquent le numéro connu. Les actions de fusion ou de mise à la corbeille groupée refusent les tomes différents, même depuis une page périmée. Deux éditions du même tome restent comparables. Une édition sans numéro peut être proposée à côté d’un tome identifié si le titre et l’auteur concordent, qu’un seul numéro est connu pour ce titre et que les noms de série disponibles concordent. Un titre qui reprend seulement le nom de la série ne suffit pas à ce rapprochement.

L’import et l’actualisation par ISBN exploitent les titres de partie et numéros explicites des notices BnF et Sudoc. Une actualisation d’une notice ancienne peut remplacer un titre générique provenant du même fournisseur par son titre de tome vérifié. Les titres saisis manuellement, la numérotation existante et les exemplaires sont préservés.

Le scan et la comparaison utilisent le sous-titre d’un en-tête de série numéroté et reconnaissent les crédits d’auteurs séparés par des barres obliques. Un en-tête sans titre d’album ne peut rejoindre qu’un seul titre attesté pour la même série, le même numéro et le même auteur. Les références bibliographiques existantes relient les titres des Enchaînés aux saisons et les ISBN vérifiés de Roshar à leurs parties physiques.

Une notice peut employer un numéro nu ou romain pour la partie, et un autre numéro pour sa place dans la série. Quand la notice confirme les deux, l’interface conserve la partie et la position. Deux parties d’un même tome restent distinctes.

## Fiabilité de l’identification
- FR-007 Les ISBN déduits des photos de tranches ne prouvent aucune édition. L’import générique dans l’interface ignore par défaut les ISBN papier. Une ancienne fiche CSV reste à vérifier sauf si un scan terminé a rattaché ou actualisé le même ISBN sur cette fiche dans la même bibliothèque. Un code-barres décodé sur une photo du code est un scan.
- FR-008 Deux parties explicites différentes restent séparées à l’import, au scan et avant toute action destructive, même en cas d’ISBN contradictoire. Une ambiguïté reste en attente.
- FR-009 Une fiche ne compte qu’une fois par liste de référence. Les variantes de titre et les parties reconnues donnent des résultats cohérents dans les séries, les achats et le catalogue.

- FR-010 Si l’utilisateur ignore les ISBN d’un CSV papier, réimporter un titre de même auteur, série, tome et support déjà identifié ne doit ni dupliquer, ni modifier, ni restaurer sa fiche.

- FR-011 Pour une liste GCD, BnF ou Urban, un ISBN confirmé et unique dans la référence identifie son volume même si les positions locales diffèrent. Ne jamais réutiliser cette fiche à un autre rang.
