import 'package:flutter/foundation.dart';
import 'package:shared_preferences/shared_preferences.dart';

/// Where the TALA server runs. Saved on this computer; each hospital points the app at its own server.
class ServerSettings extends ChangeNotifier {
  ServerSettings(this._prefs) : _url = _prefs.getString(_key) ?? defaultUrl;

  static const defaultUrl = 'http://127.0.0.1:8000';
  static const _key = 'server_url';

  final SharedPreferences _prefs;
  String _url;

  String get url => _url;

  static Future<ServerSettings> load() async => ServerSettings(await SharedPreferences.getInstance());

  /// Accepts "192.168.1.20:8000" or a full URL; returns the normalised URL, or throws FormatException.
  static String normalise(String input) {
    var text = input.trim();
    if (text.isEmpty) throw const FormatException("Indiquez l'adresse du serveur.");
    if (!text.startsWith('http://') && !text.startsWith('https://')) text = 'http://$text';
    final uri = Uri.tryParse(text);
    if (uri == null || uri.host.isEmpty) throw const FormatException('Adresse invalide.');
    return uri.replace(path: '', query: null, fragment: null).toString().replaceAll(RegExp(r'/+$'), '');
  }

  Future<void> setUrl(String input) async {
    _url = normalise(input);
    await _prefs.setString(_key, _url);
    notifyListeners();
  }
}
