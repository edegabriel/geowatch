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

# Pays du monde -> (région, [variantes insensibles à la casse FR/EN/IT + capitales], [sigles sensibles à la casse])
_COUNTRY_ENTRIES: list[tuple[str, str, tuple[str, ...], tuple[str, ...]]] = [
    # --- EUROPE ---
    ("France", "Europe", ("france", "french", "français", "française", "francia", "francese", "francesi", "paris", "parigi", "élysée", "elysee", "eliseo"), ()),
    ("Allemagne", "Europe", ("allemagne", "germany", "german", "allemand", "allemande", "germania", "tedesco", "tedesca", "tedeschi", "berlin", "berlino", "bundestag"), ()),
    ("Royaume-Uni", "Europe", ("royaume-uni", "united kingdom", "regno unito", "gran bretagna", "britain", "british", "britannique", "britannico", "britannica", "londres", "london", "londra", "downing street", "england", "angleterre", "inghilterra"), ("UK", "U.K.")),
    ("Italie", "Europe", ("italie", "italy", "italia", "italian", "italien", "italienne", "italiano", "italiana", "italiani", "rome", "roma", "milano", "palazzo chigi", "quirinale"), ()),
    ("Espagne", "Europe", ("espagne", "spain", "spagna", "spanish", "espagnol", "espagnole", "spagnolo", "spagnola", "madrid"), ()),
    ("Portugal", "Europe", ("portugal", "portogallo", "portuguese", "portugais", "portoghese", "lisbonne", "lisbon", "lisbona"), ()),
    ("Belgique", "Europe", ("belgique", "belgium", "belgio", "belgian", "belge", "belga", "bruxelles", "brussels"), ()),
    ("Pays-Bas", "Europe", ("pays-bas", "netherlands", "paesi bassi", "olanda", "dutch", "néerlandais", "olandese", "amsterdam", "la haye", "the hague", "l'aia"), ()),
    ("Suisse", "Europe", ("suisse", "switzerland", "svizzera", "swiss", "svizzero", "berne", "berna", "genève", "geneva", "ginevra", "zurich", "zurigo"), ()),
    ("Autriche", "Europe", ("autriche", "austria", "austrian", "autrichien", "austriaco", "vienne", "vienna"), ()),
    ("Pologne", "Europe", ("pologne", "poland", "polonia", "polish", "polonais", "polacco", "polacca", "varsovie", "warsaw", "varsavia"), ()),
    ("Ukraine", "Europe", ("ukraine", "ucraina", "ukrainian", "ukrainien", "ukrainienne", "ucraino", "ucraini", "kyiv", "kiev", "kharkiv", "odessa", "donbass", "crimea", "crimée"), ()),
    ("Russie", "Europe", ("russie", "russia", "russian", "russe", "russo", "russa", "russi", "moscou", "moscow", "kremlin", "cremlino"), ("Mosca",)),
    ("Biélorussie", "Europe", ("biélorussie", "belarus", "bielorussia", "belarusian", "biélorusse", "minsk"), ()),
    ("Moldavie", "Europe", ("moldavie", "moldova", "moldavia", "moldovan", "chisinau"), ()),
    ("Roumanie", "Europe", ("roumanie", "romania", "romanian", "roumain", "romeno", "bucarest", "bucharest"), ()),
    ("Bulgarie", "Europe", ("bulgarie", "bulgaria", "bulgarian", "bulgaro", "sofia"), ()),
    ("Grèce", "Europe", ("grèce", "grece", "greece", "grecia", "greek", "grec", "greco", "athènes", "athens", "atene"), ()),
    ("Hongrie", "Europe", ("hongrie", "hungary", "ungheria", "hungarian", "hongrois", "ungherese", "budapest"), ()),
    ("Tchéquie", "Europe", ("tchéquie", "république tchèque", "repubblica ceca", "czech republic", "czechia", "czech", "prague", "praga"), ()),
    ("Slovaquie", "Europe", ("slovaquie", "slovakia", "slovacchia", "slovak", "bratislava"), ()),
    ("Suède", "Europe", ("suède", "suede", "sweden", "svezia", "swedish", "suédois", "svedese", "stockholm", "stoccolma"), ()),
    ("Norvège", "Europe", ("norvège", "norvege", "norway", "norvegia", "norwegian", "norvégien", "norvegese", "oslo"), ()),
    ("Finlande", "Europe", ("finlande", "finland", "finlandia", "finnish", "finlandais", "finlandese", "helsinki"), ()),
    ("Danemark", "Europe", ("danemark", "denmark", "danimarca", "danish", "danois", "danese", "copenhague", "copenhagen", "groenland", "greenland", "groenlandia"), ()),
    ("Irlande", "Europe", ("irlande", "ireland", "irlanda", "irish", "irlandais", "irlandese", "dublin", "dublino"), ()),
    ("Islande", "Europe", ("islande", "iceland", "islanda", "reykjavik"), ()),
    ("Estonie", "Europe", ("estonie", "estonia", "estonian", "tallinn"), ()),
    ("Lettonie", "Europe", ("lettonie", "latvia", "lettonia", "latvian", "riga"), ()),
    ("Lituanie", "Europe", ("lituanie", "lithuania", "lituania", "lithuanian", "vilnius"), ()),
    ("Croatie", "Europe", ("croatie", "croatia", "croazia", "croatian", "zagreb", "zagabria"), ()),
    ("Serbie", "Europe", ("serbie", "serbia", "serbian", "serbe", "serbo", "belgrade", "belgrado"), ()),
    ("Bosnie-Herzégovine", "Europe", ("bosnie", "bosnia", "sarajevo"), ()),
    ("Slovénie", "Europe", ("slovénie", "slovenia", "ljubljana", "lubiana"), ()),
    ("Albanie", "Europe", ("albanie", "albania", "albanian", "albanese", "tirana"), ()),
    ("Macédoine du Nord", "Europe", ("macédoine du nord", "north macedonia", "macedonia del nord", "skopje"), ()),
    ("Monténégro", "Europe", ("monténégro", "montenegro", "podgorica"), ()),
    ("Kosovo", "Europe", ("kosovo", "pristina"), ()),
    ("Chypre", "Europe", ("chypre", "cyprus", "cipro", "nicosia", "nicosie"), ()),
    ("Malte", "Europe", ("malte", "malta", "valletta"), ()),
    ("Luxembourg", "Europe", ("luxembourg", "lussemburgo"), ()),
    ("Géorgie", "Europe", ("géorgie", "georgia", "georgian", "georgiano", "tbilisi", "tbilissi"), ()),
    ("Arménie", "Europe", ("arménie", "armenia", "armenian", "armeno", "erevan", "yerevan"), ()),
    ("Azerbaïdjan", "Europe", ("azerbaïdjan", "azerbaijan", "azerbaigian", "bakou", "baku"), ()),

    # --- AMÉRIQUES ---
    ("États-Unis", "Amériques", ("états-unis", "etats-unis", "united states", "stati uniti", "american", "américain", "américaine", "americano", "americana", "americani", "washington", "white house", "maison blanche", "casa bianca", "pentagon", "pentagone", "pentagono", "new york"), ("US", "U.S.", "USA", "U.S.A.", "Usa")),
    ("Canada", "Amériques", ("canada", "canadian", "canadien", "canadienne", "canadese", "ottawa"), ()),
    ("Mexique", "Amériques", ("mexique", "mexico", "messico", "mexican", "mexicain", "messicano", "mexico city", "città del messico"), ()),
    ("Brésil", "Amériques", ("brésil", "bresil", "brazil", "brasile", "brazilian", "brésilien", "brasiliano", "brasilia"), ()),
    ("Argentine", "Amériques", ("argentine", "argentina", "argentinian", "argentino", "buenos aires"), ()),
    ("Chili", "Amériques", ("chili", "chile", "cile", "chilean", "cileno", "santiago"), ()),
    ("Colombie", "Amériques", ("colombie", "colombia", "colombian", "colombiano", "bogota"), ()),
    ("Venezuela", "Amériques", ("venezuela", "venezuelan", "venezuelano", "caracas"), ()),
    ("Pérou", "Amériques", ("pérou", "perou", "peru", "perù", "peruvian", "peruviano", "lima"), ()),
    ("Équateur", "Amériques", ("équateur", "equateur", "ecuador", "quito"), ()),
    ("Bolivie", "Amériques", ("bolivie", "bolivia", "la paz", "sucre"), ()),
    ("Paraguay", "Amériques", ("paraguay", "asuncion"), ()),
    ("Uruguay", "Amériques", ("uruguay", "montevideo"), ()),
    ("Cuba", "Amériques", ("cuba", "cuban", "cubain", "cubano", "la havane", "havana", "l'avana"), ()),
    ("Haïti", "Amériques", ("haïti", "haiti", "haitian", "port-au-prince"), ()),
    ("République dominicaine", "Amériques", ("république dominicaine", "dominican republic", "repubblica dominicana", "saint-domingue", "santo domingo"), ()),
    ("Guatemala", "Amériques", ("guatemala",), ()),
    ("Honduras", "Amériques", ("honduras", "tegucigalpa"), ()),
    ("Salvador", "Amériques", ("el salvador", "salvador", "san salvador"), ()),
    ("Nicaragua", "Amériques", ("nicaragua", "managua"), ()),
    ("Costa Rica", "Amériques", ("costa rica", "san jose"), ()),
    ("Panama", "Amériques", ("panama",), ()),
    ("Jamaïque", "Amériques", ("jamaïque", "jamaica", "giamaica", "kingston"), ()),

    # --- MOYEN-ORIENT & AFRIQUE DU NORD (MENA) ---
    ("Israël", "Moyen-Orient & Afrique du Nord", ("israël", "israel", "israele", "israeli", "israélien", "israélienne", "israeliano", "israeliana", "israeliani", "jérusalem", "jerusalem", "gerusalemme", "tel aviv", "tel-aviv"), ()),
    ("Palestine", "Moyen-Orient & Afrique du Nord", ("palestine", "palestina", "palestinian", "palestinien", "palestinienne", "palestinese", "palestinesi", "gaza", "cisjordanie", "cisgiordania", "west bank", "ramallah"), ()),
    ("Liban", "Moyen-Orient & Afrique du Nord", ("liban", "lebanon", "libano", "lebanese", "libanais", "libanese", "beyrouth", "beirut"), ()),
    ("Syrie", "Moyen-Orient & Afrique du Nord", ("syrie", "syria", "siria", "syrian", "syrien", "syrienne", "siriano", "damas", "damascus", "damasco", "alep", "aleppo"), ()),
    ("Jordanie", "Moyen-Orient & Afrique du Nord", ("jordanie", "jordan", "giordania", "jordanian", "amman"), ()),
    ("Irak", "Moyen-Orient & Afrique du Nord", ("irak", "iraq", "iraqi", "irakien", "iracheno", "bagdad", "baghdad"), ()),
    ("Iran", "Moyen-Orient & Afrique du Nord", ("iran", "iranian", "iranien", "iranienne", "iraniano", "iraniani", "téhéran", "tehran", "teheran"), ()),
    ("Turquie", "Moyen-Orient & Afrique du Nord", ("turquie", "turkey", "turchia", "türkiye", "turkiye", "turkish", "turc", "turco", "turca", "ankara", "istanbul"), ()),
    ("Arabie saoudite", "Moyen-Orient & Afrique du Nord", ("arabie saoudite", "saudi arabia", "arabia saudita", "saudi", "saoudien", "saudita", "riyad", "riyadh", "riad"), ()),
    ("Émirats arabes unis", "Moyen-Orient & Afrique du Nord", ("émirats arabes unis", "united arab emirates", "emirati arabi", "abu dhabi", "abou dabi", "dubai", "dubaï"), ("UAE", "EAU")),
    ("Qatar", "Moyen-Orient & Afrique du Nord", ("qatar", "qatari", "doha"), ()),
    ("Koweït", "Moyen-Orient & Afrique du Nord", ("koweït", "kuwait"), ()),
    ("Oman", "Moyen-Orient & Afrique du Nord", ("oman", "muscat", "mascate"), ()),
    ("Yémen", "Moyen-Orient & Afrique du Nord", ("yémen", "yemen", "yemeni", "yemenita", "sanaa", "houthi", "houthis"), ()),
    ("Bahreïn", "Moyen-Orient & Afrique du Nord", ("bahreïn", "bahrain", "bahrein", "manama"), ()),
    ("Égypte", "Moyen-Orient & Afrique du Nord", ("égypte", "egypte", "egypt", "egitto", "egyptian", "égyptien", "egiziano", "le caire", "cairo", "il cairo"), ()),
    ("Libye", "Moyen-Orient & Afrique du Nord", ("libye", "libya", "libia", "libyan", "libico", "tripoli", "benghazi", "bengasi"), ()),
    ("Tunisie", "Moyen-Orient & Afrique du Nord", ("tunisie", "tunisia", "tunisian", "tunisien", "tunisino", "tunis", "tunisi"), ()),
    ("Algérie", "Moyen-Orient & Afrique du Nord", ("algérie", "algerie", "algeria", "algerian", "algérien", "algerino", "alger", "algiers", "algeri"), ()),
    ("Maroc", "Moyen-Orient & Afrique du Nord", ("maroc", "morocco", "marocco", "moroccan", "marocain", "marocchino", "rabat", "casablanca"), ()),

    # --- AFRIQUE SUBSAHARIENNE ---
    ("Afrique du Sud", "Afrique subsaharienne", ("afrique du sud", "south africa", "sudafrica", "south african", "sud-africain", "sudafricano", "pretoria", "johannesburg", "cape town", "città del capo"), ()),
    ("Nigeria", "Afrique subsaharienne", ("nigeria", "nigerian", "nigérian", "nigeriano", "abuja", "lagos"), ()),
    ("Éthiopie", "Afrique subsaharienne", ("éthiopie", "ethiopia", "etiopia", "ethiopian", "etiope", "addis-abeba", "addis ababa", "addis abeba"), ()),
    ("Kenya", "Afrique subsaharienne", ("kenya", "kenyan", "nairobi"), ()),
    ("Soudan", "Afrique subsaharienne", ("soudan", "sudan", "sudanese", "khartoum", "darfour", "darfur"), ()),
    ("Soudan du Sud", "Afrique subsaharienne", ("soudan du sud", "south sudan", "sud sudan", "juba"), ()),
    ("RDC (Congo-Kinshasa)", "Afrique subsaharienne", ("république démocratique du congo", "democratic republic of the congo", "repubblica democratica del congo", "dr congo", "kinshasa", "goma"), ("RDC", "DRC")),
    ("Congo", "Afrique subsaharienne", ("république du congo", "republic of the congo", "brazzaville"), ()),
    ("Mali", "Afrique subsaharienne", ("mali", "malian", "malien", "bamako"), ()),
    ("Burkina Faso", "Afrique subsaharienne", ("burkina faso", "burkinabé", "burkinabe", "ouagadougou"), ()),
    ("Niger", "Afrique subsaharienne", ("niger", "nigérien", "niamey"), ()),
    ("Tchad", "Afrique subsaharienne", ("tchad", "chad", "ciad", "tchadien", "n'djamena", "ndjamena"), ()),
    ("Sénégal", "Afrique subsaharienne", ("sénégal", "senegal", "senegalese", "sénégalais", "dakar"), ()),
    ("Côte d'Ivoire", "Afrique subsaharienne", ("côte d'ivoire", "ivory coast", "costa d'avorio", "ivoirien", "abidjan", "yamoussoukro"), ()),
    ("Ghana", "Afrique subsaharienne", ("ghana", "ghanaian", "accra"), ()),
    ("Cameroun", "Afrique subsaharienne", ("cameroun", "cameroon", "camerun", "yaoundé", "yaounde", "douala"), ()),
    ("Guinée", "Afrique subsaharienne", ("guinée", "guinea", "conakry"), ()),
    ("Somalie", "Afrique subsaharienne", ("somalie", "somalia", "somali", "somalo", "mogadiscio", "mogadishu"), ()),
    ("Rwanda", "Afrique subsaharienne", ("rwanda", "ruanda", "rwandan", "rwandais", "kigali"), ()),
    ("Ouganda", "Afrique subsaharienne", ("ouganda", "uganda", "ugandan", "kampala"), ()),
    ("Tanzanie", "Afrique subsaharienne", ("tanzanie", "tanzania", "dodoma", "dar es salaam"), ()),
    ("Mozambique", "Afrique subsaharienne", ("mozambique", "mozambico", "maputo"), ()),
    ("Angola", "Afrique subsaharienne", ("angola", "luanda"), ()),
    ("Zimbabwe", "Afrique subsaharienne", ("zimbabwe", "harare"), ()),
    ("Madagascar", "Afrique subsaharienne", ("madagascar", "antananarivo"), ()),
    ("Gabon", "Afrique subsaharienne", ("gabon", "libreville"), ()),
    ("Bénin", "Afrique subsaharienne", ("bénin", "benin", "cotonou", "porto-novo"), ()),
    ("Togo", "Afrique subsaharienne", ("togo", "lomé", "lome"), ()),
    ("Mauritanie", "Afrique subsaharienne", ("mauritanie", "mauritania", "nouakchott"), ()),
    ("Érythrée", "Afrique subsaharienne", ("érythrée", "eritrea", "asmara"), ()),
    ("Djibouti", "Afrique subsaharienne", ("djibouti", "gibuti"), ()),
    ("Namibie", "Afrique subsaharienne", ("namibie", "namibia", "windhoek"), ()),
    ("Botswana", "Afrique subsaharienne", ("botswana", "gaborone"), ()),
    ("Zambie", "Afrique subsaharienne", ("zambie", "zambia", "lusaka"), ()),
    ("Malawi", "Afrique subsaharienne", ("malawi", "lilongwe"), ()),
    ("Burundi", "Afrique subsaharienne", ("burundi", "gitega", "bujumbura"), ()),
    ("Centrafrique", "Afrique subsaharienne", ("centrafrique", "république centrafricaine", "central african republic", "bangui"), ()),

    # --- ASIE-PACIFIQUE ---
    ("Chine", "Asie-Pacifique", ("chine", "china", "cina", "chinese", "chinois", "chinoise", "cinese", "cinesi", "pékin", "beijing", "pechino"), ()),
    ("Taïwan", "Asie-Pacifique", ("taïwan", "taiwan", "taiwanese", "taïwanais", "taipei"), ()),
    ("Japon", "Asie-Pacifique", ("japon", "japan", "giappone", "japanese", "japonais", "giapponese", "tokyo"), ()),
    ("Corée du Sud", "Asie-Pacifique", ("corée du sud", "south korea", "corea del sud", "south korean", "sudcoreano", "séoul", "seoul", "seul"), ()),
    ("Corée du Nord", "Asie-Pacifique", ("corée du nord", "north korea", "corea del nord", "north korean", "nordcoreano", "pyongyang"), ()),
    ("Inde", "Asie-Pacifique", ("inde", "india", "indian", "indien", "indienne", "indiano", "new delhi", "nuova delhi", "mumbai"), ()),
    ("Pakistan", "Asie-Pacifique", ("pakistan", "pakistani", "pakistanais", "pakistano", "islamabad", "karachi"), ()),
    ("Afghanistan", "Asie-Pacifique", ("afghanistan", "afghan", "afghano", "kaboul", "kabul", "taliban", "talebani"), ()),
    ("Bangladesh", "Asie-Pacifique", ("bangladesh", "dhaka", "dacca"), ()),
    ("Sri Lanka", "Asie-Pacifique", ("sri lanka", "colombo"), ()),
    ("Népal", "Asie-Pacifique", ("népal", "nepal", "kathmandu", "katmandou"), ()),
    ("Myanmar", "Asie-Pacifique", ("myanmar", "birmanie", "birmania", "burma", "rangoon", "yangon", "naypyidaw"), ()),
    ("Thaïlande", "Asie-Pacifique", ("thaïlande", "thailand", "thailandia", "thai", "bangkok"), ()),
    ("Viêt Nam", "Asie-Pacifique", ("viêt nam", "vietnam", "vietnamese", "vietnamita", "hanoi", "hanoï"), ()),
    ("Indonésie", "Asie-Pacifique", ("indonésie", "indonesia", "indonesian", "indonesiano", "jakarta", "giacarta"), ()),
    ("Philippines", "Asie-Pacifique", ("philippines", "filippine", "philippine", "filipino", "manille", "manila"), ()),
    ("Malaisie", "Asie-Pacifique", ("malaisie", "malaysia", "malesia", "malaysian", "kuala lumpur"), ()),
    ("Singapour", "Asie-Pacifique", ("singapour", "singapore"), ()),
    ("Cambodge", "Asie-Pacifique", ("cambodge", "cambodia", "cambogia", "phnom penh"), ()),
    ("Laos", "Asie-Pacifique", ("laos", "vientiane"), ()),
    ("Mongolie", "Asie-Pacifique", ("mongolie", "mongolia", "ulan bator", "oulan-bator"), ()),
    ("Kazakhstan", "Asie-Pacifique", ("kazakhstan", "kazakistan", "astana", "almaty"), ()),
    ("Ouzbékistan", "Asie-Pacifique", ("ouzbékistan", "uzbekistan", "tachkent", "tashkent"), ()),
    ("Turkménistan", "Asie-Pacifique", ("turkménistan", "turkmenistan", "ashgabat"), ()),
    ("Kirghizistan", "Asie-Pacifique", ("kirghizistan", "kyrgyzstan", "bishkek"), ()),
    ("Tadjikistan", "Asie-Pacifique", ("tadjikistan", "tajikistan", "dushanbe"), ()),
    ("Australie", "Asie-Pacifique", ("australie", "australia", "australian", "australien", "australiano", "canberra", "sydney", "melbourne"), ()),
    ("Nouvelle-Zélande", "Asie-Pacifique", ("nouvelle-zélande", "new zealand", "nuova zelanda", "wellington", "auckland"), ()),
    ("Papouasie-Nouvelle-Guinée", "Asie-Pacifique", ("papouasie", "papua new guinea", "port moresby"), ()),
    ("Fidji", "Asie-Pacifique", ("fidji", "fiji", "figi", "suva"), ()),
]

# Organisations / blocs internationaux -> (nom canonique, variantes insensibles, sigles sensibles)
_ORG_ENTRIES: list[tuple[str, tuple[str, ...], tuple[str, ...]]] = [
    ("ONU", ("nations unies", "united nations", "nazioni unite", "conseil de sécurité", "security council", "consiglio di sicurezza", "unhcr", "unesco", "unicef"), ("ONU", "Onu", "UN", "U.N.")),
    ("Union européenne", ("union européenne", "european union", "unione europea", "commission européenne", "european commission", "commissione europea", "parlement européen", "parlamento europeo"), ("UE", "Ue", "EU")),
    ("OTAN", ("otan", "alliance atlantique", "alleanza atlantica"), ("OTAN", "NATO", "Nato")),
    ("BRICS", ("brics",), ("BRICS",)),
    ("G7 / G20", ("g7", "g20"), ("G7", "G20")),
    ("Union africaine", ("union africaine", "african union", "unione africana"), ("UA", "AU")),
    ("ASEAN", ("asean",), ("ASEAN",)),
    ("FMI / Banque mondiale", ("fonds monétaire international", "international monetary fund", "fondo monetario internazionale", "banque mondiale", "world bank", "banca mondiale"), ("FMI", "Fmi", "IMF")),
    ("OPEP", ("opep", "opec"), ("OPEP", "OPEC")),
    ("CPI / CIJ", ("cour pénale internationale", "international criminal court", "corte penale internazionale", "cour internationale de justice", "international court of justice", "corte internazionale di giustizia"), ("CPI", "ICC", "CIJ", "ICJ")),
    ("OMC", ("organisation mondiale du commerce", "world trade organization", "organizzazione mondiale del commercio"), ("OMC", "WTO")),
    ("AIEA", ("agence internationale de l'énergie atomique", "international atomic energy agency", "agenzia internazionale per l'energia atomica"), ("AIEA", "IAEA")),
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
