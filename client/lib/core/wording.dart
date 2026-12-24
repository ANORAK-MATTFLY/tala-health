/// Plain-language French wording for clinicians: natural frequencies ("environ 1 sur 2"), no AI jargon.
library;

/// 0.5 -> 2, 0.1 -> 10: for phrases like "environ 1 cancer sur 2".
int oneIn(double p) {
  final clamped = p < 0.01 ? 0.01 : p;
  final n = (1 / clamped).round();
  return n < 1 ? 1 : n;
}

int per100(double p) => (p * 100).round();

/// 0.136 -> "14 sur 100"; 0.004 -> "moins de 1 sur 100".
String riskIn100(double p) => p < 0.01 ? 'moins de 1 sur 100' : '${per100(p)} sur 100';

/// The same inside "Sur 100 personnes, ... un cancer".
String peopleIn100(double p) => switch (per100(p)) {
      _ when p < 0.01 => "moins d'une a eu",
      1 => 'environ 1 a eu',
      final n => 'environ $n ont eu',
    };

/// Percentages are rounded to the nearest 5 % to avoid false precision.
int roundTo5(double p) => ((p * 20).round()) * 5;

/// French decimal comma: 0.783 -> "0,783".
String decimal(double v, [int digits = 2]) => v.toStringAsFixed(digits).replaceAll('.', ',');

/// How clear-cut a result is: distance of the score from the alert threshold.
String strength(double score, double threshold) {
  final r = score / threshold;
  if (r >= 1.5) return "Signal nettement au-dessus du seuil d'alerte";
  if (r >= 1) return "Signal juste au-dessus du seuil d'alerte : cas limite";
  if (r >= 0.75) return "Signal juste en dessous du seuil d'alerte : cas limite";
  return "Signal nettement en dessous du seuil d'alerte";
}

/// Position on a 0–1 gauge where the alert threshold sits in the middle.
double gaugeLevel(double score, double threshold) {
  final pos = score <= threshold
      ? (score / threshold) * 0.5
      : 0.5 + ((score - threshold) / (1 - threshold)).clamp(0.0, 1.0) * 0.5;
  return pos.clamp(0.02, 1.0);
}

/// "1 sein sur 2" when the study had about half cancers, else "N seins sur 100".
String prevalencePhrase(double prevalence) =>
    prevalence >= 0.45 && prevalence <= 0.55 ? '1 sein sur 2' : '${per100(prevalence)} seins sur 100';

/// "2026-12-17" -> "17/12/2026"; "" stays "".
String frenchDate(String iso) {
  final date = DateTime.tryParse(iso)?.toLocal();
  if (date == null) return '';
  String two(int n) => n.toString().padLeft(2, '0');
  return '${two(date.day)}/${two(date.month)}/${date.year}';
}

/// A breast's outcome, in the list of past exams (backend: Outcome).
String outcomeName(String outcome) => switch (outcome) {
      'suspicious' => 'image suspecte',
      'no_sign' => 'pas de signe suspect',
      _ => 'examen incomplet',
    };

String sideName(String side) => switch (side) { 'R' => 'droit', 'L' => 'gauche', _ => side };

const truthLabel = {
  'Malignant': 'Cancer (biopsie)',
  'Benign': 'Lésion bénigne (biopsie)',
  'Normal': 'Aucune anomalie',
};

String abnormalityName(String a) => switch (a) {
      'mass' => 'masse',
      'calcification' => 'calcifications',
      'both' => 'masse et calcifications',
      _ => '',
    };

/// French thousands separator: 2601 -> "2 601" (non-breaking space).
String thousands(int n) => n.toString().replaceAllMapped(RegExp(r'\B(?=(\d{3})+$)'), (_) => '\u00A0');

// Sentences said in several places.
const addressMissing = "Indiquez l'adresse du serveur.";
const addressInvalid = 'Adresse invalide.';
const notATalaServer = "Ce serveur n'a pas répondu comme un serveur TALA.";
const pinAgain = 'Le même code PIN, encore une fois';
const pinsDiffer = 'Les deux codes PIN sont différents.';

/// Creating one's own account (backend: accounts.service.register).
const firstAccount = 'Bienvenue. Créez votre compte. Vous serez administrateur : vous pourrez ensuite ajouter vos collègues.';
const newAccount = "Créez votre compte de médecin. C'est possible quand votre hôpital a une licence TALA Health en cours. "
    'Le tout premier compte est celui d\'un administrateur.';

/// After a rate of the study: "85 % des seins...".
const similarBreasts = 'des seins ayant un résultat semblable avaient un cancer';
const similarViews = 'des vues ayant un résultat semblable montraient un sein atteint de cancer';
