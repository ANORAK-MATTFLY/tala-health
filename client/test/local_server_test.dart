import 'dart:convert';
import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:tala_health/core/local_server.dart';
import 'package:tala_health/core/settings.dart';
import 'package:tala_health/features/account/session.dart';
import 'package:tala_health/features/breast/data/tala_api.dart';
import 'package:tala_health/main.dart';

import 'fixtures.dart';

/// A server that starts when the test says so.
class FakeLocalServer extends LocalServer {
  FakeLocalServer({bool setupNeeded = false}) : super('') {
    this.setupNeeded = setupNeeded;
  }

  String? _url, _failure;
  int starts = 0, stops = 0;

  @override
  String? get url => _url;
  @override
  String? get failure => _failure;

  @override
  Future<void> start() async {
    starts++;
    _failure = null;
  }

  @override
  void stop() {
    stops++;
    _url = null;
  }

  void become({String? url, String? failure}) {
    _url = url;
    _failure = failure;
    notifyListeners();
  }
}

void main() {
  const here = 'http://127.0.0.1:51000';

  group('settings', () {
    Future<ServerSettings> load(Map<String, Object> saved, {bool bundled = true}) {
      SharedPreferences.setMockInitialValues(saved);
      return ServerSettings.load(local: bundled ? FakeLocalServer() : null);
    }

    test('a new installation uses the server inside the app', () async {
      expect((await load({})).useLocal, isTrue);
      expect((await load({}, bundled: false)).activeUrl, ServerSettings.defaultUrl);
    });

    test('an update keeps the address chosen before', () async {
      final settings = await load({'server_url': 'http://192.168.1.20:8000'});
      expect(settings.activeUrl, 'http://192.168.1.20:8000');
      await settings.setLocal();
      expect(settings.useLocal, isTrue);
      await settings.setUrl('192.168.1.30:8000');
      expect(settings.activeUrl, 'http://192.168.1.30:8000');
    });
  });

  group('process', () {
    late Directory folder;
    setUp(() => folder = Directory.systemTemp.createTempSync('tala_test'));
    tearDown(() => folder.deleteSync(recursive: true));

    LocalServer script(String body) {
      final file = File('${folder.path}/server.sh')..writeAsStringSync('#!/bin/sh\n$body\n');
      Process.runSync('chmod', ['+x', file.path]);
      return LocalServer(file.path);
    }

    const ready = r'''echo '{"url": "http://127.0.0.1:51000", "setup_needed": true}' > "$2"''';

    test('is ready once the file says where it listens, and can be stopped', () async {
      final server = script('$ready; exec sleep 30');
      await server.start();
      expect((server.url, server.setupNeeded, server.failure), (here, true, null));
      server.stop();
      expect((server.url, server.failure), (null, null));
    });

    test('says so when it stops before being ready, and can be tried again', () async {
      final server = script('[ -e "${folder.path}/again" ] || { touch "${folder.path}/again"; exit 1; }\n$ready; exec sleep 30');
      await server.start();
      expect(server.url, isNull);
      expect(server.failure, isNotNull);
      await server.start();
      expect((server.url, server.failure), (here, null));
      server.stop();
    });

    test('says so when it crashes later', () async {
      final server = script('$ready; sleep 1');
      await server.start();
      expect(server.url, here);
      await Future<void>.delayed(const Duration(seconds: 2));
      expect(server.url, isNull);
      expect(server.failure, isNotNull);
    });

    test('a missing program is a failure, not a crash', () async {
      final server = LocalServer('${folder.path}/absent');
      await server.start();
      expect(server.failure, isNotNull);
    });
  }, skip: Platform.isWindows ? 'uses shell scripts' : false);

  test('in development, make run stands in for the server inside the app', () async {
    HttpOverrides.global = null; // the test framework blocks HTTP otherwise
    final running = await HttpServer.bind('127.0.0.1', 0);
    running.listen((request) => request.response.close());
    final server = DevelopmentServer('http://127.0.0.1:${running.port}');
    await server.start();
    expect((server.url, server.failure, server.setupNeeded), (server.address, null, false));
    server.stop();
    expect(server.url, isNull);
    await running.close(force: true);
    await server.start();
    expect(server.url, isNull);
    expect(server.failure, contains('make run'));
  });

  group('screens', () {
    late FakeLocalServer local;
    late List<http.Request> requests;
    late Session session;

    Future<void> pumpApp(WidgetTester tester, {bool setupNeeded = false, Size size = const Size(1200, 900)}) async {
      tester.view.physicalSize = size;
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      SharedPreferences.setMockInitialValues({});
      local = FakeLocalServer(setupNeeded: setupNeeded);
      requests = [];
      final settings = await ServerSettings.load(local: local);
      session = Session(TalaApi(here, client: MockClient((req) async {
        requests.add(req);
        if (req.url.path.startsWith('/api/auth/log') && req.url.path.endsWith('out')) return http.Response('', 204);
        return json(req.url.path.startsWith('/api/auth/') ? loginJson : casesJson);
      })));
      await tester.pumpWidget(TalaApp(settings: settings, session: session));
      await tester.pump();
    }

    Future<void> fill(WidgetTester tester, String pin, String again) async {
      await tester.enterText(find.byType(TextField).at(0), 'HGR Kinshasa');
      await tester.enterText(find.byType(TextField).at(1), pin);
      await tester.enterText(find.byType(TextField).at(2), again);
      await tester.tap(find.text('Créer le compte'));
      await tester.pumpAndSettle();
    }

    testWidgets('first start: waits for the server, creates the account, then asks for the PIN', (tester) async {
      await pumpApp(tester, setupNeeded: true);
      expect(find.text("Démarrage du moteur d'analyse…"), findsOneWidget);
      expect(local.starts, 1);
      local.become(url: here);
      await tester.pumpAndSettle();

      await fill(tester, '4826', '4827');
      expect(find.text('Les deux codes PIN sont différents.'), findsOneWidget);
      expect(requests, isEmpty);
      await fill(tester, '4826', '4826');
      expect(requests.first.url.path, '/api/auth/setup');
      expect(jsonDecode(requests.first.body), {'name': 'HGR Kinshasa', 'password': '4826'});
      expect(find.text('Cas A'), findsOneWidget);

      await tester.tap(find.byTooltip('Se déconnecter'));
      await tester.pumpAndSettle();
      expect(find.text('Se connecter'), findsOneWidget);
      expect(find.text('Créer le compte'), findsNothing);
    });

    testWidgets('a server that stops can be started again', (tester) async {
      await pumpApp(tester);
      local.become(failure: 'Arrêté.');
      await tester.pumpAndSettle();
      expect(local.starts, 1); // not in a loop
      await tester.tap(find.text('Réessayer'));
      expect(local.starts, 2);
      local.become(url: here);
      await tester.pumpAndSettle();
      expect(find.text('Se connecter'), findsOneWidget);
    });

    testWidgets('choosing a hospital server stops the one inside the app', (tester) async {
      await pumpApp(tester);
      local.become(url: here);
      await tester.pumpAndSettle();
      await tester.tap(find.text('Utiliser un autre serveur'));
      await tester.pumpAndSettle();
      expect(find.text('Tester la connexion'), findsNothing);
      await tester.tap(find.text("Serveur de l'hôpital"));
      await tester.pumpAndSettle();
      await tester.enterText(find.widgetWithText(TextField, ServerSettings.defaultUrl), '192.168.1.20:8000');
      await tester.tap(find.text('Enregistrer'));
      await tester.pumpAndSettle();
      expect(local.stops, greaterThan(0));
      expect(session.api.baseUrl, 'http://192.168.1.20:8000');
      expect(find.text("Changer l'adresse du serveur"), findsOneWidget);
    });

    testWidgets('the new screens fit a small window', (tester) async {
      await pumpApp(tester, setupNeeded: true, size: const Size(360, 420));
      local.become(failure: 'Arrêté.');
      await tester.pumpAndSettle();
      local.become(url: here);
      await tester.pumpAndSettle();
      expect(find.text('Créer le compte'), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });
}
