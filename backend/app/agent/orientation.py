"""Parcours d'orientation personnalisée (SA-66).

Le BACKEND compare le profil du candidat aux formations du catalogue ; le modèle ne fait
qu'expliquer le résultat (choix du document SA-61 : « calcul reproductible et explicable »).

Pour chaque formation :
1. l'accès : le bac du candidat figure-t-il dans les prérequis publiés ?
   (« BAC (Math – Sciences – Informatique – Technique) », « Prépa|Licence|Mastère »…)
2. l'affinité : combien de ses centres d'intérêt correspondent au nom, à la description
   et aux spécialités de la formation ?
3. un score simple, pour classer : affinité d'abord, puis accès.

Si la section du bac ou les centres d'intérêt manquent, le résultat dit quoi demander.
"""
import unicodedata

# Section du bac (valeurs du profil SA-37) -> mots qui la désignent dans les prérequis de l'IIT
MOTS_DU_BAC = {
    "Mathématiques": ("math",),
    "Sciences expérimentales": ("sciences",),
    "Sciences": ("sciences",),
    "Sciences de l'informatique": ("informatique",),
    "Technique": ("technique",),
    "Économie et gestion": ("economie", "gestion"),
    "Lettres": ("lettres",),
    "Sport": ("sport",),
}

# Centre d'intérêt (valeurs du profil SA-37) -> mots qu'on cherche dans la formation
MOTS_DES_INTERETS = {
    "développement web": ("logiciel", "web", "developpement", "informatique"),
    "intelligence artificielle": ("intelligence artificielle", "intelligent", "data", "donnees", "business intelligence"),
    "cybersécurité": ("cyber", "securite"),
    "réseaux": ("reseau",),
    "informatique": ("informatique", "logiciel", "donnees", "data", "reseau", "cyber", "embarque"),
    "données": ("data", "donnees", "analyse", "business intelligence"),
    "robotique": ("mecatronique", "robot", "embarque", "automat"),
    "mécanique": ("mecanique", "mecatronique"),
    "électricité et électronique": ("electri", "electron", "embarque", "energie"),
    "génie civil": ("civil", "batiment", "architecture"),
    "gestion et business": ("gestion", "business", "management", "marketing", "finance", "econom", "comptab"),
    "mathématiques": ("data", "donnees", "finance", "informatique", "analyse"),
    "physique": ("energie", "electri", "mecanique", "procedes"),
    "biologie": ("procedes",),
    "santé": (),
}

NB_PROPOSITIONS = 3
NB_PLUS_TARD = 2

POINTS_ACCES = {"accessible": 2, "a_verifier": 1, "apres_prepa_ou_licence": 0, "non_accessible": -5}

SEUIL_NON_PUBLIE = (
    "La moyenne minimale n'est pas publiée : elle est à confirmer avec le service des admissions."
)


def normaliser(texte: str) -> str:
    sans_accents = unicodedata.normalize("NFD", (texte or "").lower())
    lettres = "".join(c for c in sans_accents if unicodedata.category(c) != "Mn")
    return " ".join("".join(c if c.isalnum() else " " for c in lettres).split())


def manquants(profil: dict) -> list[str]:
    """Ce qu'il faut encore demander au candidat pour l'orienter."""
    absents = []
    if not profil.get("bac_section"):
        absents.append("section du bac")
    if not profil.get("interets"):
        absents.append("centres d'intérêt")
    return absents


def evaluer_acces(prerequis: list[str], bac_section: str) -> tuple[str, str]:
    """Renvoie (code d'accès, explication) pour un bac donné."""
    texte = normaliser(" ".join(prerequis))
    if not texte:
        return "a_verifier", "conditions d'admission non publiées, à vérifier"
    mots_bac = MOTS_DU_BAC.get(bac_section, (normaliser(bac_section),))
    if "bac" in texte.split():
        sections_listees = any(m in texte for mots in MOTS_DU_BAC.values() for m in mots)
        if not sections_listees:
            return "accessible", "ouverte après le bac (section à confirmer)"
        if any(m in texte for m in mots_bac):
            return "accessible", f"ton bac ({bac_section}) fait partie des bacs demandés"
        return "non_accessible", f"ton bac ({bac_section}) ne figure pas dans les prérequis"
    if any(m in texte for m in ("prepa", "licence", "master")):
        return "apres_prepa_ou_licence", "accessible après une prépa ou une licence, pas directement après le bac"
    return "a_verifier", "conditions à vérifier"


def evaluer_affinite(formation: dict, interets: list[str]) -> list[str]:
    """Les centres d'intérêt du candidat qui correspondent à la formation."""
    texte = normaliser(" ".join([formation.get("nom") or "", formation.get("description") or ""]
                                + list(formation.get("specialites") or [])))
    trouves = []
    for interet in interets:
        mots = MOTS_DES_INTERETS.get(interet, (normaliser(interet),))
        if any(m and m in texte for m in mots):
            trouves.append(interet)
    return trouves


def classer(formations: list[dict], profil: dict) -> dict:
    """Classe les formations pour ce profil. ``formations`` : nom, etablissement, niveau,
    description, specialites, prerequis (liste de textes), frais."""
    absents = manquants(profil)
    if absents:
        return {"statut": "profil_incomplet", "manquant": absents}

    bac = profil["bac_section"]
    interets = list(profil["interets"])
    evaluees = []
    for f in formations:
        acces, explication = evaluer_acces(f.get("prerequis") or [], bac)
        affinite = evaluer_affinite(f, interets)
        raisons = [f"correspond à ton intérêt pour : {', '.join(affinite)}"] if affinite else []
        raisons.append(explication)
        evaluees.append({
            "nom": f["nom"],
            "etablissement": f["etablissement"],
            "niveau": f.get("niveau"),
            "acces": acces,
            "raisons": raisons,
            "frais": f.get("frais") or [],
            "_score": 3 * len(affinite) + POINTS_ACCES[acces],
            "_affinite": len(affinite),
        })

    def tri(e):
        return (-e["_score"], e["nom"])

    maintenant = sorted([e for e in evaluees if e["acces"] in ("accessible", "a_verifier")], key=tri)
    if any(e["_affinite"] for e in maintenant):
        maintenant = [e for e in maintenant if e["_affinite"]]
    plus_tard = sorted([e for e in evaluees if e["acces"] == "apres_prepa_ou_licence" and e["_affinite"]], key=tri)

    def propre(e):
        return {k: v for k, v in e.items() if not k.startswith("_")}

    resultat = {
        "statut": "ok" if maintenant else "aucune_formation",
        "profil_utilise": {"bac_section": bac, "interets": interets, "moyenne": profil.get("moyenne")},
        "propositions": [propre(e) for e in maintenant[:NB_PROPOSITIONS]],
        "plus_tard": [propre(e) for e in plus_tard[:NB_PLUS_TARD]],
        "a_savoir": [SEUIL_NON_PUBLIE],
    }
    if maintenant and not any(e["_affinite"] for e in maintenant[:NB_PROPOSITIONS]):
        resultat["a_savoir"].append("Aucune formation ne correspond directement à ses centres d'intérêt.")
    return resultat
