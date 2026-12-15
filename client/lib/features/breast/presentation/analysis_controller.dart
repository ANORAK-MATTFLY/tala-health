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

  TalaApi get api => _api;

  set api(TalaApi value) {
    _api = value;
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

  Future<void> analyzeFiles(List<XFile> picked) => _run(() async => _api.analyze(await readPickedFiles(picked)));

  Future<void> runDemoCase(String id) => _run(() => _api.runDemoCase(id));

  void clear() {
    result = null;
    error = null;
    notifyListeners();
  }

  Future<void> _run(Future<Analysis> Function() call) async {
    if (busy) return;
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
