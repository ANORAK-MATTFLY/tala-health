import 'dart:async';

import 'package:flutter/foundation.dart';

import '../breast/data/tala_api.dart';

/// Which hospital is signed in, and the API client that carries its login.
class Session extends ChangeNotifier {
  Session(this._api) {
    _api.onSessionExpired = _expired;
  }

  TalaApi _api;
  String? _hospital;

  /// Why the user is back on the login screen, when they did not ask for it.
  String? notice;

  TalaApi get api => _api;

  /// Name of the signed-in hospital; null when signed out.
  String? get hospital => _hospital;

  /// Throws TalaApiException, with a message for the user.
  Future<void> signIn(String hospital, String pin) => _enter((api) => api.login(hospital, pin));

  /// Creates this computer's account (see TalaApi.createAccount) and signs in.
  Future<void> createAccount(String hospital, String pin) => _enter((api) => api.createAccount(hospital, pin));

  Future<void> _enter(Future<String> Function(TalaApi api) login) async {
    final api = _api;
    final name = await login(api);
    if (!identical(api, _api)) return; // the server was changed meanwhile
    _hospital = name;
    notice = null;
    notifyListeners();
  }

  Future<void> signOut() async {
    final loggedOut = _api.logout();
    _hospital = null;
    notice = null;
    notifyListeners();
    await loggedOut;
  }

  /// A login is only valid on the server that gave it, so another address means signing in again.
  void useServer(String url) {
    if (url == _api.baseUrl) return;
    final old = _api..onSessionExpired = null;
    unawaited((_hospital == null ? Future<void>.value() : old.logout()).whenComplete(old.close));
    _api = TalaApi(url)..onSessionExpired = _expired;
    _hospital = null;
    notice = null;
    notifyListeners();
  }

  void _expired(String message) {
    _hospital = null;
    notice = message;
    notifyListeners();
  }
}
