import 'package:file_selector/file_selector.dart' show XFile;
import 'package:flutter/foundation.dart';

import '../../central/central.dart';
import '../data/picked_files.dart';
import '../data/tala_api.dart';
import '../domain/models.dart';

/// State of the breast screen: demo cases, the running analysis, its result or error.
class AnalysisController extends ChangeNotifier {
  AnalysisController(this._api);

  final TalaApi _api;
  List<DemoCase> cases = const [];
  String? casesError;
  Analysis? result;
  TalaApiException? error;
  bool busy = false;

  /// Images of [files] that the user must name before the analysis can run.
  List<ImageToLabel> toLabel = const [];
  List<UploadFile> files = const [];
  Map<int, ViewLabel> _labels = {};

  /// A view can be added to the last exam, unless it was a demo case or is already full.
  bool get canAddViews => files.isNotEmpty && files.length < TalaApi.maxImages;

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
      result!.exam!, opinions, files: shareImages ? files : const [], labels: shareImages ? _labels : const {});

  /// With [add], the images complete the last exam instead of replacing it.
  Future<void> analyzeFiles(List<XFile> picked, {bool add = false}) => _run(() async {
        final previous = add ? files : const <UploadFile>[];
        if (!add) _forget();
        final all = [...previous, ...await readPickedFiles(picked)];
        final labels = _labels;
        files = all;
        return _api.analyze(all, labels: labels);
      });

  Future<void> submitLabels(Map<int, ViewLabel> labels) => _run(() {
        _labels = {..._labels, ...labels};
        return _api.analyze(files, labels: _labels);
      });

  Future<void> runDemoCase(String id) => _run(() {
        _forget();
        return _api.runDemoCase(id);
      });

  void _forget() {
    files = const [];
    _labels = {};
  }

  void clear() {
    _forget();
    toLabel = const [];
    result = null;
    error = null;
    notifyListeners();
  }

  Future<void> _run(Future<Analysis> Function() call) async {
    if (busy) return;
    busy = true;
    error = null;
    result = null;
    toLabel = const [];
    notifyListeners();
    try {
      result = await call();
    } on LabelsNeededException catch (e) {
      toLabel = e.images;
    } on TalaApiException catch (e) {
      error = e;
    } finally {
      busy = false;
      notifyListeners();
    }
  }
}
