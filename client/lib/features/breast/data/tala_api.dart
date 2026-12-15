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

/// The server needs to know what these images show (positions in the list that was sent).
class LabelsNeededException extends TalaApiException {
  LabelsNeededException(super.message, this.positions);

  final List<int> positions;
}

/// An image the user picked or dropped.
class UploadFile {
  UploadFile(this.name, this.bytes);

  final String name;
  final List<int> bytes;
}

/// HTTP client for the TALA server's breast API (see docs/architecture.md, "API").
class TalaApi {
  TalaApi(this.baseUrl, {http.Client? client}) : _client = client ?? http.Client();

  static const maxImages = 4;
  static const _timeout = Duration(minutes: 3);

  final String baseUrl;
  final http.Client _client;

  Uri _uri(String path) => Uri.parse('$baseUrl$path');

  Future<bool> isReachable() async {
    try {
      final res = await _client.get(_uri('/api/health')).timeout(const Duration(seconds: 5));
      return res.statusCode == 200;
    } catch (_) {
      return false;
    }
  }

  Future<List<DemoCase>> demoCases() async {
    final body = await _send(() => _client.get(_uri('/api/breast/demo-cases')));
    return [for (final c in body as List) DemoCase.fromJson(c as Map<String, dynamic>)];
  }

  Future<Analysis> runDemoCase(String id) async {
    final body = await _send(() => _client.post(_uri('/api/breast/demo-cases/${Uri.encodeComponent(id)}/analyses')));
    return Analysis.fromJson(body as Map<String, dynamic>);
  }

  /// [labels] names, by position, the images whose file does not say which breast and view it shows.
  Future<Analysis> analyze(List<UploadFile> files, {Map<int, ViewLabel> labels = const {}}) async {
    if (files.isEmpty) throw TalaApiException('Ajoutez au moins une image.');
    if (files.length > maxImages) throw TalaApiException('Importez au plus $maxImages images à la fois.');
    final body = await _send(() async {
      final req = http.MultipartRequest('POST', _uri('/api/breast/analyses'));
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
    if (detail is Map) {
      final needed = detail['labels_needed'] as List?;
      if (needed != null) {
        throw LabelsNeededException(detail['message'] as String? ?? '', [for (final n in needed) n['position'] as int]);
      }
      throw TalaApiException(
        detail['message'] as String? ?? 'Erreur ${res.statusCode}.',
        [for (final f in detail['files'] as List? ?? const []) FileProblem.fromJson(f as Map<String, dynamic>)],
      );
    }
    throw TalaApiException('Le serveur a renvoyé une erreur (${res.statusCode}).');
  }
}
