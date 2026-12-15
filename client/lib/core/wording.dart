/// Plain-language French wording for clinicians: natural frequencies ("environ 1 sur 2"), no AI jargon.
/// Mirrors the rules of the web interface so both say exactly the same thing.
library;

/// 0.5 -> 2, 0.1 -> 10: for phrases like "environ 1 cancer sur 2".
int oneIn(double p) {
  final clamped = p < 0.01 ? 0.01 : p;
  final n = (1 / clamped).round();
  return n < 1 ? 1 : n;
}

int per100(double p) => (p * 100).round();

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
