/// The history of exams on this computer, as the server keeps it (backend/src/tala/exams). Images are never kept.
library;

import '../breast/domain/models.dart';

/// An exam in the list.
class ExamSummary {
  ExamSummary.fromJson(Map<String, dynamic> j)
    : id = j['id'] as String,
      reference = j['reference'] as String,
      at = j['at'] as String,
      analysedBy = j['analysed_by'] as String? ?? '',
      patient = PatientDetails.fromJson(j['patient'] as Map<String, dynamic>?),
      outcomes = [for (final b in j['breasts'] as List? ?? const []) (b['side'] as String, b['outcome'] as String)];

  final String id, reference, at, analysedBy;
  final PatientDetails patient;

  /// Side and outcome of each breast: ('R', 'suspicious').
  final List<(String, String)> outcomes;

  bool get suspicious => outcomes.any((o) => o.$2 == 'suspicious');
}

class ExamPage {
  ExamPage.fromJson(Map<String, dynamic> j)
    : exams = [for (final e in j['exams'] as List) ExamSummary.fromJson(e as Map<String, dynamic>)],
      next = j['next'] as int?,
      onlyHere = j['only_here'] as String?;

  final List<ExamSummary> exams;

  /// The hospital server did not answer: only this computer's exams. Says so, in French.
  final String? onlyHere;

  /// Where the next page starts; null when there is no more.
  final int? next;
}

/// The scores of one view, as kept.
class StoredView {
  StoredView.fromJson(Map<String, dynamic> j)
    : name = j['name'] as String? ?? '',
      view = j['view'] as String? ?? '',
      cancer = (j['cancer'] as num).toDouble(),
      mass = (j['mass'] as num? ?? 0).toDouble(),
      calcification = (j['calcification'] as num? ?? 0).toDouble(),
      warnings = List<String>.from(j['warnings'] as List? ?? const []);

  final String name, view;
  final double cancer, mass, calcification;
  final List<String> warnings;
}

/// An exam opened: its result as it was given, never changed.
class StoredExam {
  StoredExam.fromJson(Map<String, dynamic> j)
    : summary = ExamSummary.fromJson(j),
      breasts = [for (final b in j['breasts'] as List) BreastResult.fromJson(b as Map<String, dynamic>)],
      views = [for (final v in j['views'] as List) StoredView.fromJson(v as Map<String, dynamic>)],
      problems = [for (final p in j['problems'] as List? ?? const []) FileProblem.fromJson(p as Map<String, dynamic>)],
      evaluation = Evaluation.fromJson(j['evaluation'] as Map<String, dynamic>),
      model = j['model'] as String? ?? '',
      modelVersion = j['model_version'] as String? ?? '';

  final ExamSummary summary;
  final List<BreastResult> breasts;
  final List<StoredView> views;
  final List<FileProblem> problems;
  final Evaluation evaluation;
  final String model, modelVersion;
}
