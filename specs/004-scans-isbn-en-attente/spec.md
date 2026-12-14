# Spécification fonctionnelle — Scans ISBN en attente

**Créée le** 13 décembre 2026
**Statut** Brouillon validé fonctionnellement
**Demande** Choisir à l’avance comment traiter un ISBN existant, scanner plusieurs livres sans interruption, puis traiter les scans en attente. L’actualisation doit inclure la couverture et le résumé.

## Parcours utilisateur et validation

### 1. Scanner une pile de livres (P1)

Un membre sélectionne « Traiter plus tard » et scanne plusieurs codes ISBN à la caméra. Chaque capture acceptée augmente le compteur « À traiter » et la caméra reste ouverte. Les ISBN sont conservés dans l’ordre de capture. Le catalogue ne change qu’au traitement.

**Test indépendant** — Scanner dix ISBN, fermer le panneau Bibliothèque, puis le rouvrir. Les dix scans apparaissent dans la file et le nombre de fiches et d’exemplaires est inchangé.

1. Un code reste devant la caméra plusieurs secondes. Une seule entrée est créée. Un ISBN déjà affiché dans la file ou dans les résultats de la page est ignoré silencieusement, même après le passage d’un autre livre.
2. En cas d’interruption avant confirmation d’un scan, Shelf avertit l’utilisateur. Les entrées déjà confirmées restent dans la file.
3. Un ISBN sans résultat bibliographique peut quand même rejoindre la file si son format et sa clé de contrôle sont valides.

### 2. Définir le traitement avant de scanner (P1)

Dans le mode d’ajout de livres, le membre choisit à l’avance « Ajouter un exemplaire » ou « Actualiser la fiche » pour les ISBN déjà possédés. Il peut aussi conserver le comportement actuel et décider au cas par cas. Le choix est visible avant le premier scan. Un ISBN inédit passe par le parcours d’ajout habituel.

**Test indépendant** — Scanner une édition déjà possédée dans chacun des deux modes. Vérifier le nombre de fiches et d’exemplaires et consulter la couverture et le résumé.

1. En mode « Ajouter un exemplaire », un ISBN déjà possédé crée un exemplaire sur la fiche existante.
2. En mode « Actualiser la fiche », une couverture ou un résumé obtenus pour le même ISBN remplacent les valeurs correspondantes. Un champ vide, une autre édition ou un échec de recherche laissent la valeur en place. La fiche, ses exemplaires, ses prêts, ses emplacements et son historique sont préservés.
3. En mode « Actualiser la fiche », l’utilisateur voit si les deux champs, un seul ou aucun ont été actualisés.
4. Si l’ISBN n’est pas encore au catalogue, l’ajout habituel crée une seule fiche. Les règles existantes pour la liste d’envies et la corbeille restent applicables.

### 3. Reprendre et traiter la file (P1)

Le membre rouvre la file « À traiter », consulte l’ISBN et le traitement choisi, modifie le choix si nécessaire, et lance le traitement d’une entrée ou d’une sélection. Les ISBN déjà traités sortent de la liste d’attente après confirmation. Le membre peut retirer une entrée sans changer le catalogue.

**Test indépendant** — Lancer un lot contenant un ISBN inédit, un ISBN déjà possédé et un ISBN dont la recherche échoue. Vérifier le résultat de chaque ligne et relancer celle en échec.

1. Chaque scan conserve le traitement choisi lors de sa capture, même si le réglage par défaut a changé depuis.
2. En cas d’échec ou d’ISBN sans résultat, l’entrée reste accessible avec un état explicite et peut être relancée ou traitée manuellement.
3. Une interruption ou deux demandes de traitement de la même entrée ne créent pas un deuxième exemplaire. Un nouvel exemplaire peut être scanné lors d’une autre session une fois le scan précédent traité, ou après retrait de l’ISBN de la file.

## Exigences

- **FR-001** Le scanner ISBN reconnaît les formes ISBN-10 et ISBN-13 valides et identifie comme équivalentes les deux formes du même ISBN.
- **FR-002** Le choix appliqué aux ISBN déjà présents est visible avant la capture et mémorisé par utilisateur et bibliothèque. Le comportement actuel reste le réglage initial.
- **FR-003** La capture différée confirme la mise en attente sans attendre la recherche de métadonnées et permet d’enchaîner les scans.
- **FR-004** La file est conservée après fermeture, est privée à l’utilisateur dans la bibliothèque active et affiche le nombre de scans non traités.
- **FR-005** Le mode « Ajouter un exemplaire » réutilise la fiche et les règles de création d’exemplaires de Shelf.
- **FR-006** Le mode « Actualiser la fiche » met à jour la couverture et le résumé séparément lorsque la source les rattache au même ISBN. Les autres données personnelles et le nombre d’exemplaires restent inchangés.
- **FR-007** L’utilisateur peut traiter ou retirer un scan, changer son traitement ou traiter plusieurs entrées en une seule action. Le résultat de chaque entrée distingue les réussites des échecs.
- **FR-008** Une relance après interruption n’applique qu’une seule fois l’action d’une même entrée. Les refus et échecs restent explicites.
- **FR-009** Les modes de prêt, retour, déplacement et inventaire gardent leur fonctionnement actuel.
- **FR-010** Sur le réseau local en HTTP, la page Scan propose de photographier le code ou de saisir l’ISBN. Le navigateur décode la photo sur l’appareil et transmet seulement le code au parcours existant. En contexte sécurisé, la vidéo reste disponible.
- **FR-011** Le scan en série utilise la vidéo en continu et ajoute les ISBN à la file sans requête bibliographique. La file affiche le dernier ajout sous la caméra. Arrêter la vidéo conserve la file, et la saisie manuelle rejoint cette même file.
- **FR-012** À l’ouverture et après rechargement, la liste confirmée se recharge depuis le serveur. Les captures non confirmées se réessaient dans le même ordre et avec leurs clés d’origine, dans la session de la même personne et de la même bibliothèque. Proposer une reprise explicite de la caméra après rechargement.
- **FR-013** Afficher instantanément chaque ISBN détecté avec son état de synchronisation. Continuer à décoder les livres suivants pendant l’enregistrement d’un ISBN. Sur interruption réseau, conserver les captures non confirmées et pouvoir les renvoyer.

- **FR-014** Jouer un son bref quand le serveur confirme une nouvelle capture. Un ISBN invalide ou un code-barres rejeté affiche un message et joue un son distinct. Une image vidéo sans code détecté reste silencieuse.
- **FR-015** Comparer les ISBN sous leur forme ISBN-13, y compris les saisies ISBN-10 équivalentes. Ignorer les doublons visibles sans nouvelle capture ni retour sonore. Le serveur protège aussi la file en attente contre les doublons concurrents pour la même personne et la même bibliothèque.

- **FR-016** Une limite reçue par les requêtes Google Books anonymes ou par une autre clé ne bloque pas une clé valide. Quand la recherche échoue sur un quota, afficher la cause et conserver la possibilité de relancer ou de saisir la fiche.
- **FR-017** Pour les ISBN des groupes francophones, compléter la BnF par le Sudoc. Exiger l’ISBN exact dans la notice. Utiliser les informations de l’édition et conserver les fiches existantes, les couvertures et les exemplaires. Une notice Sudoc ne fixe aucun nombre total de tomes.

### Entités

- **Préférence de scan** — Choix préalable d’un utilisateur dans une bibliothèque pour un ISBN déjà présent.
- **Scan en attente** — ISBN relevé, ordre de capture, choix de traitement et état de traitement.
- **Fiche et exemplaire** — La fiche représente une édition. L’exemplaire représente un objet physique associé à cette fiche.

## Critères de réussite

- **SC-001** Dix ISBN successifs sont mis en attente sans fermer la caméra ni attendre une recherche bibliographique entre deux captures.
- **SC-002** Dix sur dix scans confirmés sont toujours dans la file après fermeture et réouverture du panneau.
- **SC-003** Un scan en mode ajout produit un seul exemplaire supplémentaire pour un ISBN déjà possédé. Un scan en mode actualisation actualise les champs disponibles sans modifier le total de fiches et d’exemplaires.
- **SC-004** Si seule une nouvelle couverture de la bonne édition est trouvée, la couverture est mise à jour et l’ancien résumé est conservé. Le cas réciproque et l’absence de résultat donnent le résultat attendu.
- **SC-005** Deux demandes de traitement pour la même entrée n’ajoutent qu’un exemplaire. Les échecs restent visibles dans la file après réouverture.

## Hypothèses et limites

- La capture différée concerne les livres identifiés par ISBN. Elle ne s’applique pas aux autres codes-barres ni aux étiquettes d’exemplaire.
- « Actualiser » conserve la fiche et son historique, conformément au choix confirmé par Geraven. La couverture et le résumé sont les champs à actualiser.
- Le rattrapage des fiches déjà importées sans ISBN est une opération distincte. Il repose sur les catalogues éditeurs et sur la validation des éditions.

Le type automatique reste dans la file jusqu’au traitement. Une notice de l’ISBN exact peut classer une bande dessinée ou un manga hors des romans. Un type saisi manuellement et le type d’une fiche existante sont préservés.
