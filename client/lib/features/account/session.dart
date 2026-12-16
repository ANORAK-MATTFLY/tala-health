import 'dart:async';

import 'package:flutter/foundation.dart';

import '../breast/data/tala_api.dart';
import 'account.dart';

/// Who is signed in, and the API client that carries its login.
class Session extends ChangeNotifier {
  Session(this._api) {
    _api.onSessionExpired = _expired;
  }

  TalaApi _api;
  Account? _account;

  /// Why the user is back on the login screen, when they did not ask for it.
  String? notice;

  TalaApi get api => _api;

  /// The person who is signed in; null when signed out.
  Account? get account => _account;

  /// Throws TalaApiException, with a message for the user.
  Future<void> signIn(String name, String pin) => _enter((api) => api.login(name, pin));

  /// Creates this computer's first account (see TalaApi.createFirstAccount) and signs in.
  Future<void> createFirstAccount(String name, String pin) => _enter((api) => api.createFirstAccount(name, pin));

  Future<void> _enter(Future<Account> Function(TalaApi api) login) async {
    final api = _api;
    final account = await login(api);
    if (!identical(api, _api)) return; // the server was changed meanwhile
    _account = account;
    notice = null;
    notifyListeners();
  }

  Future<void> signOut() async {
    final loggedOut = _api.logout();
    _account = null;
    notice = null;
    notifyListeners();
    await loggedOut;
  }

  /// A login is only valid on the server that gave it, so another address means signing in again.
  void useServer(String url) {
    if (url == _api.baseUrl) return;
    final old = _api..onSessionExpired = null;
    unawaited((_account == null ? Future<void>.value() : old.logout()).whenComplete(old.close));
    _api = TalaApi(url)..onSessionExpired = _expired;
    _account = null;
    notice = null;
    notifyListeners();
  }

  void _expired(String message) {
    _account = null;
    notice = message;
    notifyListeners();
  }
}
