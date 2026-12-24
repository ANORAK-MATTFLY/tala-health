import 'dart:convert';
import 'dart:io';

import 'package:http/http.dart' as http;

import '../../../core/wording.dart';
import '../../account/account.dart';
import '../../central/central.dart';
import '../../chest/chest_analysis.dart';
import '../../history/history.dart';
import '../../updates/update_card.dart';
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

  // The server's own limits for a chest CT scan (backend: api/settings.py), and a little more than it waits (api/queue.py).
  static const maxSlices = 1500, maxScanBytes = 600 * 1024 * 1024;
  static const _scanTimeout = Duration(minutes: 16);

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

  /// Signs in. The name comes back as registered: capitals and accents may differ from [name].
  Future<Account> login(String name, String pin) => _enter('/api/auth/login', name, pin);

  /// Creates one's own account and signs in. The first account is an administrator; the next ones are doctors, only if
  /// the hospital has a licence. The server says why when it refuses.
  Future<Account> register(String name, String pin) => _enter('/api/auth/register', name, pin);

  Future<Account> _enter(String path, String name, String pin) async {
    _token = null;
    final body = await _sendJson('POST', path, {'name': name, 'password': pin});
    if (body case {'token': final String token, 'account': final Map<String, dynamic> account}) {
      _token = token;
      return Account.fromJson(account);
    }
    throw TalaApiException(notATalaServer);
  }

  /// Signs out at once here; the server is told if it can be reached, otherwise the login expires by itself.
  Future<void> logout() async {
    final headers = _auth;
    _token = null;
    try {
      await _client.post(_uri('/api/auth/logout'), headers: headers).timeout(const Duration(seconds: 5));
    } on Exception catch (_) {}
  }

  Future<void> changeOwnPin(String current, String pin) =>
      _sendJson('POST', '/api/auth/pin', {'current': current, 'new': pin});

  // For administrators.

  Future<List<ManagedAccount>> accounts() async => [
        for (final a in await _sendJson('GET', '/api/accounts') as List)
          ManagedAccount.fromJson(a as Map<String, dynamic>),
      ];

  Future<void> addAccount(String name, String pin, Role role) =>
      _sendJson('POST', '/api/accounts', {'name': name, 'password': pin, 'role': role.name});

  Future<void> changeAccount(int id, {String? pin, Role? role, bool? active}) =>
      _sendJson('PATCH', '/api/accounts/$id', {'password': ?pin, 'role': ?role?.name, 'active': ?active});

  /// The access log, newest first.
  Future<List<LogEntry>> log() async => [
        for (final e in await _sendJson('GET', '/api/events') as List) LogEntry.fromJson(e as Map<String, dynamic>),
      ];

  // TALA Central.

  Future<CentralState> central() => _central('GET');

  Future<CentralState> connectCentral(String address, String code) => _central('POST', {'address': address, 'code': code});

  /// `images_accepted` or `licence`.
  Future<CentralState> changeCentral(Map<String, Object> change) => _central('PATCH', change);

  Future<CentralState> disconnectCentral() => _central('DELETE');

  Future<CentralState> _central(String method, [Object? data]) async {
    final body = await _sendJson(method, '/api/central', data);
    if (body is Map<String, dynamic>) return CentralState.fromJson(body);
    throw TalaApiException(notATalaServer);
  }

  /// The doctor's opinions, by side. With [files], anonymised copies of the images too; returns how many.
  Future<int> sendFeedback(String exam, Map<String, Opinion> opinions,
      {List<UploadFile> files = const [], Map<int, ViewLabel> labels = const {}}) async {
    final body = await _send(() async {
      final req = _upload('/api/breast/feedback', files, labels)
        ..fields['exam'] = exam
        ..fields['opinions'] = jsonEncode(opinions);
      return http.Response.fromStream(await _client.send(req));
    });
    return (body as Map<String, dynamic>)['images'] as int;
  }

  // The history of exams on this computer.

  /// Newest first. [from]: the `next` of the page before.
  /// [missing]: only the exams of the study whose outcome is missing.
  Future<ExamPage> exams({String words = '', int from = 0, bool missing = false}) async => ExamPage.fromJson(
      await _sendJson('GET', '/api/breast/exams?q=${Uri.encodeQueryComponent(words)}&from=$from${missing ? '&missing=1' : ''}')
          as Map<String, dynamic>);

  /// What each breast of an exam of the study turned out to be, {'breasts': {'L': 'cancer'}}, or why it is left out,
  /// {'excluded': '...'}.
  Future<Map<String, Object?>> setOutcome(String exam, Map<String, Object?> outcome) async => Map<String, Object?>.from(
      ((await _sendJson('PUT', '/api/breast/exams/${Uri.encodeComponent(exam)}/outcome', outcome)) as Map<String, dynamic>)['outcome']
          as Map);

  Future<StoredExam> openExam(String id) async =>
      StoredExam.fromJson(await _sendJson('GET', '/api/breast/exams/${Uri.encodeComponent(id)}') as Map<String, dynamic>);

  Future<PatientDetails> setPatient(String exam, PatientDetails patient) async => PatientDetails.fromJson(
      (await _sendJson('PATCH', '/api/breast/exams/${Uri.encodeComponent(exam)}', {'patient': patient.toJson()})
          as Map<String, dynamic>)['patient'] as Map<String, dynamic>);

  /// For administrators.
  Future<void> deleteExam(String id) => _sendJson('DELETE', '/api/breast/exams/${Uri.encodeComponent(id)}');

  /// For administrators: every exam analysed before [day]. Returns how many.
  Future<int> deleteExamsBefore(DateTime day) async => ((await _sendJson('POST', '/api/breast/exams/deletion',
          {'before': '${day.year}-${day.month.toString().padLeft(2, '0')}-${day.day.toString().padLeft(2, '0')}'}))
      as Map<String, dynamic>)['deleted'] as int;

  // Updates, from the server inside the app.

  Future<UpdateState> update() => _update('GET', '');

  /// For administrators: lets every computer of the hospital install it.
  Future<UpdateState> approveUpdate() => _update('POST', '/approval', const {'what': 'app'});

  /// The same for a new model, which is allowed separately.
  Future<UpdateState> approveModel() => _update('POST', '/approval', const {'what': 'model'});

  /// Brings the installer to this computer, in the background.
  Future<UpdateState> prepareUpdate() => _update('POST', '/preparation');

  /// Where the installer is, checked again.
  Future<String> updateInstaller() async =>
      (await _sendJson('POST', '/api/updates/installer', const {}) as Map<String, dynamic>)['path'] as String;

  Future<UpdateState> _update(String method, String what, [Map<String, String> data = const {}]) async {
    final body = await _sendJson(method, '/api/updates$what', method == 'GET' ? null : data);
    if (body is Map<String, dynamic>) return UpdateState.fromJson(body);
    throw TalaApiException(notATalaServer);
  }

  http.MultipartRequest _upload(String path, List<UploadFile> files, Map<int, ViewLabel> labels) {
    final req = http.MultipartRequest('POST', _uri(path))..headers.addAll(_auth);
    for (final f in files) {
      req.files.add(http.MultipartFile.fromBytes('files', f.bytes, filename: f.name));
    }
    if (labels.isNotEmpty) {
      req.fields['labels'] = jsonEncode({
        for (final MapEntry(:key, :value) in labels.entries) '$key': {'side': value.side, 'view': value.view},
      });
    }
    return req;
  }

  Future<Object?> _sendJson(String method, String path, [Object? data]) => _send(() async {
        final request = http.Request(method, _uri(path))..headers.addAll(_auth);
        if (data != null) {
          request
            ..headers['Content-Type'] = 'application/json'
            ..body = jsonEncode(data);
        }
        return http.Response.fromStream(await _client.send(request));
      });

  Future<List<DemoCase>> demoCases() async {
    final body = await _send(() => _client.get(_uri('/api/breast/demo-cases'), headers: _auth));
    return [for (final c in body as List) DemoCase.fromJson(c as Map<String, dynamic>)];
  }

  Future<Analysis> runDemoCase(String id) async {
    final body = await _send(
        () => _client.post(_uri('/api/breast/demo-cases/${Uri.encodeComponent(id)}/analyses'), headers: _auth));
    return Analysis.fromJson(body as Map<String, dynamic>);
  }

  /// What each file shows, before any analysis, with a preview: the app cannot show a DICOM itself.
  Future<List<InspectedImage>> inspect(List<UploadFile> files) async {
    if (files.length > maxImages) throw TalaApiException('Importez au plus $maxImages images à la fois.');
    final body = await _send(
        () async => http.Response.fromStream(await _client.send(_upload('/api/breast/views', files, const {}))));
    return [for (final i in body as List) InspectedImage.fromJson(i as Map<String, dynamic>)];
  }

  /// [labels] names, by position, the images whose file does not say which breast and view it shows.
  Future<Analysis> analyze(List<UploadFile> files, {Map<int, ViewLabel> labels = const {}}) async {
    if (files.isEmpty) throw TalaApiException('Ajoutez au moins une image.');
    if (files.length > maxImages) throw TalaApiException('Importez au plus $maxImages images à la fois.');
    final body = await _send(
        () async => http.Response.fromStream(await _client.send(_upload('/api/breast/analyses', files, labels))));
    return Analysis.fromJson(body as Map<String, dynamic>);
  }

  /// Whether this server can analyse chest CT scans.
  Future<bool> chestInstalled() async => switch (await _sendJson('GET', '/api/chest')) {
        {'installed': final bool installed} => installed,
        _ => false,
      };

  /// The slices of one chest CT scan. Takes minutes on a computer without a graphics chip.
  Future<ChestAnalysis> analyzeChest(List<UploadFile> files) async {
    final body = await _send(
        () async => http.Response.fromStream(await _client.send(_upload('/api/chest/analyses', files, const {}))),
        timeout: _scanTimeout);
    return ChestAnalysis.fromJson(body as Map<String, dynamic>);
  }

  Future<Object?> _send(Future<http.Response> Function() request, {Duration timeout = _timeout}) async {
    final token = _token;
    http.Response res;
    try {
      res = await request().timeout(timeout);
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
