"""Synthetic interview dataset (EN + FR) for the answer-quality model.

HONESTY NOTE: these labels are synthetic. An answer is assembled from components (ownership, specific tool/task, outcome,
difficulty, or fluff/definition/"no experience"), and its label follows a fixed rule from the components it contains:

    strong  = ownership AND specifics, plus an outcome or a difficulty
    partial = some real content (ownership, or specifics, or an outcome) but not enough for "strong"
    weak    = only fluff, a definition, "no experience", a hedge, or a one-liner

Length is decoupled from quality on purpose (strong answers can be short, weak ones long). A model trained here learns
this generator's idea of quality, so its test score is NOT a measure of accuracy on real candidates; that needs real
interviews rated by recruiters (see evaluate.py --from-feedback).

1,000 synthetic candidates x 9 answers: 30% strong / 40% medium / 30% weak candidates, each candidate's answers mix
levels according to their tier. Each candidate answers questions from three job families (7 skill/requirement questions
+ 2 shared questions), so candidates and question families can be held out independently.
"""
import random
from dataclasses import asdict, dataclass

TIERS = {"strong": (0.30, (0.70, 0.25, 0.05)), "medium": (0.40, (0.20, 0.55, 0.25)), "weak": (0.30, (0.05, 0.25, 0.70))}
LABELS = ("weak", "partial", "strong")  # order of the model's classes

# family -> skills, tools, tasks (past tense, no subject), results (with {n}), difficulties (problem, fix)
_F = {
    "software": dict(
        skills=["Python", "FastAPI", "Docker", "PostgreSQL", "REST APIs", "unit testing"],
        tools=["GitHub Actions", "pytest", "Redis", "Postman"],
        en=dict(tasks=["built a REST API for order tracking", "containerised a legacy service and automated its deployment",
                       "wrote the test suite and the CI pipeline for our backend"],
                results=["response times dropped by {n}%", "deployments went from 2 hours to {n} minutes"],
                diffs=[("a memory leak under load", "profiling it and fixing the connection pooling"),
                       ("flaky integration tests", "isolating the database state per test")]),
        fr=dict(tasks=["construit une API REST pour le suivi des commandes", "conteneurisé un ancien service et automatisé son déploiement",
                       "écrit la suite de tests et le pipeline CI de notre backend"],
                results=["les temps de réponse ont baissé de {n} %", "les déploiements sont passés de 2 heures à {n} minutes"],
                diffs=[("une fuite mémoire sous charge", "profiler le code et corriger le pool de connexions"),
                       ("des tests d'intégration instables", "isoler l'état de la base pour chaque test")])),
    "data": dict(
        skills=["SQL", "pandas", "machine learning", "data visualisation", "A/B testing", "feature engineering"],
        tools=["scikit-learn", "Power BI", "Jupyter", "Airflow"],
        en=dict(tasks=["trained a churn prediction model on two years of customer data", "built the weekly sales dashboard from raw SQL tables",
                       "cleaned and joined five data sources for the monthly analysis"],
                results=["manual reporting time fell by {n}%", "the model identified {n}% of churners one month earlier"],
                diffs=[("heavy class imbalance", "resampling and choosing precision-recall metrics"),
                       ("inconsistent customer ids across systems", "building a matching table with fuzzy rules")]),
        fr=dict(tasks=["entraîné un modèle de prédiction du churn sur deux ans de données clients", "construit le tableau de bord hebdomadaire des ventes à partir de tables SQL",
                       "nettoyé et fusionné cinq sources de données pour l'analyse mensuelle"],
                results=["le temps de reporting manuel a diminué de {n} %", "le modèle a repéré {n} % des clients perdus un mois plus tôt"],
                diffs=[("un fort déséquilibre des classes", "rééchantillonner et choisir des métriques précision-rappel"),
                       ("des identifiants clients incohérents entre systèmes", "créer une table de correspondance avec des règles floues")])),
    "devops": dict(
        skills=["Kubernetes", "Terraform", "CI/CD", "Linux administration", "monitoring", "AWS"],
        tools=["Prometheus", "Grafana", "Ansible", "GitLab CI"],
        en=dict(tasks=["migrated our services to Kubernetes with Helm charts", "wrote the Terraform modules for our staging and production",
                       "set up monitoring and alerting for all production services"],
                results=["downtime fell by {n}%", "new environments are created in {n} minutes instead of days"],
                diffs=[("pods restarting under memory pressure", "tuning resource limits after reading the metrics"),
                       ("secrets leaking into logs", "moving them to a vault and masking the output")]),
        fr=dict(tasks=["migré nos services vers Kubernetes avec des charts Helm", "écrit les modules Terraform de nos environnements de test et de production",
                       "mis en place la supervision et les alertes de tous les services en production"],
                results=["les interruptions ont baissé de {n} %", "de nouveaux environnements sont créés en {n} minutes au lieu de plusieurs jours"],
                diffs=[("des pods qui redémarraient sous pression mémoire", "ajuster les limites de ressources grâce aux métriques"),
                       ("des secrets qui fuitaient dans les logs", "les déplacer vers un coffre-fort et masquer la sortie")])),
    "marketing": dict(
        skills=["SEO", "Google Analytics", "email marketing", "content strategy", "social media advertising", "campaign reporting"],
        tools=["HubSpot", "Mailchimp", "Semrush", "Canva"],
        en=dict(tasks=["planned and ran a three-month LinkedIn campaign for a B2B launch", "rewrote forty product pages to target search intent",
                       "set up the monthly campaign report in Google Analytics"],
                results=["qualified leads rose by {n}%", "organic traffic grew by {n}% in four months"],
                diffs=[("a very small budget", "focusing on two audiences and testing creatives weekly"),
                       ("poor tracking of conversions", "defining events and cleaning the UTM tags")]),
        fr=dict(tasks=["planifié et mené une campagne LinkedIn de trois mois pour un lancement B2B", "réécrit quarante pages produit pour cibler l'intention de recherche",
                       "mis en place le rapport mensuel de campagne dans Google Analytics"],
                results=["les prospects qualifiés ont augmenté de {n} %", "le trafic organique a progressé de {n} % en quatre mois"],
                diffs=[("un budget très limité", "me concentrer sur deux audiences et tester les visuels chaque semaine"),
                       ("un mauvais suivi des conversions", "définir des événements et nettoyer les balises UTM")])),
    "sales": dict(
        skills=["B2B prospecting", "negotiation", "CRM management", "account management", "sales forecasting", "cold calling"],
        tools=["Salesforce", "LinkedIn Sales Navigator", "Excel", "Pipedrive"],
        en=dict(tasks=["opened twelve new accounts in the retail sector", "negotiated a three-year contract with a regional distributor",
                       "rebuilt the pipeline in the CRM and the weekly forecast"],
                results=["revenue in my territory grew by {n}%", "the closing rate improved from 15% to {n}%"],
                diffs=[("a client who kept delaying the decision", "involving their finance lead with a clear ROI case"),
                       ("an unreliable forecast", "scoring each deal on four criteria")]),
        fr=dict(tasks=["ouvert douze nouveaux comptes dans le secteur de la distribution", "négocié un contrat de trois ans avec un distributeur régional",
                       "reconstruit le pipeline dans le CRM et la prévision hebdomadaire"],
                results=["le chiffre d'affaires de mon secteur a progressé de {n} %", "le taux de closing est passé de 15 % à {n} %"],
                diffs=[("un client qui repoussait sans cesse sa décision", "impliquer son directeur financier avec un argumentaire de retour sur investissement"),
                       ("des prévisions peu fiables", "noter chaque affaire selon quatre critères")])),
    "finance": dict(
        skills=["financial reporting", "budgeting", "IFRS", "cash-flow forecasting", "reconciliations", "Excel modelling"],
        tools=["SAP", "Excel", "Sage", "Power BI"],
        en=dict(tasks=["prepared the monthly closing and the management accounts", "built the cash-flow forecast model for the next twelve months",
                       "automated the bank reconciliations with Excel macros"],
                results=["the closing was shortened by {n} days", "forecast error dropped to {n}%"],
                diffs=[("intercompany balances that never matched", "creating a shared mapping and a weekly check"),
                       ("late invoices distorting the forecast", "adding an accrual step with the purchasing team")]),
        fr=dict(tasks=["préparé la clôture mensuelle et les comptes de gestion", "construit le modèle de prévision de trésorerie sur les douze prochains mois",
                       "automatisé les rapprochements bancaires avec des macros Excel"],
                results=["la clôture a été raccourcie de {n} jours", "l'erreur de prévision est tombée à {n} %"],
                diffs=[("des soldes intercompagnies qui ne concordaient jamais", "créer une table de correspondance commune et un contrôle hebdomadaire"),
                       ("des factures tardives qui faussaient la prévision", "ajouter une étape de provision avec le service achats")])),
    "hr": dict(
        skills=["recruitment", "onboarding", "payroll", "employee relations", "training plans", "HR reporting"],
        tools=["Workday", "Excel", "LinkedIn Recruiter", "BambooHR"],
        en=dict(tasks=["ran the full recruitment process for fifteen technical roles", "redesigned the onboarding programme for new hires",
                       "prepared the monthly payroll and the social declarations"],
                results=["time to hire fell by {n} days", "first-year turnover dropped by {n}%"],
                diffs=[("very few applicants for a rare profile", "sourcing directly and training an internal candidate"),
                       ("payroll errors every month", "building a checklist and a second review")]),
        fr=dict(tasks=["mené tout le processus de recrutement de quinze postes techniques", "repensé le parcours d'intégration des nouveaux arrivants",
                       "préparé la paie mensuelle et les déclarations sociales"],
                results=["le délai de recrutement a baissé de {n} jours", "le turnover de première année a diminué de {n} %"],
                diffs=[("très peu de candidats pour un profil rare", "chercher directement les profils et former un candidat interne"),
                       ("des erreurs de paie chaque mois", "créer une liste de contrôle et une seconde relecture")])),
    "logistics": dict(
        skills=["inventory management", "route planning", "supplier management", "warehouse operations", "customs documents", "demand planning"],
        tools=["SAP", "Excel", "WMS", "Power BI"],
        en=dict(tasks=["reorganised the warehouse layout and the picking routes", "negotiated delivery windows with five key suppliers",
                       "built the weekly stock forecast for the top two hundred references"],
                results=["picking time fell by {n}%", "stock-outs decreased by {n}%"],
                diffs=[("a supplier delivering late every week", "agreeing a penalty clause and a backup supplier"),
                       ("inaccurate stock counts", "introducing cycle counting")]),
        fr=dict(tasks=["réorganisé l'implantation de l'entrepôt et les circuits de préparation", "négocié les créneaux de livraison avec cinq fournisseurs clés",
                       "construit la prévision hebdomadaire des stocks pour les deux cents références principales"],
                results=["le temps de préparation a baissé de {n} %", "les ruptures de stock ont diminué de {n} %"],
                diffs=[("un fournisseur en retard chaque semaine", "convenir d'une clause de pénalité et d'un fournisseur de secours"),
                       ("des stocks inexacts", "mettre en place des inventaires tournants")])),
    "design": dict(
        skills=["user research", "wireframing", "Figma", "design systems", "usability testing", "prototyping"],
        tools=["Figma", "Miro", "Maze", "Notion"],
        en=dict(tasks=["interviewed twelve users and redesigned the checkout flow", "created the component library and its usage guidelines",
                       "ran usability tests on a clickable prototype of the mobile app"],
                results=["checkout completion rose by {n}%", "design hand-off time fell by {n}%"],
                diffs=[("conflicting feedback from stakeholders", "using the research findings to prioritise"),
                       ("inconsistent buttons across screens", "defining shared tokens and components")]),
        fr=dict(tasks=["interrogé douze utilisateurs et repensé le parcours de paiement", "créé la bibliothèque de composants et ses règles d'usage",
                       "mené des tests d'utilisabilité sur un prototype cliquable de l'application mobile"],
                results=["le taux de finalisation du paiement a augmenté de {n} %", "le temps de transmission aux développeurs a baissé de {n} %"],
                diffs=[("des retours contradictoires des parties prenantes", "m'appuyer sur les résultats de la recherche pour prioriser"),
                       ("des boutons incohérents d'un écran à l'autre", "définir des composants et des variables communs")])),
    "support": dict(
        skills=["ticket handling", "customer communication", "knowledge base writing", "escalation management", "CRM tools", "service level reporting"],
        tools=["Zendesk", "Freshdesk", "Excel", "Slack"],
        en=dict(tasks=["handled about eighty tickets a day for a SaaS product", "wrote forty articles for the help centre from recurring questions",
                       "defined the escalation rules between first and second line"],
                results=["first-response time fell by {n}%", "ticket volume dropped by {n}%"],
                diffs=[("an angry customer after a long outage", "calling them, explaining the cause and following up daily"),
                       ("repeated tickets about the same bug", "documenting a workaround and alerting the product team")]),
        fr=dict(tasks=["traité environ quatre-vingts tickets par jour pour un produit SaaS", "rédigé quarante articles du centre d'aide à partir des questions récurrentes",
                       "défini les règles d'escalade entre le premier et le second niveau"],
                results=["le délai de première réponse a baissé de {n} %", "le volume de tickets a diminué de {n} %"],
                diffs=[("un client furieux après une longue panne", "l'appeler, expliquer la cause et faire un suivi quotidien"),
                       ("des tickets répétés sur le même bug", "documenter une solution de contournement et alerter l'équipe produit")])),
    "project": dict(
        skills=["project planning", "risk management", "stakeholder communication", "Agile delivery", "budget tracking", "reporting"],
        tools=["Jira", "MS Project", "Confluence", "Excel"],
        en=dict(tasks=["led a six-person team delivering a customer portal in nine months", "built the project plan and the risk register for a migration",
                       "ran the weekly steering meeting and the status reports"],
                results=["the project finished {n}% under budget", "delivery slipped by only {n} days"],
                diffs=[("scope creep from two departments", "a change-request process signed by the sponsor"),
                       ("a key developer leaving mid-project", "reassigning tasks and documenting the handover")]),
        fr=dict(tasks=["dirigé une équipe de six personnes pour livrer un portail client en neuf mois", "construit le plan de projet et le registre des risques d'une migration",
                       "animé le comité de pilotage hebdomadaire et les rapports d'avancement"],
                results=["le projet a fini {n} % sous le budget", "la livraison n'a glissé que de {n} jours"],
                diffs=[("des demandes qui s'accumulaient venant de deux services", "un processus de demande de changement signé par le sponsor"),
                       ("un développeur clé qui est parti en cours de projet", "réaffecter les tâches et documenter la passation")])),
    "education": dict(
        skills=["lesson planning", "classroom management", "curriculum design", "assessment", "e-learning tools", "student mentoring"],
        tools=["Moodle", "Google Classroom", "Kahoot", "PowerPoint"],
        en=dict(tasks=["designed a twelve-week course on spreadsheets for adult learners", "built the assessment grids and the feedback process",
                       "moved my lessons online and recorded the core modules"],
                results=["the pass rate rose by {n}%", "attendance improved by {n}%"],
                diffs=[("learners with very different levels", "grouping them and preparing two tracks"),
                       ("low engagement online", "adding short quizzes after each video")]),
        fr=dict(tasks=["conçu un cours de douze semaines sur les tableurs pour des adultes en formation", "construit les grilles d'évaluation et le processus de retour aux élèves",
                       "mis mes cours en ligne et enregistré les modules principaux"],
                results=["le taux de réussite a augmenté de {n} %", "l'assiduité s'est améliorée de {n} %"],
                diffs=[("des apprenants de niveaux très différents", "les regrouper et préparer deux parcours"),
                       ("une faible participation en ligne", "ajouter de courts quiz après chaque vidéo")])),
}
FAMILIES = sorted(_F)

# --- sentence templates --------------------------------------------------------------------------------------------
_T = {
    "en": dict(
        own_spec=["I {task} using {skill} and {tool}.", "On my last project I {task}, mainly with {skill} ({tool}).",
                  "During my internship I {task}; {skill} and {tool} were the main tools."],
        spec_team=["In my team we {task} with {skill} and {tool}.", "Our team {task}, using {skill}."],
        own_only=["I was in charge of a part of this work.", "I took care of several tasks around this topic.",
                  "I helped on this kind of work with my colleagues."],
        outcome=["As a result, {result}.", "In the end {result}."],
        outcome_vague=["The team was happy with the result.", "In the end it worked well for everyone."],
        diff=["The hardest part was {diff}; I solved it by {fix}.", "One difficulty was {diff}, which I handled by {fix}."],
        ctx=["This was over about {n} months.", "I did this alone for the first weeks, then with one colleague."],
        definition=["{skill} is a widely used approach in this field that helps teams to work better and faster.",
                    "{skill} is a tool and method that many companies rely on today."],
        noexp=["I have no direct experience with {skill}, but I learn quickly and I am very motivated.",
               "I have never used {skill} at work, however I am willing to learn."],
        fluff=["I am a hard-working team player with a strong ability to adapt and a passion for excellence.",
               "I always give my best and I like challenges and new opportunities.",
               "I am motivated, serious and I communicate well with everybody."],
        hedge=["I know the basics of {skill} from a course, only in theory.", "I am a bit familiar with {skill}."],
        short=["Yes, a little.", "Not really.", "I have heard about it.", "It went fine."],
        filler=["It was an interesting experience.", "I learnt a lot at that time.", "I enjoyed the work."],
        plan_strong="In my first 30 days I would review the current {skill} and {tool} setup with the team, choose one concrete improvement and measure it with a clear indicator, aiming for {n}%.",
        plan_partial="I would get to know the team and the tools and then see what can be improved.",
        plan_weak="I like the company and I think this is a great opportunity for me."),
    "fr": dict(
        own_spec=["J'ai {task} avec {skill} et {tool}.", "Sur mon dernier projet, j'ai {task}, principalement avec {skill} ({tool}).",
                  "Pendant mon stage, j'ai {task} ; {skill} et {tool} étaient les principaux outils."],
        spec_team=["Dans mon équipe, nous avons {task} avec {skill} et {tool}.", "Notre équipe a {task}, en utilisant {skill}."],
        own_only=["J'étais en charge d'une partie de ce travail.", "Je me suis occupé de plusieurs tâches autour de ce sujet.",
                  "J'ai aidé sur ce type de travail avec mes collègues."],
        outcome=["Résultat : {result}.", "Au final, {result}."],
        outcome_vague=["L'équipe était contente du résultat.", "Au final, cela a bien fonctionné pour tout le monde."],
        diff=["Le plus difficile était {diff} ; pour le résoudre, j'ai dû {fix}.", "Une difficulté était {diff} ; j'ai dû {fix}."],
        ctx=["Cela a duré environ {n} mois.", "Je l'ai fait seul les premières semaines, puis avec un collègue."],
        definition=["{skill} est une approche très utilisée dans ce domaine qui aide les équipes à travailler mieux et plus vite.",
                    "{skill} est un outil et une méthode sur lesquels beaucoup d'entreprises s'appuient aujourd'hui."],
        noexp=["Je n'ai pas d'expérience directe avec {skill}, mais j'apprends vite et je suis très motivé.",
               "Je n'ai jamais utilisé {skill} au travail, mais je suis prêt à apprendre."],
        fluff=["Je suis une personne travailleuse, avec un bon esprit d'équipe et une grande capacité d'adaptation.",
               "Je donne toujours le meilleur de moi-même et j'aime les défis et les nouvelles opportunités.",
               "Je suis motivé, sérieux et je communique bien avec tout le monde."],
        hedge=["Je connais les bases de {skill} grâce à un cours, seulement en théorie.", "Je connais un peu {skill}."],
        short=["Oui, un peu.", "Pas vraiment.", "J'en ai entendu parler.", "Ça s'est bien passé."],
        filler=["C'était une expérience intéressante.", "J'ai beaucoup appris à cette époque.", "J'ai aimé ce travail."],
        plan_strong="Pendant mes 30 premiers jours, j'examinerais avec l'équipe la configuration actuelle de {skill} et {tool}, je choisirais une amélioration concrète et je la mesurerais avec un indicateur clair, avec un objectif de {n} %.",
        plan_partial="Je ferais connaissance avec l'équipe et les outils, puis je verrais ce qu'on peut améliorer.",
        plan_weak="J'aime l'entreprise et je pense que c'est une belle opportunité pour moi."),
}
_REQ_LABEL = {"en": "hands-on experience with {skill}", "fr": "expérience concrète de {skill}"}

# recipes: which components an answer of each label contains (the label follows from them, see `label_of`)
_RECIPES = {
    "strong": [("own_spec", "outcome"), ("own_spec", "diff"), ("own_spec", "outcome", "diff"), ("own_spec", "outcome_vague", "ctx"),
               ("own_spec", "outcome", "diff", "ctx")],
    "partial": [("own_spec",), ("spec_team", "outcome"), ("own_only", "outcome"), ("spec_team", "diff"), ("own_spec", "hedge"),
                ("own_only", "outcome_vague"), ("spec_team",)],
    "weak": [("definition",), ("noexp",), ("fluff",), ("short",), ("hedge",), ("definition", "fluff"), ("fluff", "fluff"),
             ("noexp", "fluff"), ("short", "filler")],
}
_OWN = {"own_spec", "own_only"}
_SPEC = {"own_spec", "spec_team"}


def label_of(components: tuple[str, ...]) -> str:
    """The labelling rule. Strong needs ownership AND specifics, plus an outcome or a difficulty."""
    c = set(components)
    if {"own_spec"} <= c and c & {"outcome", "outcome_vague", "diff"}:
        return "strong"
    if c & (_OWN | _SPEC | {"outcome"}):
        return "partial"
    return "weak"


@dataclass
class Row:
    candidate: int
    tier: str
    family: str
    lang: str
    kind: str  # gap | shared
    question: str
    target: str
    answer: str
    label: str
    components: str


def _render(rng: random.Random, lang: str, family: str, skill: str, label: str, shared: int | None) -> tuple[str, tuple[str, ...]]:
    t, f = _T[lang], _F[family][lang]
    tool = rng.choice(_F[family]["tools"])
    n = rng.choice([15, 20, 25, 30, 35, 40, 45, 50])
    if shared == 1:  # "why this role / first 30 days"
        comps = {"strong": ("own_spec", "outcome"), "partial": ("own_only",), "weak": ("fluff",)}[label]
        text = {"strong": t["plan_strong"], "partial": t["plan_partial"], "weak": t["plan_weak"]}[label].format(skill=skill, tool=tool, n=n)
        return text, comps
    comps = rng.choice(_RECIPES[label])
    task = rng.choice(f["tasks"])
    result = rng.choice(f["results"]).format(n=n)
    diff, fix = rng.choice(f["diffs"])
    parts = []
    for c in comps:
        parts.append(rng.choice(t[c]).format(skill=skill, tool=tool, task=task, result=result, diff=diff, fix=fix, n=rng.choice([2, 3, 4, 6, 8])))
    if rng.random() < 0.35:  # neutral padding so length says little about quality
        parts.insert(rng.randrange(len(parts) + 1), rng.choice(t["filler"]))
    if rng.random() < 0.20:
        parts.append(rng.choice(t["filler"]))
    return " ".join(parts), comps


def _question(lang: str, kind: str, skill: str, shared_i: int | None) -> tuple[str, str]:
    from ..ai.interview import SHARED, TEMPLATES
    if kind == "shared":
        return SHARED[lang][shared_i or 0], ""
    if _asked_as_requirement(skill):
        label = _REQ_LABEL[lang].format(skill=skill)
        return TEMPLATES[lang]["requirement"].format(label=label), label
    return TEMPLATES[lang]["skill"].format(label=skill), skill


def _asked_as_requirement(skill: str) -> bool:
    return (sum(map(ord, skill)) % 4) == 0  # deterministic ~25% of skills are asked as requirements


def generate(n_candidates: int = 1000, answers_per: int = 9, seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    tiers = []
    for name, (share, _) in TIERS.items():
        tiers += [name] * round(n_candidates * share)
    tiers = (tiers + ["medium"] * n_candidates)[:n_candidates]
    rng.shuffle(tiers)
    rows: list[Row] = []
    for cid, tier in enumerate(tiers):
        lang = rng.choice(["en", "fr"])
        fams = rng.sample(FAMILIES, 3)
        plan = [(fams[0], "gap")] * 3 + [(fams[1], "gap")] * 2 + [(fams[2], "gap")] * 2 + [(fams[0], "shared"), (fams[1], "shared")]
        plan = plan[:answers_per]
        weights = TIERS[tier][1]
        skills = {f: rng.sample(_F[f]["skills"], 3) for f in fams}
        used: dict[str, int] = {}
        for fam, kind in plan:
            label = rng.choices(LABELS[::-1], weights=weights)[0]  # weights are (strong, partial, weak)
            if kind == "shared":
                s_i = 0 if fam == fams[0] else 1
                skill = skills[fam][0]
                q, target = _question(lang, "shared", skill, s_i)
                answer, comps = _render(rng, lang, fam, skill, label, shared=1 if s_i == 1 else None)
            else:
                i = used.get(fam, 0)
                used[fam] = i + 1
                skill = skills[fam][i % 3]
                q, target = _question(lang, "gap", skill, None)
                answer, comps = _render(rng, lang, fam, skill, label, shared=None)
            assert label_of(comps) == label, (label, comps)
            rows.append(Row(cid, tier, fam, lang, kind, q, target, answer, label, "+".join(comps)))
    return [asdict(r) for r in rows]
