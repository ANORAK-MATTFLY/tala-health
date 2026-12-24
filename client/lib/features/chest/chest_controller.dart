import 'package:file_selector/file_selector.dart' show XFile;
import 'package:flutter/foundation.dart';

import '../breast/data/picked_files.dart';
import '../breast/data/tala_api.dart';
import 'chest_analysis.dart';

/// State of the chest CT screen: whether the server can do it, the running analysis, its result or error.
class ChestController extends ChangeNotifier {
  ChestController(this._api);

  final TalaApi _api;

  /// Null until the server has answered.
  bool? installed;
  ChestAnalysis? result;
  TalaApiException? error;
  bool busy = false;

  Future<void> load() async {
    error = null;
    try {
      installed = await _api.chestInstalled();
    } on TalaApiException catch (e) {
      installed = null;
      error = e;
    }
    notifyListeners();
  }

  /// A folder or its files: analysed at once, as there is nothing to arrange first.
  Future<void> analyse(List<XFile> picked) async {
    if (busy || picked.isEmpty) return;
    busy = true;
    error = null;
    result = null;
    notifyListeners();
    try {
      final files = await readPickedFiles(picked, max: TalaApi.maxSlices, maxBytes: TalaApi.maxScanBytes);
      result = await _api.analyzeChest(files);
    } on TalaApiException catch (e) {
      error = TalaApiException(e.message, groupedByReason(e.files));
    } finally {
      busy = false;
      notifyListeners();
    }
  }

  void clear() {
    if (busy) return;
    result = null;
    error = null;
    notifyListeners();
  }
}
