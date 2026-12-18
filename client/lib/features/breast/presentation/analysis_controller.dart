import 'package:file_selector/file_selector.dart' show XFile;
import 'package:flutter/foundation.dart';

import '../../central/central.dart';
import '../data/picked_files.dart';
import '../data/tala_api.dart';
import '../domain/models.dart';

/// An image put in the place of one view.
class SlotImage {
  SlotImage(this.file, this.info);

  final UploadFile file;
  final InspectedImage info;
}

/// State of the breast screen: the image of each view, demo cases, the running analysis, its result or error.
class AnalysisController extends ChangeNotifier {
  AnalysisController(this._api);

  final TalaApi _api;
  List<DemoCase> cases = const [];
  String? casesError;
  Analysis? result;
  TalaApiException? error;
  bool busy = false;

  /// While the server reads the files dropped or chosen, to say what each one shows.
  bool reading = false;

  /// The image put in the place of each view.
  Map<ViewLabel, SlotImage> slots = const {};

  /// What was dropped but not placed, and why; null when everything found its place.
  String? notice;

  // What the last analysis was given, for the doctor's opinion.
  List<UploadFile> _analysed = const [];
  Map<int, ViewLabel> _labels = const {};

  /// A file in a place its own data contradicts: the analysis would believe the file, so it is moved first.
  bool get misplaced => slots.entries.any((e) => e.value.info.contradicts(e.key));

  bool get canAnalyse => slots.isNotEmpty && !misplaced && !busy && !reading;

  /// The last exam can be completed with the views it lacks, unless it was a demo case.
  bool get canAddViews => result?.demoCase == null && slots.length < ViewLabel.values.length;

  Future<void> loadCases() async {
    try {
      cases = await _api.demoCases();
      casesError = null;
    } on TalaApiException catch (e) {
      cases = const [];
      casesError = e.message;
    }
    notifyListeners();
  }

  /// The hospital's connection to TALA Central; null when it cannot be known now, which changes nothing else.
  CentralState? central;

  Future<void> loadCentral() async {
    try {
      central = await _api.central();
    } on TalaApiException catch (_) {
      central = null;
    }
    notifyListeners();
  }

  /// The doctor's opinion on the result shown. Returns how many images will be sent.
  Future<int> sendFeedback(Map<String, Opinion> opinions, {required bool shareImages}) => _api.sendFeedback(
      result!.exam!, opinions, files: shareImages ? _analysed : const [], labels: shareImages ? _labels : const {});

  /// Puts what was dropped or chosen in its place. One image given for [into] goes there, whatever it is: its slot
  /// then says when the file contradicts it. Several images, or a folder, go each to the view its file names; those
  /// that name none are left out, as a wrong breast would be worse than a question.
  Future<void> place(List<XFile> picked, {ViewLabel? into}) async {
    if (busy || reading || picked.isEmpty) return;
    reading = true;
    notice = null;
    error = null;
    notifyListeners();
    try {
      final files = await readPickedFiles(picked);
      final infos = await _api.inspect(files);
      final placed = {...slots};
      final problems = <FileProblem>[];
      final readable = <SlotImage>[];
      for (var i = 0; i < files.length; i++) {
        infos[i].problem.isEmpty
            ? readable.add(SlotImage(files[i], infos[i]))
            : problems.add(FileProblem(files[i].name, infos[i].problem));
      }
      final unnamed = <String>[], twice = <String>[];
      if (into != null && readable.length == 1) {
        placed[into] = readable.single;
      } else {
        final seen = <ViewLabel>{};
        for (final image in readable) {
          final label = image.info.label;
          if (label == null) {
            unnamed.add(image.file.name);
          } else if (!seen.add(label)) {
            twice.add(image.file.name);
          } else {
            placed[label] = image;
          }
        }
      }
      if (readable.isNotEmpty) _changed(placed);
      notice = _whyNotPlaced(unnamed, twice);
      if (problems.isNotEmpty) {
        error = TalaApiException(
            problems.length == 1 ? 'Un fichier ne peut pas être lu.' : '${problems.length} fichiers ne peuvent pas être lus.',
            problems);
      }
    } on TalaApiException catch (e) {
      error = e;
    } finally {
      reading = false;
      notifyListeners();
    }
  }

  static String? _whyNotPlaced(List<String> unnamed, List<String> twice) {
    String names(List<String> n) => n.map((x) => '« $x »').join(', ');
    return [
      if (unnamed.length == 1) '${names(unnamed)} ne dit pas quelle vue il montre : déposez-le dans sa case.',
      if (unnamed.length > 1) '${names(unnamed)} ne disent pas quelle vue ils montrent : déposez chacun dans sa case.',
      if (twice.isNotEmpty) '${names(twice)} : même vue qu\'une autre image déposée, non placé.',
    ].join('\n').nullIfEmpty;
  }

  /// To the place its file names.
  void move(ViewLabel from, ViewLabel to) {
    final image = slots[from];
    if (image == null || busy || reading) return;
    _changed({...slots}..remove(from)..[to] = image);
    notifyListeners();
  }

  void remove(ViewLabel slot) {
    if (busy || reading) return;
    _changed({...slots}..remove(slot));
    notifyListeners();
  }

  /// A new exam: no image, no result.
  void clear() {
    if (busy || reading) return;
    _changed(const {});
    notifyListeners();
  }

  /// Back to the images of the exam shown, to add the views it lacks.
  void backToViews() {
    result = null;
    notifyListeners();
  }

  /// A result shown next to other images than those it came from would mislead.
  void _changed(Map<ViewLabel, SlotImage> placed) {
    slots = Map.unmodifiable(placed);
    result = null;
    error = null;
    notice = null;
  }

  /// The images in the order of the views, each one named by its place when its file does not say it.
  Future<void> analyse() => _run(() {
        final images = [for (final l in ViewLabel.values) if (slots[l] case final image?) (l, image)];
        _analysed = [for (final (_, image) in images) image.file];
        _labels = {
          for (final (i, (label, image)) in images.indexed)
            if (image.info.label == null) i: label,
        };
        return _api.analyze(_analysed, labels: _labels);
      }, allowed: canAnalyse);

  Future<void> runDemoCase(String id) => _run(() {
        slots = const {};
        notice = null;
        _analysed = const [];
        _labels = const {};
        return _api.runDemoCase(id);
      }, allowed: !busy && !reading);

  Future<void> _run(Future<Analysis> Function() call, {required bool allowed}) async {
    if (!allowed) return;
    busy = true;
    error = null;
    result = null;
    notifyListeners();
    try {
      result = await call();
    } on TalaApiException catch (e) {
      error = e;
    } finally {
      busy = false;
      notifyListeners();
    }
  }
}

extension on String {
  String? get nullIfEmpty => isEmpty ? null : this;
}
