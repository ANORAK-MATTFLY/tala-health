import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../domain/models.dart';

/// An error to show to the user, in French, with per-file reasons when the server gives them.
class TalaApiException implements Exception {
  TalaApiException(this.message, [this.files = const []]);

  final String message;
  final List<FileProblem> files;

  @override
  String toString() => message;
}

/// The server needs to know what these images show.
class LabelsNeededException extends TalaApiException {
  LabelsNeededException(super.message, this.images);

  final List<ImageToLabel> images;
}

/// An image the user picked or dropped.
class UploadFile {
  UploadFile(this.name, this.bytes);

  final String name;
  final List<int> bytes;
}

/// HTTP client for the TALA server (see docs/architecture.md, "API").
class TalaApi {
  TalaApi(this.baseUrl, {http.Client? client}) : _client = client ?? http.Client();

  static const maxImages = 4;
  static const _timeout = Duration(minutes: 3);

  final String baseUrl;
  final http.Client _client;
  String? _token; // kept in memory only: closing the app signs out

  /// Called when the server no longer accepts our login.
  void Function(String message)? onSessionExpired;

  Map<String, String> get _auth => {if (_token != null) 'Authorization': 'Bearer $_token'};

  Uri _uri(String path) => Uri.parse('$baseUrl$path');

  /// Ends its connections: it cannot be used afterwards.
  void close() => _client.close();

  /// Null when a TALA server answers and accepts this address; otherwise what is wrong, for the user.
  Future<String?> problem() async {
    const noAnswer = 'Aucun serveur TALA ne répond à cette adresse.';
    try {
      final res = await _client.get(_uri('/api/health')).timeout(const Duration(seconds: 5));
      final body = jsonDecode(utf8.decode(res.bodyBytes));
      if (body case {'status': 'ok'}) return null;
      if (body case {'detail': {'message': final String message}}) return message;
      return noAnswer;
    } on Exception catch (_) {
      return noAnswer;
    }
  }

  /// Signs in and returns the hospital's name as registered (capitals and accents may differ from [hospital]).
  Future<String> login(String hospital, String pin) => _enter('/api/auth/login', hospital, pin);

  /// Creates this computer's account and signs in. Only for the server inside the app, before it has an account.
  Future<String> createAccount(String hospital, String pin) => _enter('/api/auth/setup', hospital, pin);

  Future<String> _enter(String path, String hospital, String pin) async {
    _token = null;
    final body = await _send(() => _client.post(
          _uri(path),
          headers: {'Content-Type': 'application/json'},
          body: jsonEncode({'name': hospital, 'password': pin}),
        ));
    if (body case {'token': final String token, 'hospital': {'name': final String name}}) {
      _token = token;
      return name;
    }
    throw TalaApiException("Ce serveur n'a pas répondu comme un serveur TALA.");
  }

  /// Signs out at once here; the server is told if it can be reached, otherwise the login expires by itself.
  Future<void> logout() async {
    final headers = _auth;
    _token = null;
    try {
      await _client.post(_uri('/api/auth/logout'), headers: headers).timeout(const Duration(seconds: 5));
    } on Exception catch (_) {}
  }

  Future<List<DemoCase>> demoCases() async {
    final body = await _send(() => _client.get(_uri('/api/breast/demo-cases'), headers: _auth));
    return [for (final c in body as List) DemoCase.fromJson(c as Map<String, dynamic>)];
  }

  Future<Analysis> runDemoCase(String id) async {
    final body = await _send(
        () => _client.post(_uri('/api/breast/demo-cases/${Uri.encodeComponent(id)}/analyses'), headers: _auth));
    return Analysis.fromJson(body as Map<String, dynamic>);
  }

  /// [labels] names, by position, the images whose file does not say which breast and view it shows.
  Future<Analysis> analyze(List<UploadFile> files, {Map<int, ViewLabel> labels = const {}}) async {
    if (files.isEmpty) throw TalaApiException('Ajoutez au moins une image.');
    if (files.length > maxImages) throw TalaApiException('Importez au plus $maxImages images à la fois.');
    final body = await _send(() async {
      final req = http.MultipartRequest('POST', _uri('/api/breast/analyses'))..headers.addAll(_auth);
      for (final f in files) {
        req.files.add(http.MultipartFile.fromBytes('files', f.bytes, filename: f.name));
      }
      if (labels.isNotEmpty) {
        req.fields['labels'] = jsonEncode({
          for (final MapEntry(:key, :value) in labels.entries) '$key': {'side': value.side, 'view': value.view},
        });
      }
      return http.Response.fromStream(await _client.send(req));
    });
    return Analysis.fromJson(body as Map<String, dynamic>);
  }

  Future<Object?> _send(Future<http.Response> Function() request) async {
    final token = _token;
    http.Response res;
    try {
      res = await request().timeout(_timeout);
    } on SocketException {
      throw TalaApiException("Impossible de joindre le serveur TALA ($baseUrl). "
          "Vérifiez qu'il est démarré et que l'adresse dans les réglages est la bonne.");
    } on http.ClientException {
      throw TalaApiException('Impossible de joindre le serveur TALA ($baseUrl).');
    } on Exception {
      throw TalaApiException("Le serveur TALA n'a pas répondu à temps.");
    }
    Object? body;
    try {
      body = jsonDecode(utf8.decode(res.bodyBytes));
    } on FormatException {
      body = null;
    }
    if (res.statusCode >= 200 && res.statusCode < 300) return body;
    final detail = body is Map ? body['detail'] : null;
    // Not for a wrong PIN (no token), nor for a late answer to an earlier login.
    if (res.statusCode == 401 && token != null && token == _token) {
      _token = null;
      onSessionExpired?.call(detail is Map ? detail['message'] as String? ?? '' : '');
    }
    if (detail is Map) {
      final needed = detail['labels_needed'] as List?;
      if (needed != null) {
        throw LabelsNeededException(detail['message'] as String? ?? '', 
            [for (final n in needed) ImageToLabel.fromJson(n as Map<String, dynamic>)]);
      }
      throw TalaApiException(
        detail['message'] as String? ?? 'Erreur ${res.statusCode}.',
        [for (final f in detail['files'] as List? ?? const []) FileProblem.fromJson(f as Map<String, dynamic>)],
      );
    }
    throw TalaApiException('Le serveur a renvoyé une erreur (${res.statusCode}).');
  }
}
