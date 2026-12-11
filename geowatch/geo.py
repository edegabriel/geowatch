"""Détection géographique (pays du monde, grandes régions et organisations internationales)."""

from __future__ import annotations

from dataclasses import dataclass
import re
from typing import Iterable


@dataclass(frozen=True, slots=True)
class GeoMatchResult:
    countries: list[str]
    regions: list[str]
    organizations: list[str]


# Régions géographiques principales pour structurer les digests
REGIONS_ORDER = (
    "Europe",
    "Amériques",
    "Moyen-Orient & Afrique du Nord",
    "Afrique subsaharienne",
    "Asie-Pacifique",
    "Institutions internationales",
)

# Pays du monde -> (région, [variantes insensibles à la casse FR/EN + capitales], [sigles sensibles à la casse])
_COUNTRY_ENTRIES: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = [
    # --- EUROPE ---
    ("France", "Europe", ("france", "french", "français", "française", "paris", "élysée", "elysee"), ()),
    ("Allemagne", "Europe", ("allemagne", "germany", "german", "allemand", "allemande", "berlin", "bundestag"), ()),
    ("Royaume-Uni", "Europe", ("royaume-uni", "united kingdom", "britain", "british", "britannique", "londres", "london", "downing street", "england", "angleterre"), ("UK", "U.K.")),
    ("Italie", "Europe", ("italie", "italy", "italian", "italien", "italienne", "rome"), ()),
    ("Espagne", "Europe", ("espagne", "spain", "spanish", "espagnol", "espagnole", "madrid"), ()),
    ("Portugal", "Europe", ("portugal", "portuguese", "portugais", "lisbonne", "lisbon"), ()),
    ("Belgique", "Europe", ("belgique", "belgium", "belgian", "belge", "bruxelles", "brussels"), ()),
    ("Pays-Bas", "Europe", ("pays-bas", "netherlands", "dutch", "néerlandais", "amsterdam", "la haye", "the hague"), ()),
    ("Suisse", "Europe", ("suisse", "switzerland", "swiss", "berne", "genève", "geneva", "zurich"), ()),
    ("Autriche", "Europe", ("autriche", "austria", "austrian", "autrichien", "vienne", "vienna"), ()),
    ("Pologne", "Europe", ("pologne", "poland", "polish", "polonais", "varsovie", "warsaw"), ()),
    ("Ukraine", "Europe", ("ukraine", "ukrainian", "ukrainien", "ukrainienne", "kyiv", "kiev", "kharkiv", "odessa", "donbass", "crimea", "crimée"), ()),
    ("Russie", "Europe", ("russie", "russia", "russian", "russe", "moscou", "moscow", "kremlin"), ()),
    ("Biélorussie", "Europe", ("biélorussie", "belarus", "belarusian", "biélorusse", "minsk"), ()),
    ("Moldavie", "Europe", ("moldavie", "moldova", "moldovan", "chisinau"), ()),
    ("Roumanie", "Europe", ("roumanie", "romania", "romanian", "roumain", "bucarest", "bucharest"), ()),
    ("Bulgarie", "Europe", ("bulgarie", "bulgaria", "bulgarian", "sofia"), ()),
    ("Grèce", "Europe", ("grèce", "grece", "greece", "greek", "grec", "athènes", "athens"), ()),
    ("Hongrie", "Europe", ("hongrie", "hungary", "hungarian", "hongrois", "budapest"), ()),
    ("Tchéquie", "Europe", ("tchéquie", "république tchèque", "czech republic", "czechia", "czech", "prague"), ()),
    ("Slovaquie", "Europe", ("slovaquie", "slovakia", "slovak", "bratislava"), ()),
    ("Suède", "Europe", ("suède", "suede", "sweden", "swedish", "suédois", "stockholm"), ()),
    ("Norvège", "Europe", ("norvège", "norvege", "norway", "norwegian", "norvégien", "oslo"), ()),
    ("Finlande", "Europe", ("finlande", "finland", "finnish", "finlandais", "helsinki"), ()),
    ("Danemark", "Europe", ("danemark", "denmark", "danish", "danois", "copenhague", "copenhagen", "groenland", "greenland"), ()),
    ("Irlande", "Europe", ("irlande", "ireland", "irish", "irlandais", "dublin"), ()),
    ("Islande", "Europe", ("islande", "iceland", "reykjavik"), ()),
    ("Estonie", "Europe", ("estonie", "estonia", "estonian", "tallinn"), ()),
    ("Lettonie", "Europe", ("lettonie", "latvia", "latvian", "riga"), ()),
    ("Lituanie", "Europe", ("lituanie", "lithuania", "lithuanian", "vilnius"), ()),
    ("Croatie", "Europe", ("croatie", "croatia", "croatian", "zagreb"), ()),
    ("Serbie", "Europe", ("serbie", "serbia", "serbian", "serbe", "belgrade"), ()),
    ("Bosnie-Herzégovine", "Europe", ("bosnie", "bosnia", "sarajevo"), ()),
    ("Slovénie", "Europe", ("slovénie", "slovenia", "ljubljana"), ()),
    ("Albanie", "Europe", ("albanie", "albania", "albanian", "tirana"), ()),
    ("Macédoine du Nord", "Europe", ("macédoine du nord", "north macedonia", "skopje"), ()),
    ("Monténégro", "Europe", ("monténégro", "montenegro", "podgorica"), ()),
    ("Kosovo", "Europe", ("kosovo", "pristina"), ()),
    ("Chypre", "Europe", ("chypre", "cyprus", "nicosia", "nicosie"), ()),
    ("Malte", "Europe", ("malte", "malta", "valletta"), ()),
    ("Luxembourg", "Europe", ("luxembourg",), ()),
    ("Géorgie", "Europe", ("géorgie", "georgia", "georgian", "tbilisi", "tbilissi"), ()),
    ("Arménie", "Europe", ("arménie", "armenia", "armenian", "erevan", "yerevan"), ()),
    ("Azerbaïdjan", "Europe", ("azerbaïdjan", "azerbaijan", "bakou", "baku"), ()),

    # --- AMÉRIQUES ---
    ("États-Unis", "Amériques", ("états-unis", "etats-unis", "united states", "american", "américain", "américaine", "washington", "white house", "maison blanche", "pentagon", "pentagone", "new york"), ("US", "U.S.", "USA", "U.S.A.")),
    ("Canada", "Amériques", ("canada", "canadian", "canadien", "canadienne", "ottawa"), ()),
    ("Mexique", "Amériques", ("mexique", "mexico", "mexican", "mexicain", "mexico city"), ()),
    ("Brésil", "Amériques", ("brésil", "bresil", "brazil", "brazilian", "brésilien", "brasilia"), ()),
    ("Argentine", "Amériques", ("argentine", "argentina", "argentinian", "buenos aires"), ()),
    ("Chili", "Amériques", ("chili", "chile", "chilean", "santiago"), ()),
    ("Colombie", "Amériques", ("colombie", "colombia", "colombian", "bogota"), ()),
    ("Venezuela", "Amériques", ("venezuela", "venezuelan", "caracas"), ()),
    ("Pérou", "Amériques", ("pérou", "perou", "peru", "peruvian", "lima"), ()),
    ("Équateur", "Amériques", ("équateur", "equateur", "ecuador", "quito"), ()),
    ("Bolivie", "Amériques", ("bolivie", "bolivia", "la paz", "sucre"), ()),
    ("Paraguay", "Amériques", ("paraguay", "asuncion"), ()),
    ("Uruguay", "Amériques", ("uruguay", "montevideo"), ()),
    ("Cuba", "Amériques", ("cuba", "cuban", "cubain", "la havane", "havana"), ()),
    ("Haïti", "Amériques", ("haïti", "haiti", "haitian", "port-au-prince"), ()),
    ("République dominicaine", "Amériques", ("république dominicaine", "dominican republic", "saint-domingue", "santo domingo"), ()),
    ("Guatemala", "Amériques", ("guatemala",), ()),
    ("Honduras", "Amériques", ("honduras", "tegucigalpa"), ()),
    ("Salvador", "Amériques", ("el salvador", "salvador", "san salvador"), ()),
    ("Nicaragua", "Amériques", ("nicaragua", "managua"), ()),
    ("Costa Rica", "Amériques", ("costa rica", "san jose"), ()),
    ("Panama", "Amériques", ("panama",), ()),
    ("Jamaïque", "Amériques", ("jamaïque", "jamaica", "kingston"), ()),

    # --- MOYEN-ORIENT & AFRIQUE DU NORD (MENA) ---
    ("Israël", "Moyen-Orient & Afrique du Nord", ("israël", "israel", "israeli", "israélien", "israélienne", "jérusalem", "jerusalem", "tel aviv", "tel-aviv"), ()),
    ("Palestine", "Moyen-Orient & Afrique du Nord", ("palestine", "palestinian", "palestinien", "palestinienne", "gaza", "cisjordanie", "west bank", "ramallah"), ()),
    ("Liban", "Moyen-Orient & Afrique du Nord", ("liban", "lebanon", "lebanese", "libanais", "beyrouth", "beirut"), ()),
    ("Syrie", "Moyen-Orient & Afrique du Nord", ("syrie", "syria", "syrian", "syrien", "syrienne", "damas", "damascus", "alep", "aleppo"), ()),
    ("Jordanie", "Moyen-Orient & Afrique du Nord", ("jordanie", "jordan", "jordanian", "amman"), ()),
    ("Irak", "Moyen-Orient & Afrique du Nord", ("irak", "iraq", "iraqi", "irakien", "bagdad", "baghdad"), ()),
    ("Iran", "Moyen-Orient & Afrique du Nord", ("iran", "iranian", "iranien", "iranienne", "téhéran", "tehran"), ()),
    ("Turquie", "Moyen-Orient & Afrique du Nord", ("turquie", "turkey", "türkiye", "turkiye", "turkish", "turc", "ankara", "istanbul"), ()),
    ("Arabie saoudite", "Moyen-Orient & Afrique du Nord", ("arabie saoudite", "saudi arabia", "saudi", "saoudien", "riyad", "riyadh"), ()),
    ("Émirats arabes unis", "Moyen-Orient & Afrique du Nord", ("émirats arabes unis", "united arab emirates", "abu dhabi", "abou dabi", "dubai", "dubaï"), ("UAE", "EAU")),
    ("Qatar", "Moyen-Orient & Afrique du Nord", ("qatar", "qatari", "doha"), ()),
    ("Koweït", "Moyen-Orient & Afrique du Nord", ("koweït", "kuwait"), ()),
    ("Oman", "Moyen-Orient & Afrique du Nord", ("oman", "muscat", "mascate"), ()),
    ("Yémen", "Moyen-Orient & Afrique du Nord", ("yémen", "yemen", "yemeni", "sanaa", "houthi", "houthis"), ()),
    ("Bahreïn", "Moyen-Orient & Afrique du Nord", ("bahreïn", "bahrain", "manama"), ()),
    ("Égypte", "Moyen-Orient & Afrique du Nord", ("égypte", "egypte", "egypt", "egyptian", "égyptien", "le caire", "cairo"), ()),
    ("Libye", "Moyen-Orient & Afrique du Nord", ("libye", "libya", "libyan", "tripoli", "benghazi"), ()),
    ("Tunisie", "Moyen-Orient & Afrique du Nord", ("tunisie", "tunisia", "tunisian", "tunisien", "tunis"), ()),
    ("Algérie", "Moyen-Orient & Afrique du Nord", ("algérie", "algerie", "algeria", "algerian", "algérien", "alger", "algiers"), ()),
    ("Maroc", "Moyen-Orient & Afrique du Nord", ("maroc", "morocco", "moroccan", "marocain", "rabat", "casablanca"), ()),

    # --- AFRIQUE SUBSAHARIENNE ---
    ("Afrique du Sud", "Afrique subsaharienne", ("afrique du sud", "south africa", "south african", "sud-africain", "pretoria", "johannesburg", "cape town"), ()),
    ("Nigeria", "Afrique subsaharienne", ("nigeria", "nigerian", "nigérian", "abuja", "lagos"), ()),
    ("Éthiopie", "Afrique subsaharienne", ("éthiopie", "ethiopia", "ethiopian", "addis-abeba", "addis ababa"), ()),
    ("Kenya", "Afrique subsaharienne", ("kenya", "kenyan", "nairobi"), ()),
    ("Soudan", "Afrique subsaharienne", ("soudan", "sudan", "sudanese", "khartoum", "darfour", "darfur"), ()),
    ("Soudan du Sud", "Afrique subsaharienne", ("soudan du sud", "south sudan", "juba"), ()),
    ("RDC (Congo-Kinshasa)", "Afrique subsaharienne", ("république démocratique du congo", "democratic republic of the congo", "dr congo", "kinshasa", "goma"), ("RDC", "DRC")),
    ("Congo", "Afrique subsaharienne", ("république du congo", "republic of the congo", "brazzaville"), ()),
    ("Mali", "Afrique subsaharienne", ("mali", "malian", "malien", "bamako"), ()),
    ("Burkina Faso", "Afrique subsaharienne", ("burkina faso", "burkinabé", "burkinabe", "ouagadougou"), ()),
    ("Niger", "Afrique subsaharienne", ("niger", "nigérien", "niamey"), ()),
    ("Tchad", "Afrique subsaharienne", ("tchad", "chad", "tchadien", "n'djamena", "ndjamena"), ()),
    ("Sénégal", "Afrique subsaharienne", ("sénégal", "senegal", "senegalese", "sénégalais", "dakar"), ()),
    ("Côte d'Ivoire", "Afrique subsaharienne", ("côte d'ivoire", "ivory coast", "ivoirien", "abidjan", "yamoussoukro"), ()),
    ("Ghana", "Afrique subsaharienne", ("ghana", "ghanaian", "accra"), ()),
    ("Cameroun", "Afrique subsaharienne", ("cameroun", "cameroon", "yaoundé", "yaounde", "douala"), ()),
    ("Guinée", "Afrique subsaharienne", ("guinée", "guinea", "conakry"), ()),
    ("Somalie", "Afrique subsaharienne", ("somalie", "somalia", "somali", "mogadiscio", "mogadishu"), ()),
    ("Rwanda", "Afrique subsaharienne", ("rwanda", "rwandan", "rwandais", "kigali"), ()),
    ("Ouganda", "Afrique subsaharienne", ("ouganda", "uganda", "ugandan", "kampala"), ()),
    ("Tanzanie", "Afrique subsaharienne", ("tanzanie", "tanzania", "dodoma", "dar es salaam"), ()),
    ("Mozambique", "Afrique subsaharienne", ("mozambique", "maputo"), ()),
    ("Angola", "Afrique subsaharienne", ("angola", "luanda"), ()),
    ("Zimbabwe", "Afrique subsaharienne", ("zimbabwe", "harare"), ()),
    ("Madagascar", "Afrique subsaharienne", ("madagascar", "antananarivo"), ()),
    ("Gabon", "Afrique subsaharienne", ("gabon", "libreville"), ()),
    ("Bénin", "Afrique subsaharienne", ("bénin", "benin", "cotonou", "porto-novo"), ()),
    ("Togo", "Afrique subsaharienne", ("togo", "lomé", "lome"), ()),
    ("Mauritanie", "Afrique subsaharienne", ("mauritanie", "mauritania", "nouakchott"), ()),
    ("Érythrée", "Afrique subsaharienne", ("érythrée", "eritrea", "asmara"), ()),
    ("Djibouti", "Afrique subsaharienne", ("djibouti",), ()),
    ("Namibie", "Afrique subsaharienne", ("namibie", "namibia", "windhoek"), ()),
    ("Botswana", "Afrique subsaharienne", ("botswana", "gaborone"), ()),
    ("Zambie", "Afrique subsaharienne", ("zambie", "zambia", "lusaka"), ()),
    ("Malawi", "Afrique subsaharienne", ("malawi", "lilongwe"), ()),
    ("Burundi", "Afrique subsaharienne", ("burundi", "gitega", "bujumbura"), ()),
    ("Centrafrique", "Afrique subsaharienne", ("centrafrique", "république centrafricaine", "central african republic", "bangui"), ()),

    # --- ASIE-PACIFIQUE ---
    ("Chine", "Asie-Pacifique", ("chine", "china", "chinese", "chinois", "chinoise", "pékin", "beijing"), ()),
    ("Taïwan", "Asie-Pacifique", ("taïwan", "taiwan", "taiwanese", "taïwanais", "taipei"), ()),
    ("Japon", "Asie-Pacifique", ("japon", "japan", "japanese", "japonais", "tokyo"), ()),
    ("Corée du Sud", "Asie-Pacifique", ("corée du sud", "south korea", "south korean", "séoul", "seoul"), ()),
    ("Corée du Nord", "Asie-Pacifique", ("corée du nord", "north korea", "north korean", "pyongyang"), ()),
    ("Inde", "Asie-Pacifique", ("inde", "india", "indian", "indien", "indienne", "new delhi", "mumbai"), ()),
    ("Pakistan", "Asie-Pacifique", ("pakistan", "pakistani", "pakistanais", "islamabad", "karachi"), ()),
    ("Afghanistan", "Asie-Pacifique", ("afghanistan", "afghan", "kaboul", "kabul", "taliban"), ()),
    ("Bangladesh", "Asie-Pacifique", ("bangladesh", "dhaka", "dacca"), ()),
    ("Sri Lanka", "Asie-Pacifique", ("sri lanka", "colombo"), ()),
    ("Népal", "Asie-Pacifique", ("népal", "nepal", "kathmandu", "katmandou"), ()),
    ("Myanmar", "Asie-Pacifique", ("myanmar", "birmanie", "burma", "rangoon", "yangon", "naypyidaw"), ()),
    ("Thaïlande", "Asie-Pacifique", ("thaïlande", "thailand", "thai", "bangkok"), ()),
    ("Viêt Nam", "Asie-Pacifique", ("viêt nam", "vietnam", "vietnamese", "hanoi", "hanoï"), ()),
    ("Indonésie", "Asie-Pacifique", ("indonésie", "indonesia", "indonesian", "jakarta"), ()),
    ("Philippines", "Asie-Pacifique", ("philippines", "philippine", "filipino", "manille", "manila"), ()),
    ("Malaisie", "Asie-Pacifique", ("malaisie", "malaysia", "malaysian", "kuala lumpur"), ()),
    ("Singapour", "Asie-Pacifique", ("singapour", "singapore"), ()),
    ("Cambodge", "Asie-Pacifique", ("cambodge", "cambodia", "phnom penh"), ()),
    ("Laos", "Asie-Pacifique", ("laos", "vientiane"), ()),
    ("Mongolie", "Asie-Pacifique", ("mongolie", "mongolia", "ulan bator", "oulan-bator"), ()),
    ("Kazakhstan", "Asie-Pacifique", ("kazakhstan", "astana", "almaty"), ()),
    ("Ouzbékistan", "Asie-Pacifique", ("ouzbékistan", "uzbekistan", "tachkent", "tashkent"), ()),
    ("Turkménistan", "Asie-Pacifique", ("turkménistan", "turkmenistan", "ashgabat"), ()),
    ("Kirghizistan", "Asie-Pacifique", ("kirghizistan", "kyrgyzstan", "bishkek"), ()),
    ("Tadjikistan", "Asie-Pacifique", ("tadjikistan", "tajikistan", "dushanbe"), ()),
    ("Australie", "Asie-Pacifique", ("australie", "australia", "australian", "australien", "canberra", "sydney", "melbourne"), ()),
    ("Nouvelle-Zélande", "Asie-Pacifique", ("nouvelle-zélande", "new zealand", "wellington", "auckland"), ()),
    ("Papouasie-Nouvelle-Guinée", "Asie-Pacifique", ("papouasie", "papua new guinea", "port moresby"), ()),
    ("Fidji", "Asie-Pacifique", ("fidji", "fiji", "suva"), ()),
]

# Organisations / blocs internationaux -> (nom canonique, variantes insensibles, sigles sensibles)
_ORG_ENTRIES: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    ("ONU", ("nations unies", "united nations", "conseil de sécurité", "security council", "unhcr", "unesco", "unicef"), ("ONU", "UN", "U.N.")),
    ("Union européenne", ("union européenne", "european union", "commission européenne", "european commission", "parlement européen"), ("UE", "EU")),
    ("OTAN", ("otan", "nato", "alliance atlantique"), ("OTAN", "NATO")),
    ("BRICS", ("brics",), ("BRICS",)),
    ("G7 / G20", ("g7", "g20"), ("G7", "G20")),
    ("Union africaine", ("union africaine", "african union"), ("UA", "AU")),
    ("ASEAN", ("asean",), ("ASEAN",)),
    ("FMI / Banque mondiale", ("fonds monétaire international", "international monetary fund", "banque mondiale", "world bank"), ("FMI", "IMF")),
    ("OPEP", ("opep", "opec"), ("OPEP", "OPEC")),
    ("CPI / CIJ", ("cour pénale internationale", "international criminal court", "cour internationale de justice", "international court of justice"), ("CPI", "ICC", "CIJ", "ICJ")),
    ("OMC", ("organisation mondiale du commerce", "world trade organization"), ("OMC", "WTO")),
    ("AIEA", ("agence internationale de l'énergie atomique", "international atomic energy agency"), ("AIEA", "IAEA")),
]


def _build_pattern(terms: Iterable[str], ignore_case: bool) -> re.Pattern[str] | None:
    cleaned = [re.escape(t) for t in terms if t]
    if not cleaned:
        return None
    # Trie du plus long au plus court pour éviter qu'un terme court masque un terme composé
    cleaned.sort(key=len, reverse=True)
    # (?<!\w) et (?!\w) garantissent la détection sur frontière de mot (y compris avec accents/tirets)
    expr = r"(?<!\w)(?:" + "|".join(cleaned) + r")(?!\w)"
    flags = re.IGNORECASE if ignore_case else 0
    return re.compile(expr, flags)


@dataclass(frozen=True, slots=True)
class _CompiledRule:
    name: str
    region: str
    ci_pattern: re.Pattern[str] | None
    cs_pattern: re.Pattern[str] | None


_COMPILED_COUNTRIES: list[_CompiledRule] = [
    _CompiledRule(
        name=name,
        region=region,
        ci_pattern=_build_pattern(ci_terms, ignore_case=True),
        cs_pattern=_build_pattern(cs_terms, ignore_case=False),
    )
    for name, region, ci_terms, cs_terms in _COUNTRY_ENTRIES
]

_COMPILED_ORGS: list[_CompiledRule] = [
    _CompiledRule(
        name=name,
        region="Institutions internationales",
        ci_pattern=_build_pattern(ci_terms, ignore_case=True),
        cs_pattern=_build_pattern(cs_terms, ignore_case=False),
    )
    for name, ci_terms, cs_terms in _ORG_ENTRIES
]


def _matches(rule: _CompiledRule, text: str) -> int:
    hits = 0
    if rule.ci_pattern is not None:
        hits += len(rule.ci_pattern.findall(text))
    if rule.cs_pattern is not None:
        hits += len(rule.cs_pattern.findall(text))
    return hits


def detect_geo(title: str, summary: str = "", region_hint: str = "") -> GeoMatchResult:
    """Identifie les pays, régions et organisations mentionnés (priorité au titre)."""
    # On pondère le titre x2 pour classer les pays les plus centraux en premier
    country_scores: list[tuple[int, str, str]] = []
    for rule in _COMPILED_COUNTRIES:
        hits = _matches(rule, title) * 2 + _matches(rule, summary)
        if hits > 0:
            country_scores.append((hits, rule.name, rule.region))

    country_scores.sort(key=lambda item: (-item[0], item[1]))
    countries = [name for _, name, _ in country_scores]

    regions: list[str] = []
    for _, _, region in country_scores:
        if region not in regions:
            regions.append(region)

    org_scores: list[tuple[int, str]] = []
    for rule in _COMPILED_ORGS:
        hits = _matches(rule, title) * 2 + _matches(rule, summary)
        if hits > 0:
            org_scores.append((hits, rule.name))
    org_scores.sort(key=lambda item: (-item[0], item[1]))
    organizations = [name for _, name in org_scores]

    if not regions and organizations:
        regions.append("Institutions internationales")
    elif not regions and region_hint in REGIONS_ORDER:
        regions.append(region_hint)

    return GeoMatchResult(countries=countries, regions=regions, organizations=organizations)
