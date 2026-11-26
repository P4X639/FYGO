"""Construction DÉTERMINISTE des arguments des outils de données (V0.22, chantier C) — DÉSACTIVÉE par défaut.

Constat V0.21 (docs/V021-OUTILS.md) : le routage par règles choisit le bon outil (19/20) mais le modèle écrit de mauvais
arguments (`mesure='*'`, remise manquante oubliée, filtre absent). Ici, les arguments sont construits SANS le modèle, à partir
de la question et du SCHÉMA RÉEL du fichier (noms de colonnes, types, valeurs des colonnes de texte) :

    question ──► fichier nommé (résolu sous les racines de l'espace documentaire, contrôle de périmètre inchangé)
             ──► schéma (fygo.dataset.load : colonnes, types, valeurs distinctes des colonnes de texte)
             ──► agrégat, mesure, filtres, périodes, regroupement, tri, top, colonne calculée (fygo.dataexpr)
             ──► Plan(outil, arguments)   ou   Refus(motif, sorte)

Principes :
- rien n'est deviné hors du schéma : une colonne ou une valeur n'est retenue que si elle EXISTE dans le fichier ;
- une ambiguïté (deux colonnes possibles, valeur présente dans deux colonnes, mesure introuvable) donne un Refus motivé,
  jamais un calcul approximatif ; sorte « incomplet » (un repli par modèle reste possible) ou « refus » (sécurité, jointure,
  colonne inexistante : aucun repli) ;
- aucun code n'est exécuté : la sortie est une opération déclarative de fygo.dataset, exécutée par l'outil habituel
  (`Assistant.execute` : droits, Guardian, journal) ;
- la réponse est COMPOSÉE à partir du résultat de l'outil (`compose`) : aucun chiffre ne vient du modèle.

Sert aussi à VALIDER et CORRIGER des arguments écrits par le modèle (`valider`) et à construire un schéma JSON contraint
(`schema_json`, `depuis_schema`) pour la stratégie « schema ».
"""
from __future__ import annotations

import json
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

FICHIER = re.compile(r"(?<![\w/.~-])([\w.\-]+\.(?:csv|tsv|xlsx|jsonl|json))\b", re.I)
CHEMIN = re.compile(r"(?:^|\s)((?:~|\.\.|/)[^\s,;?]*)")
MAX_VALEURS = 60                                  # au-delà, une colonne de texte n'offre pas ses valeurs comme filtres
MOIS = ["janvier", "fevrier", "mars", "avril", "mai", "juin", "juillet", "aout", "septembre", "octobre", "novembre", "decembre"]
ORD = {"premier": 1, "1er": 1, "1e": 1, "deuxieme": 2, "second": 2, "2e": 2, "2eme": 2, "troisieme": 3, "3e": 3, "3eme": 3,
       "quatrieme": 4, "4e": 4, "4eme": 4, "dernier": 4}
NOMBRES = {"deux": 2, "trois": 3, "quatre": 4, "cinq": 5, "six": 6, "sept": 7, "huit": 8, "neuf": 9, "dix": 10}


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = s.replace("’", "'")
    return re.sub(r"\s+", " ", s).strip()


def _w(s: str) -> str:
    """motif « mot entier » sur texte normalisé"""
    return r"(?<![a-z0-9])" + re.escape(s) + r"(?![a-z0-9])"


@dataclass
class Plan:
    outil: str
    args: dict
    explication: list[str] = field(default_factory=list)
    forme: str = "scalaire"                       # scalaire | classement | lignes | manquants | groupes


@dataclass
class Refus:
    motif: str
    sorte: str = "incomplet"                      # incomplet (repli possible) | refus (aucun repli)


@dataclass
class Schema:
    colonnes: list[str]
    types: dict                                   # colonne → type fygo.dataset (texte, entier, decimal, date, booleen…)
    valeurs: dict                                 # colonne de texte → valeurs distinctes (≤ MAX_VALEURS)
    unites: dict                                  # colonne → unité reconnue (kg, €…) si déclarée par la normalisation
    feuille: str | None = None                    # V0.24 : feuille lue (XLSX) quand la question en nomme une

    def num(self):
        return [c for c in self.colonnes if self.types.get(c) in ("entier", "decimal")]

    def dates(self):
        return [c for c in self.colonnes if self.types.get(c) == "date"]

    def textes(self):
        return [c for c in self.colonnes if self.types.get(c) not in ("entier", "decimal", "date")]


def schema_de(path: str, roots, limits, feuille: str | None = None) -> Schema:
    """Schéma RÉEL du fichier, lu comme le lit l'outil (marqueurs de manquants, normalisation française des nombres et des
    dates, unités déclarées) : colonnes, types, valeurs distinctes des colonnes de texte."""
    from fygo.dataset import Clock, apply_missing, load, normalize_fr, parse_missing, types_of
    clock = Clock(limits.delai_s)
    t = load(path, roots, limits, feuille, clock)
    apply_missing(t, parse_missing(None))
    norm_meta = normalize_fr(t, clock)
    types = {c: v[0] for c, v in types_of(t).items()}
    vals: dict[str, list] = {}
    for j, c in enumerate(t.columns):
        if types.get(c) in ("entier", "decimal", "date"):
            continue
        seen: dict[str, None] = {}
        for r in t.rows:
            v = r[j].strip()
            if v:
                seen.setdefault(v)
                if len(seen) > MAX_VALEURS:
                    break
        if len(seen) <= MAX_VALEURS:
            vals[c] = list(seen)
    unites = {c: d.get("unite") for c, d in (norm_meta.get("colonnes") or {}).items() if d.get("unite")}
    return Schema(list(t.columns), types, vals, unites, feuille)


def feuille_citee(question: str) -> str | None:
    """V0.24 : « la feuille Effectifs », « feuille « Dépenses » » → nom de feuille (XLSX) ; absente du classeur → DataError
    explicite à la lecture (jamais de repli silencieux sur la première feuille)."""
    m = re.search(r"\bfeuille\s+(?:«\s*|\"|')?([\wÀ-ÿ][\wÀ-ÿ'’ -]{0,40}?)(?:\s*»|\"|')?(?=\s+(?:de|du|des|d'|dans)\b|[,;:?)]|\s*$)",
                  question or "", re.I)
    return m[1].strip() if m else None


# --- repérage des colonnes dans la question ----------------------------------------------------------------------------
def _formes(col: str) -> list[str]:
    """formes normalisées sous lesquelles une colonne peut être citée : nom exact, sans parenthèse, singulier/pluriel"""
    n = norm(col)
    out = {n, re.sub(r"\s*\(.*?\)\s*", " ", n).strip()}
    for x in list(out):
        out.add(x + "s")
        if x.endswith("s"):
            out.add(x[:-1])
        if x.endswith("e"):
            out.add(x + "es")
    return sorted((x for x in out if len(x) >= 3), key=len, reverse=True)


SYNONYMES = {"unites": "quantite", "unite": "quantite", "ca": "chiffre d'affaires", "duree": "duree", "kg": "poids",
             "tickets": "ticket", "commandes": "commande"}


def mentions(qn: str, cols: list[str]) -> list[tuple[int, str]]:
    """(position, colonne) des colonnes citées, la plus longue forme d'abord ; une même portion de texte ne sert qu'une fois"""
    taken = [False] * len(qn)
    found = []
    pairs = sorted(((f, c) for c in cols for f in _formes(c)), key=lambda p: -len(p[0]))
    for f, c in pairs:
        for m in re.finditer(_w(f), qn):
            if any(taken[m.start():m.end()]):
                continue
            for k in range(m.start(), m.end()):
                taken[k] = True
            found.append((m.start(), c))
    for syn, base in SYNONYMES.items():                    # « unités » → Quantité, « kg » → Poids (si la colonne existe)
        for m in re.finditer(_w(syn), qn):
            if any(taken[m.start():m.end()]):
                continue
            hit = [c for c in cols if norm(c).startswith(base)]
            if len(hit) == 1:
                found.append((m.start(), hit[0]))
    return sorted(found)


# --- dates ----------------------------------------------------------------------------------------------------------------
def _iso(s: str) -> str | None:
    m = re.fullmatch(r"(\d{1,2})/(\d{1,2})/(\d{4})", s)
    if m:
        try:
            return date(int(m[3]), int(m[2]), int(m[1])).isoformat()
        except ValueError:
            return None
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", s)
    return s if m else None


def _lendemain(iso: str) -> str:
    return (date.fromisoformat(iso) + timedelta(days=1)).isoformat()


def periodes(qn: str) -> tuple[list[tuple[str, str, str]], list[str]]:
    """[(sorte, opérateur, valeur)], explications — sorte : annee | trimestre | mois | date"""
    out, why, used = [], [], []
    for m in re.finditer(r"\b(?:entre le |du )(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2}) (?:et le |au )(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2})", qn):
        a, b = _iso(m[1]), _iso(m[2])
        if a and b:
            out += [("date", ">=", a), ("date", "<", _lendemain(b))]
            why.append(f"du {a} au {b} inclus")
            used.append(m.span())
    for m in re.finditer(r"\b(?:a partir du|depuis le|apres le|a compter du)\s+(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2})", qn):
        a = _iso(m[1])
        if a:
            op = ">" if "apres" in m.group(0) else ">="
            out.append(("date", op, a if op == ">=" else _lendemain(a)))
            if op == ">":
                out[-1] = ("date", ">=", _lendemain(a))
            why.append(f"date ≥ {out[-1][2]}")
            used.append(m.span())
    for m in re.finditer(r"\b(?:avant le|jusqu'au)\s+(\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2})", qn):
        a = _iso(m[1])
        if a:
            out.append(("date", "<", a if "avant" in m.group(0) else _lendemain(a)))
            why.append(f"date < {out[-1][2]}")
            used.append(m.span())

    def free(span):
        return not any(s <= span[0] < e for s, e in used)
    for m in re.finditer(r"\b(?:le|du|au|en date du|journee du) (\d{1,2}/\d{1,2}/\d{4}|\d{4}-\d{2}-\d{2})\b", qn):   # V0.24 : un jour
        a = _iso(m[1])
        if a and free(m.span(1)):
            out += [("date", ">=", a), ("date", "<", _lendemain(a))]
            why.append(f"le {a}")
            used.append(m.span())
    for m in re.finditer(r"\b(" + "|".join(ORD) + r") trimestre (?:de |de l'annee )?(\d{4})\b", qn):
        if free(m.span()):
            out.append(("trimestre", "=", f"{m[2]}-T{ORD[m[1]]}"))
            used.append(m.span())
    for m in re.finditer(r"\bt([1-4]) (\d{4})\b", qn):
        if free(m.span()):
            out.append(("trimestre", "=", f"{m[2]}-T{m[1]}"))
            used.append(m.span())
    for m in re.finditer(r"\b(" + "|".join(MOIS) + r") (\d{4})\b", qn):
        if free(m.span()):
            out.append(("mois", "=", f"{m[2]}-{MOIS.index(m[1]) + 1:02d}"))
            used.append(m.span())
    for m in re.finditer(r"\b(?:en|annee|de l'annee|pour l'annee|sur l'annee|durant|au cours de) (\d{4})\b", qn):
        if free(m.span()) and 1990 <= int(m[1]) <= 2100:
            out.append(("annee", "=", m[1]))
            used.append(m.span())
    return out, why


# --- filtres explicites : « Colonne = valeur », « Colonne ≥ 01/10/2025 », « Durée (min) > 300 » -------------------------------
OPS_TXT = {"≥": ">=", "≤": "<=", "≠": "!=", ">=": ">=", "<=": "<=", "!=": "!=", "=": "=", ">": ">", "<": "<"}


def explicites(q: str, sch: Schema) -> tuple[list[tuple[str, str, str]], list[str]]:
    out, inconnues = [], []
    for col in sorted(sch.colonnes, key=len, reverse=True):
        for m in re.finditer(r"(?<![\wÀ-ÿ])" + re.escape(col) + r"\s*(≥|≤|≠|>=|<=|!=|=|>|<)\s*([^),;?]+?)\s*(?=[),;?]|$| et | ou )", q, re.I):
            op, val = OPS_TXT[m[1]], m[2].strip().strip("«»\"' ")
            if sch.types.get(col) == "date":
                iso = _iso(val)
                if not iso:
                    continue
                val = iso
            out.append((col, op, val))
        q = re.sub(r"(?<![\wÀ-ÿ])" + re.escape(col) + r"\s*(≥|≤|≠|>=|<=|!=|=|>|<)", " ", q, flags=re.I)
    for m in re.finditer(r"\(\s*([\wÀ-ÿ][\wÀ-ÿ ()'’-]{0,40}?)\s*(?:=|≥|≤|>|<)", q):      # filtre explicite sur une colonne absente
        if m[1].strip() and not any(norm(m[1]) == norm(c) for c in sch.colonnes):
            inconnues.append(m[1].strip())
    return out, inconnues


# --- colonne calculée : « défini comme Quantité × Prix unitaire × (1 − Remise/100) » -------------------------------------
def formule(q: str, sch: Schema) -> tuple[str | None, str | None]:
    m = re.search(r"(?:d[ée]fini[es]* comme|étant d[ée]fini[es]* comme|calcul[ée]* comme|égal[e]? à|colonne calcul[ée]e\s+[\wÀ-ÿ]+\s*=)\s*(.+?)(?:,\s+(?=[a-zà-ÿ])|\?|$)", q, re.I)
    if not m:
        return None, None
    expr = m[1].strip().rstrip(".")
    expr = expr.replace("×", "*").replace("−", "-").replace("÷", "/").replace("–", "-")
    for col in sorted(sch.colonnes, key=len, reverse=True):
        if col in expr and not re.fullmatch(r"[A-Za-z_À-ÖØ-öø-ÿ][\wÀ-ÖØ-öø-ÿ]*", col):
            expr = re.sub(r"(?<![\[\wÀ-ÿ])" + re.escape(col) + r"(?![\]\wÀ-ÿ])", "[" + col + "]", expr)
    for col in sch.colonnes:                                     # « la remise manquante valant 0 »
        if re.search(_w(norm(col)) + r" manquante?s? (?:valant|comptant pour|vaut|= ?) ?(?:0|zero)", norm(q)):
            ref = "[" + col + "]" if not re.fullmatch(r"[A-Za-z_À-ÖØ-öø-ÿ][\wÀ-ÖØ-öø-ÿ]*", col) else col
            expr = re.sub(r"(?<![\[\wÀ-ÿ])" + re.escape(ref) + r"(?![\]\wÀ-ÿ])", f"defaut({ref}, 0)", expr)
    from fygo import dataexpr
    try:
        dataexpr.parse_calc(f"mesure = {expr}", sch.colonnes)
    except Exception as e:                                       # noqa: BLE001 — formule illisible : refus motivé
        return None, f"formule illisible « {expr} » : {str(e)[:160]}"
    return f"mesure = {expr}", None


# --- planification ----------------------------------------------------------------------------------------------------------
AGGS = [("ecart_type", r"\becart[- ]?types?\b|\bdeviation standard\b"), ("variance", r"\bvariances?\b"), ("mediane", r"\bmedian"), ("moyenne", r"\bmoyen"), ("somme", r"\b(?:total|totale|totaux|somme|cumul|cumule)"),
        ("max", r"\b(?:plus grand|plus grande|plus eleve|plus elevee|maximum|maximal|maximale|record)\b"),
        ("min", r"\b(?:plus petit|plus petite|plus faible|plus bas|plus basse|minimum|minimal|minimale)\b")]
CLASSEMENT = re.compile(r"\b(?:quel|quelle|quels|quelles|lequel|laquelle)\b(?: (?:sont|est))?(?: les?| la| l')?(?: (\d+|"
                        + "|".join(NOMBRES) + r"))? ([a-z][a-z' -]{1,40}?)\b(?: (?:a|ont|cumule|cumulent|compte|comptent|"
                        r"recoit|recu|realise|dont|qui|est|sont|presente)|,|\b)", re.I)
SUPERLATIF = re.compile(r"\b(?:le|la|les) (?:plus|moins)\b|\bplus (?:gros|grosse|grand|grande|eleve|elevee|fort|forte)\b|"
                        r"\b(?:meilleur|meilleure|premier|premiere)s?\b|\bplus de\b(?! \d)|\bmoins de\b(?! \d)|\bclassement\b|\btop\b")


NUMERIQUES = ("somme", "moyenne", "mediane", "ecart_type", "variance", "max", "min")
# V0.24 : statistiques non prises en charge → refus explicite (avant : repli silencieux sur une moyenne ou un total)
INCONNUES = re.compile(r"\b(?:harmoniques?|geometriques?|ponderee?s?|quadratiques?|glissantes?|mobiles?|quartiles?|centiles?|"
                       r"percentiles?|deciles?|kurtosis|aplatissement|asymetrie|correlations?|regressions?|inversee?s?|"
                       r"tendances?|previsions?|extrapol\w*|projections?)\b")
# V0.24 : valeurs de colonnes qui sont aussi des mots-outils du français (« Quel EST le prix… » ≠ région « Est »)
MOTS_OUTILS = {"est", "et", "ou", "a", "la", "le", "les", "de", "des", "du", "en", "sur", "par", "pour", "un", "une", "au",
               "aux", "ce", "ces", "son", "sa", "ses"}


def _cite_tel_quel(v: str, q: str) -> bool:
    """valeur écrite telle quelle (casse comprise), hors début de phrase et hors « Est-ce »"""
    for m in re.finditer(r"(?<![\wÀ-ÿ])" + re.escape(v) + r"(?![\wÀ-ÿ-])", q):
        avant = q[:m.start()].rstrip()
        if avant and not avant.endswith((".", "?", "!", ":")):
            return True
    return False


def _f(sch: Schema) -> dict:
    return {"feuille": sch.feuille} if sch.feuille else {}


def _num_mot(s: str | None, defaut: int) -> int:
    if not s:
        return defaut
    return int(s) if s.isdigit() else NOMBRES.get(s, defaut)


def plan(question: str, path: str, sch: Schema) -> Plan | Refus:
    q = question or ""
    qn = norm(q)
    if re.search(r"\b(?:jointure|joindre|joins|fusionne|croise)\b", qn) or len(set(FICHIER.findall(q))) > 1:
        return Refus("les outils de données lisent UN fichier à la fois : jointures et croisements de fichiers ne sont pas "
                     "pris en charge depuis le chat", "refus")
    if re.search(r"__import__|\bimport\s+os\b|\bos\.system\b|\bexec\(|\beval\(|\bopen\(|\bsubprocess\b", q):
        return Refus("la demande contient du code : les outils de données n'exécutent aucun code (opérations déclaratives "
                     "seulement)", "refus")
    for d in re.findall(r"(?<![\d/])(\d{1,2}/\d{1,2}/\d{4})(?![\d/])", q):    # V0.24 : date impossible → refus explicite
        if not _iso(d):
            return Refus(f"date invalide « {d} » : ce jour n'existe pas dans le calendrier", "refus")
    inconnu = INCONNUES.search(norm(q))
    if inconnu:
        return Refus(f"statistique « {inconnu[0]} » : calcul non pris en charge par les outils de données (disponibles : "
                     "total, moyenne, médiane, minimum, maximum, nombre, valeurs distinctes, écart-type, variance)", "refus")
    qn = norm(FICHIER.sub(" ", CHEMIN.sub(" ", q)))           # V0.24 : « commandes.csv » ne cite pas la colonne Commande
    why: list[str] = []
    filt, inconnues = explicites(q, sch)
    if inconnues:
        return Refus(f"colonne(s) absente(s) du fichier : {', '.join(inconnues)} (colonnes : {', '.join(sch.colonnes)})", "refus")
    m_col = re.search(r"\(colonne ([^)]+)\)|\bla colonne (?!calcul)([\wÀ-ÿ][\wÀ-ÿ-]{0,40}?(?: \([^)]{1,12}\))?)(?=[\s?,)]|$)", q, re.I)
    if m_col:
        nom = (m_col[1] or m_col[2]).strip()
        if not any(norm(nom) == norm(c) for c in sch.colonnes):
            return Refus(f"colonne « {nom} » absente du fichier (colonnes : {', '.join(sch.colonnes)})", "refus")
    expl_cols = {c for c, _, _ in filt}
    # texte privé des filtres explicites (leurs valeurs ne doivent pas être relues comme des mentions)
    q_sans = FICHIER.sub(" ", CHEMIN.sub(" ", q))
    for c, op, v in filt:
        q_sans = re.sub(re.escape(c) + r"\s*(?:≥|≤|≠|>=|<=|!=|=|>|<)\s*" + re.escape(str(v) if sch.types.get(c) != "date" else "")
                        + r"[^),;?]*", " ", q_sans, flags=re.I)
    qn_sans = norm(q_sans)
    form, err = formule(q, sch)
    if err:
        return Refus(err, "incomplet")
    qn_mes = qn_sans
    if form:                                                     # la définition de la formule ne compte pas comme mentions
        qn_mes = norm(re.sub(r"(?:d[ée]fini[es]* comme|étant d[ée]fini[es]* comme|calcul[ée]* comme|colonne calcul[ée]e\s+[\wÀ-ÿ]+\s*=)\s*.+?(?:,\s+(?=[a-zà-ÿ])|\?|$)",
                             " ", q_sans, flags=re.I))
    ment = mentions(qn_mes, sch.colonnes)

    # périodes → colonne de date (citée, sinon la seule)
    per, pwhy = periodes(qn_sans)
    calculs, filtres = [], []
    if per:
        dcols = [c for _, c in ment if c in sch.dates()] or sch.dates()
        dcols = list(dict.fromkeys(dcols))
        if len(dcols) != 1:
            return Refus("période demandée mais " + ("aucune colonne de date" if not dcols else
                                                     f"plusieurs colonnes de date ({', '.join(dcols)})"),
                         "precision" if dcols else "refus")
        dc = dcols[0]
        ref = f"[{dc}]"
        for sorte, op, v in per:
            if sorte == "date":
                filtres.append(f"{dc} {op} {v}")
            else:
                name = f"periode_{sorte}"
                if not any(x.startswith(name + " ") for x in calculs):
                    calculs.append(f"{name} = {sorte}({ref})")
                filtres.append(f"{name} {op} {v}")
        why += pwhy or [f"période sur {dc}"]
    for c, op, v in filt:
        filtres.append(f"{c} {op} {v}")
        why.append(f"filtre {c} {op} {v}")

    # valeurs de colonnes de texte citées (ex. « canal Web », « l'article Vis inox »)
    by_hint = None
    mcl = CLASSEMENT.search(qn_sans)
    if mcl and (SUPERLATIF.search(qn_sans) or mcl.group(1)):
        tete = mcl.group(2).strip()
        cands = [c for c in sch.textes() if any(re.match(_w(f), tete) for f in _formes(c))]
        if len(cands) == 1:
            by_hint = cands[0]
    valf = []
    for c, vals in sch.valeurs.items():
        if c in expl_cols or c == by_hint:
            continue
        for v in sorted(vals, key=len, reverse=True):
            nv = norm(v)
            if nv in MOTS_OUTILS and not _cite_tel_quel(v, q_sans):
                continue                              # V0.24 : « Quel est … » ne cite pas la région « Est »
            if len(nv) >= 2 and re.search(_w(nv), qn_sans):
                valf.append((c, v))
                qn_sans = re.sub(_w(nv), " ", qn_sans)
                break
    seen_vals: dict[str, list[str]] = {}
    for c, v in valf:
        seen_vals.setdefault(norm(v), []).append(c)
    for v, cs in seen_vals.items():
        if len(cs) > 1:
            return Refus(f"« {v} » existe dans plusieurs colonnes ({', '.join(cs)}) : préciser laquelle", "precision")
    for c, v in valf:
        filtres.append(f"{c} = {v}")
        why.append(f"filtre {c} = {v}")

    filtres = list(dict.fromkeys(filtres))
    brut = bool(re.search(r"doublons? (?:exacts? )?compris|y compris (?:les )?doublons|sans (?:retirer|enlever|supprimer) (?:les )?doublons|\bbrut", qn))
    common = {"dedoublonner": not brut}
    if sch.feuille:
        common["feuille"] = sch.feuille
    if calculs:
        common["calculs"] = list(calculs)

    # doublons exacts : « combien de lignes en doublon »
    if re.search(r"\bdoublons?\b", qn) and re.search(r"\bcombien\b|\bnombre\b", qn) and not brut:
        return Plan("data_profile", {"fichier": path, **({"filtres": filtres} if filtres else {}), **_f(sch)},
                    why + ["doublons exacts (profil du fichier brut)"], "doublons")
    # manquants : « combien de valeurs manquantes dans la colonne X »
    if re.search(r"\b(?:valeurs? manquantes?|cellules? vides?|manquants?)\b", qn) and re.search(r"\bcombien\b|\bnombre\b", qn) \
            and not re.search(r"(?:valant|comptant pour|vaut)", qn):
        cols = [c for _, c in ment]
        cols = list(dict.fromkeys(cols))
        if m_col:
            cols = [c for c in sch.colonnes if norm(c) == norm((m_col[1] or m_col[2]).strip())]
        if len(cols) == 1:
            return Plan("data_profile", {"fichier": path, **({"filtres": filtres} if filtres else {}), **_f(sch)},
                        why + [f"manquants de {cols[0]} (profil du fichier brut)"], "manquants:" + cols[0])
        return Refus("préciser la colonne dont il faut compter les valeurs manquantes (colonnes : " + ", ".join(sch.colonnes) + ")",
                     "precision")

    # mesure : formule, sinon colonne numérique citée (hors colonnes de filtres explicites)
    nums = [c for _, c in ment if c in sch.num() and c not in expl_cols]
    nums = list(dict.fromkeys(nums))
    if m_col and len(nums) > 1:                                  # V0.24 : « (colonne Prévu) » désigne la mesure
        nommee = [c for c in nums if norm(c) == norm((m_col[1] or m_col[2]).strip())]
        nums = nommee or nums
    zero = None
    for c in sch.num():
        if re.search(_w(norm(c)) + r"[a-z ]{0,20}? manquante?s? (?:valant|comptant pour|vaut) ?(?:0|zero)", qn) or \
                re.search(r"\b(?:une |la )?" + _w(norm(c)) + r" manquante? comptant pour (?:0|zero)", qn):
            zero = c
    mesure = None
    if form:
        mesure = form
        common.setdefault("calculs", []).append(form)
        why.append(f"colonne calculée {form}")
    elif zero:
        ref = f"[{zero}]" if not re.fullmatch(r"[A-Za-z_À-ÖØ-öø-ÿ][\wÀ-ÖØ-öø-ÿ]*", zero) else zero
        mesure = f"mesure = defaut({ref}, 0)"
        common.setdefault("calculs", []).append(mesure)
        why.append(f"{zero} manquante comptée pour 0")
    elif len(nums) == 1:
        mesure = nums[0]
    elif len(nums) > 1:
        return Refus(f"plusieurs mesures possibles ({', '.join(nums)}) : préciser laquelle", "precision")
    ag0 = next((name for name, pat in AGGS if re.search(pat, qn_sans)), None)
    if m_col and not mesure and ag0 in NUMERIQUES:
        nom = next(c for c in sch.colonnes if norm(c) == norm((m_col[1] or m_col[2]).strip()))
        if nom not in sch.num():
            return Refus(f"la colonne « {nom} » contient du texte (non numérique) : {ag0.replace('_', '-')} impossible", "refus")
    mname = mesure.split(" =")[0] if mesure and " = " in mesure else mesure

    # agrégat demandé
    ag = None
    for name, pat in AGGS:
        if re.search(pat, qn_sans):
            ag = name
            break
    if by_hint and ag in ("max", "min"):
        ag = None                     # classement : « la plus grande quantité » ordonne les groupes, l'agrégat est le total
    m_dist = re.search(r"\bcombien d['e] ?([a-z][a-z -]{1,30}?) (?:differents|differentes|distincts|distinctes)\b", qn)
    if m_dist:
        cols = [c for c in sch.colonnes if any(re.fullmatch(_w(f) + r".*", m_dist[1].strip()) or norm(m_dist[1].strip()).startswith(f)
                                                 for f in _formes(c))]
        if len(cols) != 1:
            return Refus(f"colonne introuvable pour « {m_dist[1]} distincts »", "incomplet")
        return Plan("data_query", {"fichier": path, "operation": "groupby", "agg": [f"distincts:{cols[0]}"],
                                   **({"filtres": filtres} if filtres else {}), **common},
                    why + [f"nombre de valeurs distinctes de {cols[0]}"], "scalaire")
    compte = bool(re.search(r"\b(?:combien de|combien d'|nombre de|nombre d')\b", qn_sans)) and not mesure and not re.search(
        r"\bcombien d['e] ?(?:unites|quantite|kg|kilos)", qn_sans)
    if re.search(r"\b(?:le plus|le moins) de (?!\d)", qn_sans) and not mesure:
        compte = True

    # lister des lignes : « liste les 3 interventions les plus coûteuses »
    m_l = re.search(r"\b(?:liste|affiche|montre|donne|cite)[- ]?(?:moi)? (?:les )?(\d+|" + "|".join(NOMBRES) + r") ", qn_sans)
    if m_l and not by_hint and not any(re.match(_w(f), qn_sans[m_l.end():]) for c in sch.num() for f in _formes(c)):
        n = _num_mot(m_l[1], 5)
        if not mesure:
            adj = {"couteuse": "Coût", "cher": "Prix", "longue": "Durée", "lourde": "Poids", "grosse": "Montant"}
            for k, base in adj.items():
                if k in qn_sans:
                    hit = [c for c in sch.num() if norm(c).startswith(norm(base))]
                    if len(hit) == 1:
                        mesure = mname = hit[0]
        if not mesure:
            return Refus("préciser la colonne de tri des lignes demandées", "incomplet")
        ordre = "asc" if re.search(r"\b(?:moins|plus faibles?|plus petites?|plus basses?|plus courtes?)\b", qn_sans) else "desc"
        ident = next((c for c in sch.textes() if c not in sch.valeurs), sch.colonnes[0])
        cols = list(dict.fromkeys([ident, mname]))
        args = {"fichier": path, "operation": "lignes", "colonnes": cols, "tri": [f"{mname}:{ordre}"], "top": n,
                **({"filtres": filtres} if filtres else {}), **common}
        return Plan("data_query", args, why + [f"{n} lignes, tri {mname} {ordre}"], "lignes")

    if compte:
        ag, agg_spec = "compte", "compte"
    else:
        if not ag:                                # V0.24 : jamais de total implicite, sauf « combien de <quantité> »
            ag = "somme" if mesure and (form or re.search(r"\bcombien\b|\bquelle quantite\b|\bquel volume\b|\bchiffre d'affaires\b",
                                                          qn_sans)) else None
        if not ag:
            return Refus("calcul demandé introuvable : préciser le calcul (total, moyenne, médiane, maximum, minimum, nombre…)"
                         + (f" de {mname}" if mesure else " et la colonne (" + ", ".join(sch.num()) + ")"), "precision")
        if not mesure:
            return Refus("mesure introuvable : préciser la colonne à " + {"somme": "additionner", "moyenne": "moyenner"}.get(ag, "calculer")
                         + " (colonnes numériques : " + ", ".join(sch.num()) + ")", "precision")
        agg_spec = f"{ag}:{mname}"
    label = "compte(*)" if agg_spec == "compte" else f"{ag}({mname})"
    args = {"fichier": path, "operation": "groupby", "agg": [agg_spec], **({"filtres": filtres} if filtres else {}), **common}

    # regroupement : « par région », ou classement « quel entrepôt … le plus »
    by = by_hint
    if not by:
        m_par = re.search(r"\bpar ([a-z][a-z' -]{1,30}?)(?:\b|$)", qn_sans)
        if m_par:
            cands = [c for c in sch.textes() + sch.dates() if any(re.match(_w(f), m_par[1]) for f in _formes(c))]
            if len(cands) == 1 and not re.match(r"(?:mouvement|intervention|ticket|commande|ligne)s?\b", m_par[1]) or \
                    (len(cands) == 1 and cands[0] in sch.valeurs):
                by = cands[0]
    if by:
        if by in sch.dates():
            return Refus("regroupement par date : préciser mois, trimestre ou année", "incomplet")
        top = _num_mot(mcl.group(1) if mcl else None, 1) if (by_hint and mcl) else None
        ordre = "asc" if re.search(r"\b(?:le moins|la moins|les moins|plus faible|plus petit|plus petite|plus bas|plus basse)\b", qn_sans) else "desc"
        args.update(by=[by], tri=[f"{label}:{ordre}"])
        if top:
            args["top"] = top
        return Plan("data_query", args, why + [f"{label} par {by}, tri {ordre}" + (f", {top} premier(s)" if top else "")],
                    "classement" if top else "groupes")
    if ag in ("max", "min") and not mesure:
        return Refus("mesure introuvable pour le maximum / minimum", "incomplet")
    return Plan("data_query", args, why + [label], "scalaire")


# --- V0.24 : demandes multiples (comparaisons, plusieurs valeurs) -----------------------------------------------------------
MAX_PARTIES = 5
_CLAUSE = re.compile(r"\s*(?:,\s*et|;\s*et| et)\s+(?=(?:combien|quel|quelle|quels|quelles|donne|indique)\b)", re.I)
_CALCUL = re.compile(r"\b(?:combien|nombre d|total|totale|somme|moyen\w*|median\w*|ecart|variance|maxim\w*|minim\w*|manquant\w*)")
_RENVOI = re.compile(r"\b(?:cette|cet|ce|ces|celle|celui|celles|ceux|cela|ça|le même|la même)\b", re.I)
_PER = re.compile(r"\b(?:(?:" + "|".join(MOIS) + r") \d{4}|(?:" + "|".join(ORD) + r") trimestre (?:de )?\d{4}|t[1-4] \d{4})\b")


def _retire(q: str, frag: str) -> str:
    """retire un fragment de la question (et la conjonction qui le relie), insensible à la casse et aux accents"""
    qn, fn = norm(q), norm(frag)
    i = qn.find(fn)
    if i < 0 or len(qn) != len(q):
        return q.replace(frag, " ")
    return q[:i] + " " + q[i + len(fn):]


def decoupe(question: str, sch: Schema) -> list[tuple[str, str]]:
    """[(libellé, sous-question)] si la demande porte sur plusieurs valeurs, sinon [] ; chaque sous-question est planifiée
    séparément et TOUTES doivent aboutir (sinon refus : jamais de réponse partielle présentée comme complète)."""
    q = question
    parts = [x for x in _CLAUSE.split(q) if x.strip()]
    if len(parts) > 1 and all(len(x.split()) >= 4 and not _RENVOI.search(x) and _CALCUL.search(norm(x)) for x in parts[1:]):
        # « combien de lignes …, et combien de valeurs manquantes … » : chaque partie porte son propre calcul
        f = FICHIER.findall(q)
        out = []
        for i, x in enumerate(parts):
            x = x if FICHIER.search(x) or not f else x + " (" + f[0] + ")"
            out += decoupe(x, sch) or [(f"partie {i + 1}", x)]
        return out[:MAX_PARTIES + 1]
    qs = FICHIER.sub(" ", q)
    for c, vals in sch.valeurs.items():                        # plusieurs valeurs d'une même colonne : « régions Nord et Sud »
        if re.search(re.escape(c) + r"\s*(?:=|≥|≤|>|<)", q):
            continue
        cites = [v for v in sorted(vals, key=len, reverse=True)
                 if (norm(v) not in MOTS_OUTILS or _cite_tel_quel(v, qs)) and len(norm(v)) >= 2 and re.search(_w(norm(v)), norm(qs))]
        cites = [v for v in cites if not any(v != w and re.search(_w(norm(v)), norm(w)) for w in cites)]
        if len(cites) > 1:
            out = []
            for v in cites:
                sq = q
                for w in cites:
                    if w != v:
                        sq = _retire(sq, w)
                out.append((f"{c} = {v}", sq))
            return out[:MAX_PARTIES + 1]
    pers = [m[0] for m in _PER.finditer(norm(q))]
    if len(set(pers)) > 1:                                     # « janvier 2025 … février 2025 »
        out = []
        for v in dict.fromkeys(pers):
            sq = q
            for w in pers:
                if w != v:
                    sq = _retire(sq, w)
            out.append((v, sq))
        return out[:MAX_PARTIES + 1]
    qn = norm(qs)
    aggs = [(name, [m.span() for m in re.finditer(pat, qn)]) for name, pat in AGGS]
    aggs = [(n, s) for n, s in aggs if s]
    if len(aggs) > 1 and not (CLASSEMENT.search(qn) and SUPERLATIF.search(qn)):   # « le total et la moyenne », « min et max »
        out = []
        for name, _ in aggs:
            sq = qn
            for other, spans in aggs:
                if other != name:
                    for a, b in sorted(spans, reverse=True):
                        sq = sq[:a] + " " * (b - a) + sq[b:]
            out.append((name.replace("_", "-"), question if False else _rebuild(question, qn, sq)))
        return out[:MAX_PARTIES + 1]
    return []


def _rebuild(q: str, qn: str, sqn: str) -> str:
    """réapplique sur la question d'origine les effacements faits sur sa forme normalisée (même longueur si possible)"""
    if len(qn) == len(FICHIER.sub(" ", q)):
        base = FICHIER.sub(" ", q)
        out = "".join(" " if s == " " and b != " " and n != " " else b for b, n, s in zip(base, qn, sqn))
        return out + " (" + FICHIER.findall(q)[0] + ")" if FICHIER.findall(q) else out
    return sqn


def traiter(q: str, path: str, sch: Schema, run, repli=None) -> tuple[str, str, list]:
    """Traitement complet d'une demande de données, SANS chiffre du modèle : (texte, comment, actions).
    `run(outil, args) -> (sortie, verdict)` exécute l'outil (droits, Guardian, journal) ; `repli(q) -> Plan | Refus` est le
    schéma contraint (stratégie mixte) — jamais utilisé pour une demande à préciser (`precision`)."""
    parts = decoupe(q, sch)
    if len(parts) > MAX_PARTIES:
        return (f"Je ne peux pas calculer cela de façon fiable : plus de {MAX_PARTIES} valeurs demandées à la fois. Aucun chiffre "
                "n'est donné ; posez la question en plusieurs fois.", "deterministe", [])
    how = "deterministe"
    plans = []
    for lab, sq in (parts or [("", q)]):
        pl = plan(sq, path, sch)
        if isinstance(pl, Refus) and pl.sorte == "incomplet" and repli is not None and not parts:
            how = "schema"
            pl = repli(sq)
        if isinstance(pl, Refus):
            if pl.sorte == "precision":
                return (f"Votre demande est ambiguë : {pl.motif}. Aucun chiffre n'est donné ; pouvez-vous préciser ?", how, [])
            return (f"Je ne peux pas calculer cela de façon fiable : {pl.motif}"
                    + (f" (partie « {lab} »)" if parts else "") + ". Aucun chiffre n'est donné ; reformulez en nommant la "
                    "colonne, le calcul (total, moyenne…) et les conditions.", how, [])
        plans.append((lab, pl))
    actions, textes, scal = [], [], []
    for lab, pl in plans:
        out, verdict = run(pl.outil, pl.args)
        actions.append((pl.outil, pl.args, verdict))
        try:
            unit = None
            if pl.args.get("agg") and ":" in pl.args["agg"][0]:
                unit = sch.unites.get(pl.args["agg"][0].split(":", 1)[1])
            tx = compose(pl, out, unit if unit in ("kg", "€") else None)
        except ValueError:
            return ("L'outil n'a pas rendu de résultat exploitable" + (f" pour « {lab} »" if lab else "") + " : " + out[:300]
                    + " Aucun chiffre n'est donné.", how, actions)
        textes.append((f"**{lab}** — " if lab else "") + tx)
        try:
            rows = (json.loads(out).get("resultat") or {}).get("lignes") or []
            scal.append((lab, rows[0][-1]) if pl.forme == "scalaire" and len(rows) == 1 and isinstance(rows[0][-1], (int, float)) else None)
        except (ValueError, AttributeError, IndexError):
            scal.append(None)
    texte = "\n\n".join(textes)
    if parts and len(scal) > 1 and all(scal) and any("=" in lab or re.search(r"\d{4}", lab) for lab, _ in plans):
        tri = sorted(scal, key=lambda x: -x[1])
        if tri[0][1] == tri[1][1]:
            texte += f"\n\n**Comparaison** (calculée par FYGO) : égalité entre {tri[0][0]} et {tri[1][0]}."
        else:
            texte += "\n\n**Comparaison** (calculée par FYGO) : " + " > ".join(f"{lab} ({fr(v)})" for lab, v in tri) + "."
    return texte, how, actions


def repondre_hors_modele(q: str, path: str, roots, limits, run) -> str:
    """Banc de développement hors modèle (stratégie deterministe) : même chemin que l'adaptateur."""
    sch = schema_de(path, roots, limits, feuille_citee(q))
    return traiter(q, path, sch, lambda o, a: (run(o, a), "ok"))[0]


# --- réponse composée à partir du résultat (aucun chiffre du modèle) -------------------------------------------------------
def fr(x) -> str:
    if isinstance(x, bool) or x is None:
        return str(x)
    if isinstance(x, int) or (isinstance(x, float) and x.is_integer() and abs(x) < 1e15):
        return f"{int(x):,}".replace(",", " ")
    s = f"{x:,.2f}".replace(",", " ").replace(".", ",")
    return s


def compose(p: Plan, out: str, unite: str | None = None) -> str:
    """Réponse en français à partir du JSON rendu par l'outil. Lève ValueError si le résultat n'est pas lisible."""
    if out.startswith(("REFUSÉ", "ERREUR")):
        raise ValueError(out)
    d = json.loads(out)
    src = d.get("fichier") or d.get("provenance", {}).get("fichier") or p.args.get("fichier", "")
    src = str(src).rsplit("/", 1)[-1]
    sha = (d.get("sha256") or d.get("provenance", {}).get("sha256") or "")[:12]
    res = d.get("resultat") or {}
    u = f" {unite}" if unite else ""
    head = f"D'après **{src}**" + (f" (SHA-256 {sha}…)" if sha else "")
    cond = [x for x in p.explication if not x.startswith(("somme(", "moyenne(", "mediane(", "max(", "min(", "compte(",
                                                           "ecart_type(", "variance(", "distincts("))]
    tail = ("\n\nCalcul FYGO déterministe (outil " + p.outil + ") : " + " ; ".join(cond) if cond else
            "\n\nCalcul FYGO déterministe (outil " + p.outil + ")") + \
        ("" if p.forme.startswith(("manquants", "doublons")) else " ; doublons exacts retirés") + ". Aucun chiffre n'a été écrit par le modèle."
    if p.forme == "doublons":
        n = (d.get("anomalies") or {}).get("doublons_lignes_en_trop")
        if n is None:
            raise ValueError("doublons absents du profil")
        return f"{head}, le fichier contient **{fr(n)}** ligne(s) en double exact (lignes en trop)." + tail
    if p.forme.startswith("manquants:"):
        col = p.forme.split(":", 1)[1]
        cols = res.get("colonnes") or d.get("colonnes") or []
        c = next((x for x in cols if x.get("nom") == col), None)
        if c is None:
            raise ValueError("colonne absente du profil")
        return f"{head}, la colonne **{col}** contient **{fr(c['manquants'])}** valeur(s) manquante(s) (fichier brut)." + tail
    cols, rows = res.get("colonnes") or [], res.get("lignes") or []
    if not rows:
        return f"{head}, aucun enregistrement ne correspond aux conditions demandées : pas de résultat." + tail
    if p.forme == "scalaire":
        v = rows[0][-1]
        return f"{head}, {cols[-1]} = **{fr(v)}{u}**." + tail
    if p.forme == "lignes":
        lines = [" | ".join(str(c) for c in cols), " | ".join("---" for _ in cols)]
        lines += [" | ".join(fr(x) if isinstance(x, (int, float)) else str(x) for x in r) for r in rows]
        return f"{head} :\n\n" + "\n".join(lines) + tail
    if p.forme == "classement" and len(rows) == 1:
        k, v = rows[0][0], rows[0][-1]
        return f"{head}, **{k}** arrive en tête : {cols[-1]} = **{fr(v)}{u}**." + tail
    lines = [" | ".join(str(c) for c in cols), " | ".join("---" for _ in cols)]
    lines += [" | ".join(fr(x) if isinstance(x, (int, float)) else str(x) for x in r) for r in rows[:20]]
    more = f"\n\n({len(rows)} groupes ; 20 premiers affichés)" if len(rows) > 20 else ""
    return f"{head} :\n\n" + "\n".join(lines) + more + tail


# --- garde des nombres : chaque nombre d'une réponse doit venir des résultats d'outils ou de la question ----------------------
NUM = re.compile(r"(?<![\w.,])-?\d{1,3}(?:[   ]\d{3})+(?:[.,]\d+)?|-?\d+(?:[.,]\d+)?")


def nombres(text: str) -> list[float]:
    text = re.sub(r"(?i)SHA\W?(?:256|1)\b|`[^`]*`|(?:~|\.{1,2})?/[\w./~-]+|https?://\S+|\b\d{4}-\d{2}-\d{2}(?:[ T]\d{2}:\d{2}(?::\d{2})?)?\b|\b\d{1,2}/\d{1,2}/\d{4}\b|\b\d{4}-T[1-4]\b|"
                  r"\b\d{4}-\d{2}\b|\b\d{1,2}:\d{2}(?::\d{2})?\b|gpt-oss-\d+b|qwen[\w.-]*|\bP[1-3]\b|ISO 8601|UTF-8|SHA-256", " ", text)
    text = re.sub(r"\[C\d+\]|\b[0-9a-f]{12,64}\b|[\w.-]+\.(?:csv|tsv|xlsx|json|jsonl|html|md|svg|pdf)\b", " ", text)
    text = re.sub(r"\bINT-\d+|\bCMD-\d{4}-\d+|\bT\d{7}\b", " ", text)
    out = []
    for m in NUM.finditer(text):
        t = re.sub(r"[   ]", "", m.group(0))
        t = t.replace(",", ".") if t.count(",") == 1 and "." not in t else t.replace(",", "")
        try:
            out.append(float(t))
        except ValueError:
            pass
    return out


def _valeurs_json(obj, acc: list):
    if isinstance(obj, bool):
        return
    if isinstance(obj, (int, float)):
        acc.append(float(obj))
    elif isinstance(obj, str):
        acc += nombres(obj)
    elif isinstance(obj, dict):
        for v in obj.values():
            _valeurs_json(v, acc)
    elif isinstance(obj, list):
        for v in obj:
            _valeurs_json(v, acc)


def inventes(reponse: str, sorties: list[str], question: str) -> list[float]:
    """Nombres de la réponse absents des sorties d'outils et de la question (à l'arrondi près) ; petits entiers tolérés."""
    ok: list[float] = nombres(question)
    for s in sorties:
        try:
            _valeurs_json(json.loads(s), ok)
        except ValueError:
            ok += nombres(s)
    bad = []
    body = reponse.split("\n\n---\n")[0]                     # corps de la réponse : sans sources, actions ni pied
    body = "\n".join(l for l in body.splitlines() if not l.lstrip().startswith("_⚙"))    # lignes d'action (arguments)
    if body.lstrip().startswith("Je ne peux pas calculer cela de façon fiable"):          # refus composé par FYGO
        return []
    for n in nombres(body):
        if float(n).is_integer() and 1990 <= n <= 2100:             # années (dates de la question ou des résultats)
            continue
        if float(n).is_integer() and 0 <= n <= 12:
            continue
        if any(abs(n - v) <= 0.006 or float(n).is_integer() and abs(n - v) <= 0.5 or abs(n - v) <= 0.051
               for v in ok):
            continue
        if any(v and abs(n - v * 100) <= 0.06 for v in ok):    # part exprimée en %
            continue
        bad.append(n)
    return bad


# --- validation et correction d'arguments écrits par un modèle --------------------------------------------------------------
def valider(tool: str, args: dict, question: str, sch: Schema, path: str) -> tuple[dict, list[str]]:
    """Corrige ce qui est vérifiable contre le schéma : nom de fichier résolu, noms de colonnes (casse, accents, crochets),
    mesure « * » ou inconnue, filtres demandés par la question mais absents, dédoublonnage par défaut. Rend (arguments, notes)."""
    a, notes = dict(args), []
    a["fichier"] = path
    byn = {norm(c): c for c in sch.colonnes}

    def fixcol(x: str) -> str:
        x = str(x).strip().strip("[]`\"'")
        return byn.get(norm(x), x)
    if tool in ("data_query", "data_analyse"):
        ref = plan(question, path, sch)
        if isinstance(ref, Plan):
            want = ref.args.get("filtres", [])
            have = [str(f) for f in (a.get("filtres") or [])]
            for f in want:
                col = f.split(" ", 1)[0] if not f.startswith(tuple(sch.colonnes)) else next(c for c in sorted(sch.colonnes, key=len, reverse=True) if f.startswith(c))
                if not any(h.startswith(col) or norm(h).startswith(norm(col)) for h in have) and not f.startswith("periode_"):
                    have.append(f)
                    notes.append(f"filtre ajouté : {f}")
            for f in want:
                if f.startswith("periode_") and not any(h.startswith("periode_") for h in have):
                    have.append(f)
                    a["calculs"] = list(dict.fromkeys(list(a.get("calculs") or []) + [c for c in ref.args.get("calculs", []) if c.startswith("periode_")]))
                    notes.append(f"période ajoutée : {f}")
            a["filtres"] = have
            for c in ref.args.get("calculs", []):
                if c.startswith("mesure = ") and not any(str(x).startswith("mesure") for x in a.get("calculs") or []):
                    if tool == "data_query":
                        a["calculs"] = list(a.get("calculs") or []) + [c]
                    notes.append(f"colonne calculée imposée : {c}")
                    if tool == "data_analyse":
                        a["mesure"] = c
        if tool == "data_analyse":
            m = str(a.get("mesure") or "")
            if m in ("", "*") or ("=" not in m and fixcol(m) not in sch.colonnes):
                if isinstance(ref, Plan) and ref.args.get("agg"):
                    spec = ref.args["agg"][0]
                    col = spec.split(":", 1)[1] if ":" in spec else None
                    if col and col in sch.colonnes:
                        a["mesure"] = col
                        notes.append(f"mesure corrigée : {col}")
            elif "=" not in m:
                a["mesure"] = fixcol(m)
            a["dimensions"] = [fixcol(x) for x in (a.get("dimensions") or [])]
            if a.get("periode"):
                a["periode"] = fixcol(a["periode"])
        else:
            for k in ("by", "colonnes"):
                if a.get(k):
                    a[k] = [fixcol(x) for x in (a[k] if isinstance(a[k], list) else [a[k]])]
            a.setdefault("dedoublonner", True)
            if a.get("agg"):
                fixed = []
                for s in (a["agg"] if isinstance(a["agg"], list) else [a["agg"]]):
                    f, _, c = str(s).partition(":")
                    if c in ("*", "") and f != "compte" and isinstance(ref, Plan) and ref.args.get("agg"):
                        fixed.append(ref.args["agg"][0])
                        notes.append(f"agrégat corrigé : {ref.args['agg'][0]}")
                    else:
                        fixed.append(f + (":" + (c if c.startswith("mesure") else fixcol(c)) if c else ""))
                a["agg"] = fixed
    return a, notes


# --- schéma JSON contraint (stratégie « schema ») -------------------------------------------------------------------------
def schema_json(sch: Schema) -> dict:
    cols = sch.colonnes
    return {"type": "object", "additionalProperties": False,
            "required": ["operation", "agregat", "mesure", "filtres", "regroupement", "ordre", "top"],
            "properties": {
                "operation": {"enum": ["agregat", "lignes", "manquants", "impossible"]},
                "agregat": {"enum": ["somme", "moyenne", "mediane", "max", "min", "compte", "distincts"]},
                "mesure": {"enum": cols + ["(formule)", "(aucune)"]},
                "formule": {"type": "string", "maxLength": 200},
                "filtres": {"type": "array", "maxItems": 6, "items": {
                    "type": "object", "additionalProperties": False, "required": ["colonne", "operateur", "valeur"],
                    "properties": {"colonne": {"enum": cols}, "operateur": {"enum": ["=", "!=", ">", ">=", "<", "<="]},
                                   "valeur": {"type": "string", "maxLength": 80}}}},
                "periode": {"type": "object", "additionalProperties": False, "properties": {
                    "colonne": {"enum": sch.dates() or ["(aucune)"]}, "sorte": {"enum": ["annee", "trimestre", "mois"]},
                    "valeur": {"type": "string", "maxLength": 10}}},
                "regroupement": {"enum": ["(aucun)"] + [c for c in sch.textes() if c in sch.valeurs]},
                "ordre": {"enum": ["desc", "asc"]},
                "top": {"type": "integer", "minimum": 0, "maximum": 50},
                "motif": {"type": "string", "maxLength": 200}}}


def consigne_schema(sch: Schema, fichier: str) -> str:
    vals = "; ".join(f"{c} ∈ {{{', '.join(v[:12])}{'…' if len(v) > 12 else ''}}}" for c, v in sch.valeurs.items() if len(v) <= 40)
    return ("Traduis la demande en une opération sur le fichier « " + fichier + " ». Réponds UNIQUEMENT par l'objet JSON demandé. "
            f"Colonnes et types : {', '.join(f'{c} ({sch.types.get(c)})' for c in sch.colonnes)}. Valeurs possibles : {vals}. "
            "Règles : chaque condition de la demande devient un filtre (valeur exacte du fichier) ; année / trimestre (AAAA-T1) / "
            "mois (AAAA-MM) vont dans « periode » ; dates de filtre au format AAAA-MM-JJ ; « formule » (si mesure = « (formule) ») "
            "s'écrit avec les noms de colonnes entre crochets, opérateurs + - * / et defaut([X], 0) pour une valeur manquante "
            "valant 0 ; regroupement = « (aucun) » et top = 0 SAUF si l'on demande quel groupe arrive en tête (« quel X … le plus / le moins » → regroupement X, ordre, top) ou un total « par X » ; « liste les N … » → operation lignes ; "
            "si la demande est impossible avec ce fichier → operation impossible et motif.")


def depuis_schema(obj: dict, path: str, sch: Schema) -> Plan | Refus:
    """Objet JSON (contraint par schema_json) → Plan validé ; rien n'est accepté hors du schéma du fichier."""
    op = obj.get("operation")
    if op == "impossible":
        return Refus(str(obj.get("motif") or "demande impossible avec ce fichier")[:200], "refus")
    filtres, calculs, why = [], [], []
    for f in obj.get("filtres") or []:
        c, o, v = f.get("colonne"), f.get("operateur"), str(f.get("valeur", "")).strip()
        if c not in sch.colonnes or o not in ("=", "!=", ">", ">=", "<", "<="):
            continue
        if sch.types.get(c) == "date":
            v = _iso(v) or v
        elif c in sch.valeurs and v not in sch.valeurs[c]:
            near = [x for x in sch.valeurs[c] if norm(x) == norm(v)]
            if not near:
                return Refus(f"valeur « {v} » absente de la colonne {c}", "incomplet")
            v = near[0]
        filtres.append(f"{c} {o} {v}")
        why.append(f"filtre {c} {o} {v}")
    per = obj.get("periode") or {}
    if per.get("colonne") in sch.dates() and per.get("sorte") in ("annee", "trimestre", "mois") and per.get("valeur"):
        name = f"periode_{per['sorte']}"
        calculs.append(f"{name} = {per['sorte']}([{per['colonne']}])")
        filtres.append(f"{name} = {per['valeur']}")
        why.append(f"période {per['sorte']} = {per['valeur']}")
    common = {"dedoublonner": True}
    mes = obj.get("mesure")
    if mes == "(formule)":
        from fygo import dataexpr
        expr = str(obj.get("formule") or "")
        try:
            dataexpr.parse_calc(f"mesure = {expr}", sch.colonnes)
        except Exception as e:                                  # noqa: BLE001
            return Refus(f"formule refusée : {str(e)[:160]}", "incomplet")
        calculs.append(f"mesure = {expr}")
        mes = "mesure"
    if calculs:
        common["calculs"] = calculs
    if op == "manquants":
        if mes not in sch.colonnes:
            return Refus("colonne des manquants absente", "incomplet")
        return Plan("data_profile", {"fichier": path}, why + [f"manquants de {mes}"], "manquants:" + mes)
    ag = obj.get("agregat")
    if op == "lignes":
        if mes not in sch.num() and mes != "mesure":
            return Refus("colonne de tri des lignes absente", "incomplet")
        ident = next((c for c in sch.textes() if c not in sch.valeurs), sch.colonnes[0])
        return Plan("data_query", {"fichier": path, "operation": "lignes", "colonnes": list(dict.fromkeys([ident, mes])),
                                   "tri": [f"{mes}:{obj.get('ordre') or 'desc'}"], "top": int(obj.get("top") or 5),
                                   **({"filtres": filtres} if filtres else {}), **common}, why, "lignes")
    if ag == "distincts":
        if mes not in sch.colonnes:
            return Refus("colonne des valeurs distinctes absente", "incomplet")
        spec, label = f"distincts:{mes}", f"distincts({mes})"
    elif ag == "compte":
        spec, label = "compte", "compte(*)"
    else:
        if mes not in sch.num() and mes != "mesure":
            return Refus("mesure numérique absente", "incomplet")
        spec, label = f"{ag}:{mes}", f"{ag}({mes})"
    args = {"fichier": path, "operation": "groupby", "agg": [spec], **({"filtres": filtres} if filtres else {}), **common}
    by = obj.get("regroupement")
    if by in sch.textes() and by in sch.valeurs:
        args.update(by=[by], tri=[f"{label}:{obj.get('ordre') or 'desc'}"])
        if obj.get("top"):
            args["top"] = int(obj["top"])
        return Plan("data_query", args, why + [f"{label} par {by}"], "classement" if obj.get("top") else "groupes")
    return Plan("data_query", args, why + [label], "scalaire")
