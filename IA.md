# Journal d'utilisation de l'intelligence artificielle — TITAN

## 1. Contexte et objectif

Dans le cadre du développement de TITAN (Total Infrastructure Transformation
and Automation Network), j'ai utilisé ChatGPT (OpenAI) comme outil d'assistance
technique et de soutien au développement.

Le projet a été conçu, développé, intégré et validé au fil de plusieurs phases.
L'intelligence artificielle m'a permis de faciliter certaines analyses
techniques, d'approfondir des choix d'architecture, de résoudre des problèmes
rencontrés pendant le développement et d'améliorer la qualité du code et de
la documentation.

Son utilisation s'inscrivait dans une démarche de travail active : je
définissais les objectifs et les priorités, réalisais les intégrations,
exécutais les commandes et les tests, confrontais les résultats à mon
environnement technique et conservais la responsabilité des décisions prises.

Ce document présente les principaux usages de l'outil et leur correspondance
avec l'évolution du dépôt Git.

## 2. Outil utilisé

- **Outil :** ChatGPT (OpenAI)
- **Nature de l'utilisation :** assistance technique, accompagnement au
  développement, analyse de problèmes, aide à la conception et à la
  documentation.
- **Période :** différentes phases du projet, du 25 novembre au
  14 décembre 2026.

## 3. Organisation du travail et rôle de l'IA

### 3.1 Conception et pilotage du projet

J'ai défini les objectifs de TITAN, son périmètre fonctionnel, les besoins
d'automatisation de l'infrastructure ainsi que les priorités de développement.

J'ai également piloté les choix d'architecture, l'organisation des modules
et l'intégration progressive des fournisseurs d'infrastructure.

ChatGPT a servi d'interlocuteur technique pour confronter certaines idées,
examiner des approches possibles et comprendre les conséquences de décisions
architecturales.

Les décisions finales et les orientations du projet sont restées sous ma
responsabilité.

### 3.2 Développement et intégration

J'ai travaillé sur la structuration du projet Python, l'implémentation des
composants, leur intégration et leur adaptation à l'environnement technique.

Le développement a notamment concerné :

- Le client API Proxmox et la validation de sa configuration.
- Les mécanismes de préflight et d'orchestration.
- La découverte des ressources du cluster.
- Les capacités de provisionnement de machines virtuelles.
- L'intégration de l'API OPNsense.
- La découverte et la gestion des éléments réseau et des règles de
  pare-feu.

ChatGPT m'a accompagné dans l'analyse de comportements inattendus,
l'interprétation d'erreurs, la revue de portions de code et la recherche
d'améliorations possibles.

Les propositions obtenues ont été examinées avant intégration. Je les ai
adaptées au fonctionnement réel du projet et à mon environnement lorsque
cela était nécessaire.

### 3.3 Tests et validation

J'ai réalisé les vérifications fonctionnelles et techniques au fur et à
mesure de l'avancement.

Ces vérifications ont notamment reposé sur :

- L'exécution des tests automatisés avec pytest.
- L'analyse statique et le contrôle de qualité avec Ruff.
- La vérification des types avec Mypy.
- L'exécution de commandes sur l'environnement Proxmox.
- Les échanges réels avec l'API OPNsense.
- La vérification de l'inventaire et des prérequis de provisionnement.

ChatGPT a été utilisé pour aider à comprendre certains résultats, analyser
les échecs et identifier des pistes de correction.

Les commandes et les validations sur l'environnement de développement et
de laboratoire ont été exécutées par mes soins. Les résultats obtenus ont
servi à orienter les corrections et les développements suivants.

### 3.4 Documentation

ChatGPT m'a également accompagné dans la rédaction, la structuration et la
relecture de la documentation technique.

Ce travail a concerné notamment :

- Le README et les instructions de prise en main.
- La présentation de l'architecture.
- La description des composants.
- Les workflows de déploiement.
- Le plan d'adressage IP.
- La distinction entre fonctionnalités implémentées et éléments restant
  à développer.

J'ai adapté la documentation afin qu'elle corresponde à l'état réel du
projet et ne présente pas comme terminées des fonctionnalités qui ne le
sont pas.

## 4. Principaux domaines d'utilisation

| Domaine | Apport de ChatGPT | Travail réalisé et contrôlé |
|---|---|---|
| Conception | Discussion des choix techniques et architecturaux. | Définition du périmètre, des priorités et des orientations de TITAN. |
| Python | Analyse de code, explication d'erreurs et propositions d'amélioration. | Développement, adaptation et intégration des composants. |
| Proxmox | Assistance sur le client API, les ressources et le provisionnement. | Intégration et vérification sur le cluster de laboratoire. |
| OPNsense | Assistance sur les échanges API, la découverte réseau et le pare-feu. | Intégration et validation des fonctionnalités sur l'environnement OPNsense. |
| Qualité et tests | Aide à l'analyse des résultats et des problèmes rencontrés. | Exécution de pytest, Ruff, Mypy et des vérifications réelles. |
| Documentation | Aide à la rédaction, à la structuration et à la relecture. | Vérification et adaptation de la documentation au projet. |

## 5. Chronologie synthétique de l'utilisation

La chronologie ci-dessous est établie à partir de l'historique Git du
dépôt TITAN. Les dates et les commits correspondent à des étapes de
développement identifiables.

Elle constitue une synthèse des principaux usages de ChatGPT associés
aux phases du projet, et non une transcription exhaustive de chaque
requête échangée.

| Date | Étape du projet et utilisation de ChatGPT | Traitement des propositions | Commit associé |
|---|---|---|---|
| 25/11/2026 | Initialisation de TITAN : réflexion sur la structure générale et le périmètre de la plateforme d'automatisation. | Les pistes techniques ont servi de support à la définition et à la structuration du projet. | `3392c48` |
| 29/11/2026 | Développement du client API Proxmox : aide à l'analyse des échanges API et à la structuration de l'accès au fournisseur. | Les propositions ont été examinées et intégrées en fonction des besoins du projet. | `4499fd5` |
| 30/11/2026 | Fiabilisation de la configuration et des validations du client Proxmox. | Les pistes d'amélioration ont été confrontées aux contraintes techniques et aux vérifications du code. | `96040f4` |
| 01/12/2026 | Reprise du README et rédaction de la documentation d'architecture et de déploiement. | Les contenus proposés ont été adaptés pour refléter les fonctionnalités réellement présentes. | `980ada5`, `ef99c21` |
| 02/12/2026 | Développement du moteur d'orchestration et intégration du workflow de préflight Proxmox. | L'aide a porté sur la logique d'exécution et l'analyse des comportements ; l'intégration a été réalisée et vérifiée dans le projet. | `109b585`, `608765a` |
| 03/12/2026 | Développement de la découverte et de l'inventaire des ressources du cluster Proxmox. | Les propositions ont été confrontées aux données retournées par l'API et aux besoins de l'interface en ligne de commande. | `2e28406`, `d3265e7` |
| 05/12/2026 | Début de l'ajout des capacités de provisionnement de machines virtuelles. | Assistance à l'analyse des étapes de provisionnement et à la structuration des fonctionnalités. | `8ee0444` |
| 06/12/2026 | Intégration du workflow de provisionnement de machines virtuelles. | Les développements ont été intégrés puis soumis aux vérifications automatisées et aux contrôles de l'environnement. | `b097eac` |
| 10/12/2026 | Développement de la découverte réseau et des fonctionnalités de gestion des VLAN avec OPNsense. | Les pistes proposées ont été confrontées aux réponses de l'API et à la configuration réelle du laboratoire. | `4b288fe` |
| 12/12/2026 | Extension des fonctionnalités de gestion réseau et pare-feu OPNsense. | Assistance à l'analyse des comportements et à l'amélioration des composants ; validation au moyen des tests et des échanges API. | `f1a4dcd` |
| 14/12/2026 | Ajout des opérations CRUD sur les règles de pare-feu gérées et finalisation de la documentation d'architecture. | Les propositions ont été examinées, adaptées et vérifiées avant la finalisation du rendu. | `4472995`, `7ebc8a2` |

Les sujets indiqués dans ce tableau décrivent les étapes attestées par les
commits. Ils ne prétendent pas reproduire mot pour mot les demandes adressées
à ChatGPT ni attribuer à l'outil l'intégralité des changements réalisés.

## 6. Vérification et contrôle des résultats

Les réponses et suggestions de l'intelligence artificielle n'ont pas été
considérées comme des résultats automatiquement fiables.

Elles ont été confrontées à plusieurs éléments :

- L'architecture et les objectifs de TITAN.
- Les contraintes de l'environnement de développement.
- Le comportement réel des API Proxmox et OPNsense.
- Les résultats des tests automatisés.
- Les contrôles de qualité et de typage.
- La cohérence entre le code et la documentation.

Les propositions pertinentes ont été conservées, puis adaptées ou corrigées
lorsque leur intégration nécessitait des ajustements.

Les éléments non adaptés aux besoins du projet n'ont pas été retenus.
Ce journal synthétise les principales utilisations et ne constitue pas un
inventaire exhaustif de chaque suggestion conservée, corrigée ou écartée.

La validation reposait notamment sur l'exécution effective du code, les tests,
les contrôles statiques et les expérimentations réalisées dans l'environnement
de laboratoire.

## 7. Bilan

ChatGPT a constitué un outil d'accompagnement technique régulier pendant le
développement de TITAN.

Son utilisation m'a notamment aidé à approfondir certaines notions,
à analyser des problèmes, à améliorer la qualité du code et à structurer
la documentation.

Cet accompagnement a soutenu un travail de développement dans lequel j'ai
conservé la maîtrise du périmètre, des priorités, des intégrations et des
validations.

Le résultat présenté repose sur une démarche de conception, de développement,
d'expérimentation et de vérification menée tout au long du projet.
