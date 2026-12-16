import 'dart:convert';
import 'dart:io';

import 'package:crypto/crypto.dart';

/// The server that holds the hospital's accounts (backend/src/tala/api/hospital_server.py). Each computer still analyses
/// its own images, which are not sent there.
class HospitalServer {
  const HospitalServer(this.address, this.code);

  static const defaultPort = 8443;

  /// "192.168.1.20:8443".
  final String address;

  /// 16 letters and digits made from its certificate: how this computer recognises it. Same calculation as
  /// backend/src/tala/shared/server_code.py.
  final String code;

  /// What the administrator typed; throws FormatException, with a message for the user.
  factory HospitalServer.parse(String address, String code) {
    final text = address.trim().replaceFirst(RegExp('^https?://'), '');
    if (text.isEmpty) throw const FormatException("Indiquez l'adresse du serveur.");
    final uri = Uri.tryParse('https://$text');
    if (uri == null || !RegExp(r'^[A-Za-z0-9.-]+$').hasMatch(uri.host)) throw const FormatException('Adresse invalide.');
    final letters = code.toUpperCase().replaceAll(RegExp('[^A-Z0-9]'), '');
    if (letters.length != 16) throw const FormatException('Le code du serveur a 16 lettres et chiffres.');
    return HospitalServer('${uri.host}:${uri.hasPort ? uri.port : defaultPort}', letters);
  }

  /// "K7QF-2M9X-…", as the server shows it.
  String get readableCode => RegExp('.{4}').allMatches(code).map((m) => m[0]).join('-');

  static String codeOf(List<int> certificate) {
    const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567'; // base32
    final bits = sha256.convert(certificate).bytes.take(10).map((b) => b.toRadixString(2).padLeft(8, '0')).join();
    return [for (var i = 0; i < 80; i += 5) alphabet[int.parse(bits.substring(i, i + 5), radix: 2)]].join();
  }

  /// Null when this server answers and has this code; otherwise what is wrong, for the user.
  Future<String?> problem() async {
    const noAnswer = "Aucun serveur de l'hôpital ne répond à cette adresse.";
    String? seen;
    final client = HttpClient()
      ..connectionTimeout = const Duration(seconds: 5)
      ..badCertificateCallback = (certificate, host, port) {
        seen = codeOf(certificate.der);
        return seen == code;
      };
    try {
      final body = await () async {
        final request = await client.getUrl(Uri.parse('https://$address/api/health'));
        final response = await request.close();
        return jsonDecode(await utf8.decodeStream(response));
      }()
          .timeout(const Duration(seconds: 10));
      return seen == code && body is Map && body['server'] == 'hospital' ? null : noAnswer;
    } on Exception catch (_) {
      return seen != null && seen != code
          ? 'Un serveur répond, mais son code est différent. Vérifiez le code affiché sur le serveur.'
          : noAnswer;
    } finally {
      client.close(force: true);
    }
  }

  @override
  bool operator ==(Object other) => other is HospitalServer && other.address == address && other.code == code;

  @override
  int get hashCode => Object.hash(address, code);
}
