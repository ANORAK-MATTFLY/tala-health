import 'package:file_selector/file_selector.dart' show XFile;
import 'package:flutter/foundation.dart';

import '../data/picked_files.dart';
import '../data/tala_api.dart';
import '../domain/models.dart';

/// State of the breast screen: demo cases, the running analysis, its result or error.
class AnalysisController extends ChangeNotifier {
  AnalysisController(this._api);

  TalaApi _api;
  List<DemoCase> cases = const [];
  String? casesError;
  Analysis? result;
  TalaApiException? error;
  bool busy = false;

  /// Positions in [files] that the user must name before the analysis can run.
  List<int> toLabel = const [];
  List<UploadFile> files = const [];
  Map<int, ViewLabel> _labels = {};

  /// A view can be added to the last exam, unless it was a demo case or is already full.
  bool get canAddViews => files.isNotEmpty && files.length < TalaApi.maxImages;

  TalaApi get api => _api;

  set api(TalaApi value) {
    _api = value;
    _forget();
    result = null;
    error = null;
    loadCases();
  }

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
      toLabel = e.positions;
    } on TalaApiException catch (e) {
      error = e;
    } finally {
      busy = false;
      notifyListeners();
    }
  }
}
