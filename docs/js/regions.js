/**
 * Table canonique Pays -> Région alignée sur `geowatch/geo.py`.
 * Permet de filtrer dynamiquement la barre des pays selon la région sélectionnée
 * (ex. : uniquement les pays européens lorsque « Europe » est sélectionné).
 */

const REGION_COUNTRIES = {
  Europe: [
    'France',
    'Allemagne',
    'Royaume-Uni',
    'Italie',
    'Espagne',
    'Portugal',
    'Belgique',
    'Pays-Bas',
    'Suisse',
    'Autriche',
    'Pologne',
    'Ukraine',
    'Russie',
    'Biélorussie',
    'Moldavie',
    'Roumanie',
    'Bulgarie',
    'Grèce',
    'Hongrie',
    'Tchéquie',
    'Slovaquie',
    'Suède',
    'Norvège',
    'Finlande',
    'Danemark',
    'Irlande',
    'Islande',
    'Estonie',
    'Lettonie',
    'Lituanie',
    'Croatie',
    'Serbie',
    'Bosnie-Herzégovine',
    'Slovénie',
    'Albanie',
    'Macédoine du Nord',
    'Monténégro',
    'Kosovo',
    'Chypre',
    'Malte',
    'Luxembourg',
    'Géorgie',
    'Arménie',
    'Azerbaïdjan',
  ],
  Amériques: [
    'États-Unis',
    'Canada',
    'Mexique',
    'Brésil',
    'Argentine',
    'Chili',
    'Colombie',
    'Venezuela',
    'Pérou',
    'Équateur',
    'Bolivie',
    'Paraguay',
    'Uruguay',
    'Cuba',
    'Haïti',
    'République dominicaine',
    'Guatemala',
    'Honduras',
    'Salvador',
    'Nicaragua',
    'Costa Rica',
    'Panama',
    'Jamaïque',
  ],
  'Moyen-Orient & Afrique du Nord': [
    'Israël',
    'Palestine',
    'Liban',
    'Syrie',
    'Jordanie',
    'Irak',
    'Iran',
    'Turquie',
    'Arabie saoudite',
    'Émirats arabes unis',
    'Qatar',
    'Koweït',
    'Oman',
    'Yémen',
    'Bahreïn',
    'Égypte',
    'Libye',
    'Tunisie',
    'Algérie',
    'Maroc',
  ],
  'Afrique subsaharienne': [
    'Afrique du Sud',
    'Nigeria',
    'Éthiopie',
    'Kenya',
    'Soudan',
    'Soudan du Sud',
    'RDC (Congo-Kinshasa)',
    'Congo',
    'Mali',
    'Burkina Faso',
    'Niger',
    'Tchad',
    'Sénégal',
    "Côte d'Ivoire",
    'Ghana',
    'Cameroun',
    'Guinée',
    'Somalie',
    'Rwanda',
    'Ouganda',
    'Tanzanie',
    'Mozambique',
    'Angola',
    'Zimbabwe',
    'Madagascar',
    'Gabon',
    'Bénin',
    'Togo',
    'Mauritanie',
    'Érythrée',
    'Djibouti',
    'Namibie',
    'Botswana',
    'Zambie',
    'Malawi',
    'Burundi',
    'Centrafrique',
  ],
  'Asie-Pacifique': [
    'Chine',
    'Taïwan',
    'Japon',
    'Corée du Sud',
    'Corée du Nord',
    'Inde',
    'Pakistan',
    'Afghanistan',
    'Bangladesh',
    'Sri Lanka',
    'Népal',
    'Myanmar',
    'Thaïlande',
    'Viêt Nam',
    'Indonésie',
    'Philippines',
    'Malaisie',
    'Singapour',
    'Cambodge',
    'Laos',
    'Mongolie',
    'Kazakhstan',
    'Ouzbékistan',
    'Turkménistan',
    'Kirghizistan',
    'Tadjikistan',
    'Australie',
    'Nouvelle-Zélande',
    'Papouasie-Nouvelle-Guinée',
    'Fidji',
  ],
};

const COUNTRY_TO_REGION = new Map();
for (const [region, countries] of Object.entries(REGION_COUNTRIES)) {
  for (const country of countries) {
    COUNTRY_TO_REGION.set(country, region);
  }
}

export function getCountryRegion(country) {
  return COUNTRY_TO_REGION.get(country) || '';
}

/**
 * Calcule le dictionnaire { pays: nombre_de_sujets } pour une région donnée.
 * Ne retient que les pays appartenant géographiquement à cette région.
 */
export function buildCountryCountsForRegion(clusters, region) {
  if (!region) return null;

  const counts = new Map();
  for (const cluster of clusters || []) {
    const inRegion =
      cluster.primary_region === region ||
      (cluster.regions || []).includes(region);
    if (!inRegion) continue;

    for (const country of cluster.countries || []) {
      if (getCountryRegion(country) !== region) continue;
      counts.set(country, (counts.get(country) || 0) + 1);
    }
  }

  return Object.fromEntries(
    Array.from(counts.entries()).sort(
      (a, b) => b[1] - a[1] || a[0].localeCompare(b[0], 'fr')
    )
  );
}
