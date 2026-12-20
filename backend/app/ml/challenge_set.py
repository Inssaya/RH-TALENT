"""Hand-written challenge set: 36 answers (12 per level, EN and FR) written freely, NOT by the dataset generator.

They check whether the model only learned the generator's phrasing. Labels follow the same rubric (strong = the person
did something specific and shows an outcome or a difficulty; partial = some real content but thin; weak = fluff,
definition, "no experience"), but the labeller is the developer, not independent recruiters: this is a sanity check,
not a benchmark. Format: (language, skill asked about, answer, label)."""

CHALLENGE = [
    # ---- strong
    ("en", "Docker", "Last summer I containerised our Flask app. The image was 1.4 GB so I switched to a slim base and multi-stage builds and got it to 210 MB, which made our CI runs about 6 minutes faster. I also wrote the docker-compose file used by the whole team.", "strong"),
    ("en", "SQL", "I rewrote the monthly revenue report queries at my internship. The original joined three huge tables without indexes and took 40 minutes; I added two indexes and pre-aggregated the orders, and it now runs in under a minute.", "strong"),
    ("en", "negotiation", "I negotiated our packaging contract with a supplier who wanted a 12% price rise. I came with quotes from two competitors and a volume commitment, and we ended up with a 3% rise and net-60 payment terms.", "strong"),
    ("en", "Figma", "For a banking app I built the whole component library in Figma, around 60 components with variants. The tricky part was dark mode, so I defined colour tokens first. Developers told us hand-off questions dropped a lot.", "strong"),
    ("en", "recruitment", "I ran hiring for 9 sales roles in 2024. I wrote the scorecards, screened about 300 CVs and did the first interviews. Our average time to hire went from 52 to 34 days.", "strong"),
    ("en", "machine learning", "I trained a gradient boosting model to predict late deliveries from 18 months of order data. Only 7% of orders were late so I used class weights and judged it on recall at fixed precision. Operations now gets a daily list of risky orders.", "strong"),
    ("fr", "Docker", "J'ai conteneurisé l'application de gestion de stock de mon stage. Le plus compliqué était la base de données qui perdait ses données au redémarrage ; j'ai ajouté un volume et un script de sauvegarde. Le déploiement prend maintenant dix minutes au lieu d'une demi-journée.", "strong"),
    ("fr", "SQL", "Au stage, j'ai écrit les requêtes du tableau de bord des ventes. Les chiffres ne correspondaient pas à la comptabilité à cause de doublons dans une jointure ; je l'ai trouvé en comparant les totaux par jour et je l'ai corrigé avec une sous-requête. Les écarts sont passés de 4 % à moins de 0,2 %.", "strong"),
    ("fr", "gestion de projet", "J'ai piloté la migration de notre messagerie vers un nouvel outil pour 80 personnes. J'ai planifié trois vagues, formé les référents de chaque service et suivi les incidents dans Jira. Nous avons fini avec une semaine d'avance et sans perte de messages.", "strong"),
    ("fr", "prospection B2B", "J'ai ouvert 14 comptes dans l'hôtellerie en six mois. Je ciblais les directeurs d'achat sur LinkedIn puis je les appelais ; le plus dur était d'obtenir un rendez-vous, donc j'ai proposé une démonstration de 15 minutes seulement. Cela a doublé mon taux de réponse.", "strong"),
    ("fr", "SEO", "J'ai refondu les titres et descriptions de 120 pages produit d'une boutique en ligne et créé un plan de maillage interne. Après trois mois, le trafic organique avait augmenté de 38 % selon Google Analytics.", "strong"),
    ("fr", "Kubernetes", "J'ai déployé notre API sur Kubernetes avec Helm. Les pods redémarraient en boucle à cause d'une limite mémoire trop basse ; j'ai lu les métriques Prometheus et ajusté les ressources. Depuis, aucun redémarrage non voulu en deux mois.", "strong"),
    # ---- partial
    ("en", "Docker", "I have used Docker in a few projects to run the database and the app together.", "partial"),
    ("en", "SQL", "I wrote queries for reports at work, mostly selects with joins. My manager checked them.", "partial"),
    ("en", "negotiation", "In my team we negotiate with suppliers regularly and I joined some of the meetings to take notes.", "partial"),
    ("en", "Figma", "I designed some screens in Figma for a university project with three other students.", "partial"),
    ("en", "recruitment", "I helped the HR manager with recruitment, I posted the offers and scheduled interviews and the team was happy with it.", "partial"),
    ("en", "machine learning", "We trained a classification model in a course project and I was in charge of the data preparation part.", "partial"),
    ("fr", "Docker", "J'ai utilisé Docker pour lancer le projet de l'équipe sur mon ordinateur, avec un fichier que mon collègue avait écrit.", "partial"),
    ("fr", "SQL", "J'ai écrit des requêtes SQL pour extraire des listes de clients, des requêtes assez simples avec des filtres.", "partial"),
    ("fr", "gestion de projet", "J'ai participé à la gestion d'un projet interne, je m'occupais du suivi des tâches et des comptes rendus de réunion.", "partial"),
    ("fr", "prospection B2B", "Dans mon équipe, nous faisions de la prospection par téléphone toute la semaine et on a obtenu quelques rendez-vous.", "partial"),
    ("fr", "SEO", "J'ai travaillé sur le référencement d'un site, j'ai modifié des titres de pages.", "partial"),
    ("fr", "Kubernetes", "Nous avons utilisé Kubernetes dans mon entreprise et j'ai assisté à la mise en place par l'équipe infrastructure.", "partial"),
    # ---- weak
    ("en", "Docker", "Docker is a very popular technology that is used everywhere nowadays and it is really important for modern companies.", "weak"),
    ("en", "SQL", "I have no experience with SQL but I am a fast learner and very motivated to start.", "weak"),
    ("en", "negotiation", "I am a good communicator and I always find solutions. I like working with people.", "weak"),
    ("en", "Figma", "Not really.", "weak"),
    ("en", "recruitment", "Recruitment is the process of finding the right people for the right job, which is very important for every company and its success.", "weak"),
    ("en", "machine learning", "I am passionate about AI and I read a lot about it. It is the future and I want to be part of it.", "weak"),
    ("fr", "Docker", "Docker est une technologie très utilisée aujourd'hui, c'est très important pour les entreprises modernes.", "weak"),
    ("fr", "SQL", "Je n'ai jamais utilisé SQL mais j'apprends vite et je suis très motivé.", "weak"),
    ("fr", "gestion de projet", "Je suis quelqu'un de sérieux, organisé et j'aime travailler en équipe. Je m'adapte à tout.", "weak"),
    ("fr", "prospection B2B", "Oui un peu.", "weak"),
    ("fr", "SEO", "Le SEO consiste à améliorer la visibilité d'un site sur les moteurs de recherche, c'est essentiel pour toute entreprise.", "weak"),
    ("fr", "Kubernetes", "J'en ai entendu parler mais je ne connais que la théorie, je n'ai pas vraiment pratiqué.", "weak"),
]
