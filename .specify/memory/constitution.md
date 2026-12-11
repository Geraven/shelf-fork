<!-- Sync Impact Report
Version change: initial template → 1.0.0.
Added five project principles and deployment governance.
No pending placeholders.
-->
# Shelf Fork

## Core Principles

### I. Développement sous Windows
Le code, les tests et la préparation des versions se font dans le dépôt Windows.

### II. Déploiement reproductible
Une version identifiée se déploie sur web avec un volume persistant. Les sauvegardes permettent de restaurer les données séparément du code.

### III. Catalogue privé
Le dépôt public contient le code et la configuration générique. Les livres, photos, identifiants et sauvegardes restent sur des supports privés.

### IV. Compatibilité amont
Les changements réutilisent les interfaces et le modèle de données de Shelf. Toute évolution des séries préserve les fiches et les exemplaires existants.

### V. Validation de bout en bout
Une mise en production se vérifie avec la version déployée, le nombre de fiches et une ouverture via Home Assistant.

## Deployment

Le Raspberry héberge le service. Home Assistant donne accès à la bibliothèque via son entrée dédiée.

## Development Workflow

Les nouvelles fonctions suivent Spec Kit. Le projet conserve la licence AGPL-3.0 et propose aux utilisateurs distants le code correspondant à la version déployée.

## Governance

Les modifications de cette constitution sont datées et versionnées. Les changements de production suivent la portée validée par l’utilisateur.

**Version**: 1.0.0 | **Ratified**: 2026-12-11 | **Last Amended**: 2026-12-11
