import '../breast/domain/models.dart';

/// The risk that a lung cancer is found within [years] years.
class YearlyRisk {
  const YearlyRisk(this.years, this.risk);

  final int years;
  final double risk; // 0 to 1
}

/// The result of a chest CT scan (backend: ChestAnalysisOut).
class ChestAnalysis {
  ChestAnalysis({
    required this.patient,
    required this.studyDate,
    required this.slices,
    required this.risks,
    required this.warnings,
    required this.problems,
    required this.model,
    required this.population,
  });

  factory ChestAnalysis.fromJson(Map<String, dynamic> j) {
    final patient = j['patient'] as Map<String, dynamic>? ?? const {};
    return ChestAnalysis(
      patient: [patient['name'], patient['number']].whereType<String>().where((s) => s.isNotEmpty).join(' · '),
      studyDate: patient['study_date'] as String? ?? '',
      slices: (j['slices'] as num).toInt(),
      risks: [
        for (final r in j['risks'] as List)
          YearlyRisk(((r as Map)['years'] as num).toInt(), (r['risk'] as num).toDouble()),
      ],
      warnings: List<String>.from(j['warnings'] as List? ?? const []),
      problems: [for (final p in j['problems'] as List? ?? const []) FileProblem.fromJson(p as Map<String, dynamic>)],
      model: j['model'] as String,
      population: j['population'] as String,
    );
  }

  final String patient; // name and number, as the files say; "" when they do not
  final String studyDate, model;
  final int slices;
  final List<YearlyRisk> risks;
  final List<String> warnings;
  final List<FileProblem> problems;

  /// On whom the model was made: always shown with the result.
  final String population;
}

/// A scan can leave out dozens of files for the same reason: said once, with how many.
List<FileProblem> groupedByReason(List<FileProblem> problems) {
  final names = <String, List<String>>{};
  for (final p in problems) {
    (names[p.problem] ??= []).add(p.name);
  }
  return [
    for (final MapEntry(key: reason, value: files) in names.entries)
      FileProblem(files.length == 1 ? files.single : '${files.length} fichiers', reason),
  ];
}
