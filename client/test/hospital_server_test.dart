import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:tala_health/core/hospital_server.dart';
import 'package:tala_health/core/local_server.dart';
import 'package:tala_health/core/settings.dart';
import 'package:tala_health/core/theme.dart';
import 'package:tala_health/features/breast/presentation/widgets/dialogs.dart';

void main() {
  const code = 'ABCDEFGHIJKLMNOP';

  test('the address and the code are accepted as people type them', () {
    final server = HospitalServer.parse(' https://192.168.1.20/ ', 'abcd-efgh ijkl-mnop');
    expect((server.address, server.code), ('192.168.1.20:8443', code));
    expect(server.readableCode, 'ABCD-EFGH-IJKL-MNOP');
    expect(HospitalServer.parse('tala.local:9000', code).address, 'tala.local:9000');
    for (final (address, code) in [('', code), ('192.168.1.20', 'ABCD'), ('a b', code)]) {
      expect(() => HospitalServer.parse(address, code), throwsFormatException);
    }
  });

  test('the code is the one the server computes', () {
    // python -c "from tala.shared.server_code import code_of; print(code_of(b'tala'))"
    expect(HospitalServer.codeOf(utf8.encode('tala')), 'CQDMZPPZAYGWXBZX');
  });

  group('connection test', () {
    late Directory folder;
    late HttpServer server;
    late String address, serverCode;
    Object answer = {'status': 'ok', 'server': 'hospital'};

    setUpAll(() async {
      HttpOverrides.global = null; // the test framework blocks HTTP otherwise
      folder = Directory.systemTemp.createTempSync('tala_test');
      final cert = '${folder.path}/cert.pem', key = '${folder.path}/key.pem';
      final made = Process.runSync('openssl', ['req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-subj', '/CN=TALA', //
        '-days', '2', '-keyout', key, '-out', cert]);
      expect(made.exitCode, 0, reason: '${made.stderr}');
      final pem = File(cert).readAsLinesSync().where((line) => !line.startsWith('-----')).join();
      serverCode = HospitalServer.codeOf(base64.decode(pem));
      server = await HttpServer.bindSecure('127.0.0.1', 0,
          SecurityContext()..useCertificateChain(cert)..usePrivateKey(key));
      server.listen((request) => request.response..write(jsonEncode(answer))..close());
      address = '127.0.0.1:${server.port}';
    });
    tearDownAll(() async {
      await server.close(force: true);
      folder.deleteSync(recursive: true);
    });

    test('accepts the server that has this code', () async {
      expect(await HospitalServer(address, serverCode).problem(), isNull);
    });

    test('refuses a server with another code, and says so', () async {
      expect(await HospitalServer(address, code).problem(), contains('code est différent'));
    });

    test('refuses a server of another kind, and a missing one', () async {
      answer = {'status': 'ok'};
      expect(await HospitalServer(address, serverCode).problem(), contains('Aucun serveur'));
      expect(await const HospitalServer('127.0.0.1:1', code).problem(), contains('Aucun serveur'));
    });
  }, skip: Platform.isWindows ? 'uses openssl' : false);

  test('the choice is saved, and leaving it forgets the server', () async {
    SharedPreferences.setMockInitialValues({});
    final settings = await ServerSettings.load(local: LocalServer(''));
    expect(settings.hospitalServer, isNull);
    await settings.setHospitalServer(const HospitalServer('192.168.1.20:8443', code));
    expect((await ServerSettings.load(local: LocalServer(''))).hospitalServer, settings.hospitalServer);
    expect(settings.useLocal, isTrue); // the analysis stays on this computer
    await settings.setUrl('192.168.1.30:8000');
    expect(settings.hospitalServer, isNull);
    await settings.setLocal();
    expect(settings.hospitalServer, isNull);
  });

  test('the server inside the app is started again with the hospital server', () async {
    final folder = Directory.systemTemp.createTempSync('tala_test');
    addTearDown(() => folder.deleteSync(recursive: true));
    final program = File('${folder.path}/server.sh')..writeAsStringSync('''#!/bin/sh
echo "\$@" >> "${folder.path}/starts"
echo '{"url": "http://127.0.0.1:51000", "setup_needed": false}' > "\$2"
exec sleep 30
''');
    Process.runSync('chmod', ['+x', program.path]);
    final local = LocalServer(program.path);
    await local.start();
    local.hospitalServer = const HospitalServer('192.168.1.20:8443', code);
    expect(local.url, isNull);
    await local.start();
    local.hospitalServer = const HospitalServer('192.168.1.20:8443', code); // the same: keeps running
    expect(local.url, isNotNull);
    local.stop();
    final starts = File('${folder.path}/starts').readAsLinesSync();
    expect(starts, hasLength(2));
    expect(starts.first, isNot(contains('--hospital-server')));
    expect(starts.last, endsWith('--hospital-server 192.168.1.20:8443 --hospital-server-code $code'));
  }, skip: Platform.isWindows ? 'uses shell scripts' : false);

  testWidgets('the settings ask for the address and the code, and refuse a wrong one', (tester) async {
    SharedPreferences.setMockInitialValues({});
    tester.view.physicalSize = const Size(360, 420); // also when the window is small
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final settings = await ServerSettings.load(local: LocalServer(''));
    await tester.pumpWidget(MaterialApp(
      theme: buildTheme(Brightness.light),
      home: Builder(builder: (context) => TextButton(onPressed: () => showSettingsDialog(context, settings), child: const Text('Ouvrir'))),
    ));
    await tester.tap(find.text('Ouvrir'));
    await tester.pumpAndSettle();
    await tester.ensureVisible(find.text("Serveur de l'hôpital"));
    await tester.tap(find.text("Serveur de l'hôpital"));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'Adresse du serveur'), '192.168.1.20');
    await tester.enterText(find.widgetWithText(TextField, 'Code du serveur'), 'ABCD');
    await tester.tap(find.text('Enregistrer'));
    await tester.pumpAndSettle();
    expect(find.text('Le code du serveur a 16 lettres et chiffres.'), findsOneWidget);
    expect(settings.hospitalServer, isNull);
    expect(tester.takeException(), isNull);
  });
}
