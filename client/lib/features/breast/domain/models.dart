/// Results of a breast analysis, as returned by the TALA server (backend/src/tala/api/schemas.py).
library;

import 'dart:convert';
import 'dart:typed_data';

import '../../../core/wording.dart';

double _d(Object? v) => (v as num?)?.toDouble() ?? 0;
double? _dn(Object? v) => (v as num?)?.toDouble();

/// "data:image/png;base64,..." -> bytes.
Uint8List decodeDataUrl(String url) => base64Decode(url.substring(url.indexOf(',') + 1));

class ViewResult {
  ViewResult({
    required this.name,
    required this.view,
    required this.side,
    required this.kind,
    required this.warnings,
    required this.cancer,
    required this.mass,
    required this.calcification,
    required this.cancerRateInStudy,
    required this.image,
    required this.overlay,
  });

  factory ViewResult.fromJson(Map<String, dynamic> j) => ViewResult(
        name: j['name'] as String,
        view: j['view'] as String? ?? '',
        side: j['side'] as String? ?? '',
        kind: j['kind'] as String? ?? 'dicom',
        warnings: List<String>.from(j['warnings'] as List? ?? const []),
        cancer: _d(j['cancer']),
        mass: _d(j['mass']),
        calcification: _d(j['calcification']),
        cancerRateInStudy: _dn(j['cancer_rate_in_study']),
        image: decodeDataUrl(j['image'] as String),
        overlay: decodeDataUrl(j['overlay'] as String),
      );

  final String name, side, kind;
  final String view; // 'R CC', 'L MLO'...
  final List<String> warnings;
  final double cancer, mass, calcification;
  final double? cancerRateInStudy;
  final Uint8List image, overlay;
}

/// What the server concludes for a breast (backend: Outcome).
enum Outcome {
  suspicious,
  noSign,

  /// Nothing suspicious, but without both views of the breast that is not a result.
  incomplete;

  static Outcome parse(String value) =>
      switch (value) { 'suspicious' => suspicious, 'no_sign' => noSign, _ => incomplete };
}

class BreastResult {
  BreastResult({
    required this.side,
    required this.views,
    required this.score,
    required this.flagged,
    required this.outcome,
    required this.names,
    required this.cancerRateInStudy,
  });

  factory BreastResult.fromJson(Map<String, dynamic> j) => BreastResult(
        side: j['side'] as String? ?? '',
        views: (j['views'] as num).toInt(),
        score: _d(j['score']),
        flagged: j['flagged'] as bool,
        outcome: Outcome.parse(j['outcome'] as String),
        names: List<String>.from(j['names'] as List? ?? const []),
        cancerRateInStudy: _dn(j['cancer_rate_in_study']),
      );

  final String side;
  final int views;
  final double score;
  final bool flagged;
  final Outcome outcome;
  final List<String> names;
  final double? cancerRateInStudy;
}

/// How the model performed in its evaluation: drives every "sur 100" figure in the interface.
class Evaluation {
  Evaluation({
    required this.threshold,
    required this.sensitivity,
    required this.specificity,
    required this.flaggedBenign,
    required this.aucVsNormal,
    required this.aucVsBenign,
    required this.dataset,
    required this.patients,
    required this.africanPatients,
    required this.counts,
    required this.studyPrevalence,
    required this.viewsDisagree,
  });

  factory Evaluation.fromJson(Map<String, dynamic> j) => Evaluation(
        threshold: _d(j['threshold']),
        sensitivity: _d(j['sensitivity']),
        specificity: _d(j['specificity']),
        flaggedBenign: _d(j['flagged_benign']),
        aucVsNormal: _d(j['auc_malignant_vs_normal']),
        aucVsBenign: _d(j['auc_malignant_vs_benign']),
        dataset: j['dataset'] as String? ?? '',
        patients: j['patients'] as String? ?? 'base publique CMMD, patientes chinoises',
        africanPatients: j['african_patients'] as bool? ?? false,
        counts: (j['n'] as Map? ?? const {}).map((k, v) => MapEntry(k as String, (v as num).toInt())),
        studyPrevalence: _dn(j['study_prevalence']),
        viewsDisagree: _dn(j['views_disagree']),
      );

  final double threshold, sensitivity, specificity, flaggedBenign, aucVsNormal, aucVsBenign;
  final String dataset;

  /// Who the model was measured on, such as "patientes chinoises", and whether they were African.
  final String patients;
  final bool africanPatients;
  final Map<String, int> counts;
  final double? studyPrevalence;

  /// Share of cancers that one view showed as suspicious and the other did not.
  final double? viewsDisagree;

  int get totalBreasts => counts.values.fold(0, (a, b) => a + b);
}

class Truth {
  Truth({required this.label, required this.side, required this.age, required this.abnormality});

  factory Truth.fromJson(Map<String, dynamic> j) => Truth(
        label: j['label'] as String,
        side: j['side'] as String,
        age: (j['age'] as num).toInt(),
        abnormality: j['abnormality'] as String? ?? '',
      );

  final String label, side, abnormality;
  final int age;

  bool get isCancer => label == 'Malignant';
}

class DemoCase {
  DemoCase({required this.id, required this.title, required this.subtitle, required this.source, this.truth});

  factory DemoCase.fromJson(Map<String, dynamic> j) => DemoCase(
        id: j['id'] as String,
        title: j['title'] as String,
        subtitle: j['subtitle'] as String? ?? '',
        source: j['source'] as String? ?? '',
        truth: j['truth'] == null ? null : Truth.fromJson(j['truth'] as Map<String, dynamic>),
      );

  final String id, title, subtitle, source;
  final Truth? truth;
}

/// Which breast and view an image shows, chosen by the user when the file does not say.
enum ViewLabel {
  rightCc('R', 'CC', 'Sein droit, de face (CC)'),
  rightMlo('R', 'MLO', 'Sein droit, oblique (MLO)'),
  leftCc('L', 'CC', 'Sein gauche, de face (CC)'),
  leftMlo('L', 'MLO', 'Sein gauche, oblique (MLO)');

  const ViewLabel(this.side, this.view, this.text);

  final String side, view, text;

  /// "sein droit, de face (CC)": [text] inside a sentence.
  String get inSentence => text[0].toLowerCase() + text.substring(1);

  /// 'R' and 'CC' -> rightCc; null when either is unknown.
  static ViewLabel? of(String side, String view) =>
      values.where((l) => l.side == side && l.view == view).firstOrNull;
}

/// What a file shows, read by the server before any analysis (backend: presenters.inspection).
class InspectedImage {
  InspectedImage({required this.name, this.side = '', this.view = '', this.dicom = false, this.preview, this.problem = ''});

  factory InspectedImage.fromJson(Map<String, dynamic> j) => InspectedImage(
        name: j['name'] as String? ?? '',
        side: j['side'] as String? ?? '',
        view: j['view'] as String? ?? '',
        dicom: j['kind'] == 'dicom',
        preview: (j['preview'] as String? ?? '').isEmpty ? null : decodeDataUrl(j['preview'] as String),
        problem: j['problem'] as String? ?? '',
      );

  final String name;
  final String side, view; // as the file says: 'R' or 'L', 'CC' or 'MLO'; '' when it does not
  final bool dicom;
  final Uint8List? preview;
  final String problem; // why it cannot be read, else ''

  /// Its place, when the file says both the breast and the view.
  ViewLabel? get label => ViewLabel.of(side, view);

  /// Whether the file says something else than [slot]: the file is what the analysis believes.
  bool contradicts(ViewLabel slot) => (side.isNotEmpty && side != slot.side) || (view.isNotEmpty && view != slot.view);
}

/// An image whose view, and perhaps breast, the user must name.
class ImageToLabel {
  ImageToLabel({required this.position, required this.name, required this.side, required this.preview});

  factory ImageToLabel.fromJson(Map<String, dynamic> j) => ImageToLabel(
        position: j['position'] as int,
        name: j['name'] as String? ?? '',
        side: j['side'] as String? ?? '',
        preview: j['preview'] == null ? null : decodeDataUrl(j['preview'] as String),
      );

  final int position; // in the files sent
  final String name;
  final String side; // 'R' or 'L' when the file says it, else ''
  final Uint8List? preview;

  /// Only the breast the file names, when it does: the server would keep that one.
  Iterable<ViewLabel> get choices => ViewLabel.values.where((l) => side.isEmpty || l.side == side);
}

class FileProblem {
  FileProblem(this.name, this.problem);

  factory FileProblem.fromJson(Map<String, dynamic> j) =>
      FileProblem(j['name'] as String? ?? '', j['problem'] as String? ?? '');

  final String name, problem;
}

/// Who an exam is about, as the files say or a doctor typed it. Never sent to TALA Central.
class PatientDetails {
  const PatientDetails({this.name = '', this.number = '', this.birthDate = ''});

  factory PatientDetails.fromJson(Map<String, dynamic>? j) => PatientDetails(
        name: j?['name'] as String? ?? '',
        number: j?['number'] as String? ?? '',
        birthDate: j?['birth_date'] as String? ?? '',
      );

  final String name, number;

  /// 1971-03-02, or empty.
  final String birthDate;

  bool get known => name.isNotEmpty || number.isNotEmpty;

  Map<String, String> toJson() => {'name': name, 'number': number, 'birth_date': birthDate};

  /// "Espérance Mbuyi · n° 12 · née le 02/03/1971".
  String get label => [
        if (name.isNotEmpty) name,
        if (number.isNotEmpty) 'n° $number',
        if (birthDate.isNotEmpty) 'née le ${frenchDate(birthDate)}',
      ].join(' · ');
}

class Analysis {
  Analysis({
    required this.views,
    required this.breasts,
    required this.problems,
    required this.evaluation,
    required this.model,
    this.demoCase,
    this.exam,
    this.patient = const PatientDetails(),
    this.saved = false,
  });

  factory Analysis.fromJson(Map<String, dynamic> j) => Analysis(
        views: [for (final r in j['results'] as List) ViewResult.fromJson(r as Map<String, dynamic>)],
        breasts: [for (final b in j['breasts'] as List) BreastResult.fromJson(b as Map<String, dynamic>)],
        problems: [for (final p in j['problems'] as List? ?? const []) FileProblem.fromJson(p as Map<String, dynamic>)],
        evaluation: Evaluation.fromJson(j['evaluation'] as Map<String, dynamic>),
        model: j['model'] as String? ?? '',
        demoCase: j['case'] == null ? null : DemoCase.fromJson(j['case'] as Map<String, dynamic>),
        exam: j['exam'] as String?,
        patient: PatientDetails.fromJson(j['patient'] as Map<String, dynamic>?),
        saved: j['saved'] as bool? ?? false,
      );

  final List<ViewResult> views;
  final List<BreastResult> breasts;
  final List<FileProblem> problems;
  final Evaluation evaluation;
  final String model;
  final DemoCase? demoCase;

  /// Its identifier, to give an opinion on it; null for a demo case.
  final String? exam;

  /// As the files say; a doctor may complete it in the history.
  final PatientDetails patient;

  /// Kept in this computer's history.
  final bool saved;

  /// What a complete exam still needs: both views of both breasts.
  List<ViewLabel> get missingViews {
    final shown = {for (final v in views) v.view};
    return [for (final l in ViewLabel.values) if (!shown.contains('${l.side} ${l.view}')) l];
  }
}
