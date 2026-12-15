# Plan

Étendre la file de scans existante. Consulter les fournisseurs avant le verrou d’écriture et confirmer la cible dans la transaction qui écrit le reçu de scan. Utiliser les vues de la bibliothèque active et le service d’écriture pour conserver les exemplaires et index d’auteurs. Restreindre le rapprochement entre formats aux fiches physiques.

Réutiliser la page des doublons et ses actions réservées au propriétaire. Intégrer la vérification des fiches au catalogue, indépendamment de l’option des étiquettes et inventaires. Garder les éditions à ISBN différents dans une liste de consultation et paginer les fiches incomplètes.

Valider le rapprochement, les ISBN différents, les titres et auteurs manquants, l’ambiguïté, les permissions et les liens sous Ingress.

Réutiliser la carte de comparaison, les fusions, la corbeille et les validations par paire. Donner aux éditions un groupe comparable, filtré par les mêmes validations. Utiliser la file de couvertures existante et sa réservation SQLite pour donner la priorité aux fiches demandées. Vérifier séparément les trois décisions, la restauration, les prêts et les images d’éditions différentes.

Lire les parties numérotées des notices UNIMARC et leurs liens explicites avec la série. Réutiliser la représentation du numéro de tome pour comparer les fiches et contrôler les actions serveur dans leur transaction, y compris si plusieurs fiches non numérotées sont sélectionnées. Vérifier les deux cas de titres partagés et une réédition du même tome.

Lire les numéros nus et romains dans les champs UNIMARC dédiés. Traiter séparément la partie du titre et la position dans le lien de collection corroboré. Réutiliser le libellé de tome existant pour distinguer des parties au même rang.

## Correction sans migration
Réutiliser la provenance et les reçus de la bibliothèque active. Écarter les ISBN CSV non confirmés des décisions automatiques. Conserver les imports d’autres fournisseurs et le format des appels existants. Vérifier les numéros originaux avant les déductions bibliographiques. Tester uniquement sur données synthétiques.
Le futur audit séparera les fiches liées à un reçu, les imports sans preuve et les conflits. Vérifier également les métadonnées et les exemplaires. Aucun nettoyage automatique ni déploiement dans cette étape.

L’interface envoie print_isbn=ignore par défaut ou verified après vérification par le propriétaire. Pour les anciens clients sans option, l’API conserve les codes sous csv_import avec statut provisoire et refuse les mises à jour incompatibles. Le signal automatique de confirmation retenu pour une fiche csv_import est un reçu terminé de type linked ou updated de la même bibliothèque, du même identifiant de fiche et du même ISBN. Les autres provenances ne sont pas reclassées. Le contrôle ne certifie donc pas les fiches historiques dont la source a changé.
