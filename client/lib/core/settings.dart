import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'hospital_server.dart';
import 'local_server.dart';
import 'wording.dart';

/// Where the images are analysed: in this app ([local]), with this computer's own account or the hospital's
/// ([hospitalServer]), or on another computer at [url]. Saved on this computer.
class ServerSettings extends ChangeNotifier {
  ServerSettings(this._prefs, {this.local}) : _url = _prefs.getString(_key) ?? defaultUrl;

  static const defaultUrl = 'http://127.0.0.1:8000';
  static const _key = 'server_url';
  static const _localKey = 'use_local_server';
  static const _hospitalKey = 'hospital_server';
  static const _hospitalCodeKey = 'hospital_server_code';

  /// The server inside this app; null when there is none.
  final LocalServer? local;

  final SharedPreferences _prefs;
  String _url;

  String get url => _url;

  /// Whether to use [local]: by default, unless an address was saved by an earlier version of the app.
  bool get useLocal => local != null && (_prefs.getBool(_localKey) ?? !_prefs.containsKey(_key));

  /// Where [local] checks logins; null when this computer has its own account.
  HospitalServer? get hospitalServer {
    final address = _prefs.getString(_hospitalKey), code = _prefs.getString(_hospitalCodeKey);
    return !useLocal || address == null || code == null ? null : HospitalServer(address, code);
  }

  /// The server to use now; null while [local] is not ready.
  String? get activeUrl => useLocal ? local!.url : _url;

  static Future<ServerSettings> load({LocalServer? local}) async =>
      ServerSettings(await SharedPreferences.getInstance(), local: local);

  /// Accepts "192.168.1.20:8000" or a full URL; returns the normalised URL, or throws FormatException.
  static String normalise(String input) {
    var text = input.trim();
    if (text.isEmpty) throw const FormatException(addressMissing);
    if (!text.startsWith('http://') && !text.startsWith('https://')) text = 'http://$text';
    final uri = Uri.tryParse(text);
    if (uri == null || uri.host.isEmpty) throw const FormatException(addressInvalid);
    return uri.replace(path: '', query: null, fragment: null).toString().replaceAll(RegExp(r'/+$'), '');
  }

  Future<void> setUrl(String input) async {
    _url = normalise(input);
    await _prefs.setString(_key, _url);
    await _prefs.setBool(_localKey, false);
    notifyListeners();
  }

  /// This computer only, with its own account.
  Future<void> setLocal() async {
    await _prefs.remove(_hospitalKey);
    await _prefs.remove(_hospitalCodeKey);
    await _prefs.setBool(_localKey, true);
    notifyListeners();
  }

  Future<void> setHospitalServer(HospitalServer server) async {
    await _prefs.setString(_hospitalKey, server.address);
    await _prefs.setString(_hospitalCodeKey, server.code);
    await _prefs.setBool(_localKey, true);
    notifyListeners();
  }
}
