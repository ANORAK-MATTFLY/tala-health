import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:tala_health/core/settings.dart';
import 'package:tala_health/features/account/session.dart';
import 'package:tala_health/features/breast/data/tala_api.dart';
import 'package:tala_health/main.dart';

import 'fixtures.dart';

void main() {
  late List<http.Request> requests;
  late bool expired;
  late Session session;

  setUp(() {
    requests = [];
    expired = false;
  });

  http.Response refused(String message) => json({'detail': {'message': message}}, 401);

  Future<void> pumpLogin(WidgetTester tester, {Size size = const Size(1200, 900)}) async {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    final settings = await ServerSettings.load();
    final client = MockClient((req) async {
      requests.add(req);
      if (req.url.path == '/api/auth/login') {
        final ok = (jsonDecode(req.body) as Map)['password'] == '4826';
        return ok ? json(loginJson) : refused('Nom ou code PIN incorrect.');
      }
      if (req.url.path == '/api/auth/register') {
        final name = (jsonDecode(req.body) as Map)['name'];
        return name == 'Dr Kabila' ? json({'detail': {'message': "Votre hôpital n'a pas de licence."}}, 400) : json(loginJson);
      }
      if (expired || req.headers['Authorization'] != 'Bearer jeton') {
        return refused('Votre session a expiré. Reconnectez-vous.');
      }
      if (req.url.path == '/api/auth/logout') return http.Response('', 204);
      return json(req.url.path.endsWith('/analyses') ? analysisJson() : casesJson);
    });
    session = Session(TalaApi(settings.url, client: client));
    await tester.pumpWidget(TalaApp(settings: settings, session: session));
    await tester.pumpAndSettle();
  }

  Future<void> signIn(WidgetTester tester, String pin) async {
    await tester.enterText(find.widgetWithText(TextField, 'Votre nom'), ' dr mbuyi ');
    await tester.enterText(find.widgetWithText(TextField, 'Code PIN (4 chiffres)'), pin);
    await tester.tap(find.text('Se connecter'));
    await tester.pumpAndSettle();
  }

  Future<void> runCaseA(WidgetTester tester) async {
    await tester.ensureVisible(find.text('Cas A'));
    await tester.tap(find.text('Cas A'));
    await tester.pumpAndSettle();
  }

  testWidgets('nothing but the login screen before signing in', (tester) async {
    await pumpLogin(tester);
    expect(find.text('Importer une mammographie'), findsNothing);
    await tester.tap(find.text('Se connecter'));
    await tester.pumpAndSettle();
    expect(find.text('Indiquez votre nom et les 4 chiffres de votre code PIN.'), findsOneWidget);
    expect(requests, isEmpty);
  });

  testWidgets('anyone can create their own account from the login screen', (tester) async {
    await pumpLogin(tester);
    await tester.tap(find.text('Créer un compte'));
    await tester.pumpAndSettle();
    expect(find.textContaining('licence TALA Health en cours'), findsOneWidget);

    Future<void> create(String name) async {
      await tester.enterText(find.widgetWithText(TextField, 'Votre nom'), name);
      await tester.enterText(find.widgetWithText(TextField, 'Choisissez un code PIN (4 chiffres)'), '4826');
      await tester.enterText(find.widgetWithText(TextField, 'Le même code PIN, encore une fois'), '4826');
      await tester.tap(find.text('Créer le compte'));
      await tester.pumpAndSettle();
    }

    await create('Dr Kabila');
    expect(find.text("Votre hôpital n'a pas de licence."), findsOneWidget); // the server's reason, as it says it
    await tester.tap(find.text("J'ai déjà un compte"));
    await tester.pumpAndSettle();
    expect(find.text('Se connecter'), findsOneWidget);

    await tester.tap(find.text('Créer un compte'));
    await tester.pumpAndSettle();
    await create(' Dr Mbuyi ');
    final registered = requests.where((r) => r.url.path == '/api/auth/register').map((r) => jsonDecode(r.body));
    expect(registered.last, {'name': 'Dr Mbuyi', 'password': '4826'});
    expect(find.text('Dr Mbuyi'), findsOneWidget); // signed in
  });

  testWidgets('a wrong PIN is refused, the right one leads to an analysis', (tester) async {
    await pumpLogin(tester);
    await signIn(tester, '0000');
    expect(find.text('Nom ou code PIN incorrect.'), findsOneWidget);
    await signIn(tester, '4826');
    expect(find.text('Dr Mbuyi'), findsOneWidget);
    await runCaseA(tester);
    expect(find.textContaining('Image suspecte'), findsOneWidget);
  });

  testWidgets('the PIN field takes 4 digits only', (tester) async {
    await pumpLogin(tester);
    await signIn(tester, '4a8');
    expect(requests, isEmpty);
    await signIn(tester, '4a8-267');
    expect((jsonDecode(requests.first.body) as Map)['password'], '4826');
  });

  testWidgets('signing out tells the server and leaves no result for the next user', (tester) async {
    await pumpLogin(tester);
    await signIn(tester, '4826');
    await runCaseA(tester);
    await tester.tap(find.byTooltip('Se déconnecter'));
    await tester.pumpAndSettle();
    expect(requests.last.url.path, '/api/auth/logout');
    expect(requests.last.headers['Authorization'], 'Bearer jeton');
    expect(find.text('Se connecter'), findsOneWidget);
    await signIn(tester, '4826');
    expect(find.textContaining('Image suspecte'), findsNothing);
  });

  testWidgets('an expired login goes back to the login screen and says why', (tester) async {
    await pumpLogin(tester);
    await signIn(tester, '4826');
    expired = true;
    await runCaseA(tester);
    expect(find.text('Votre session a expiré. Reconnectez-vous.'), findsOneWidget);
    expect(find.text('Se connecter'), findsOneWidget);
  });

  testWidgets('another server needs a new login, the same address does not', (tester) async {
    await pumpLogin(tester);
    await signIn(tester, '4826');
    session.useServer(ServerSettings.defaultUrl);
    expect(session.account, isNotNull);
    session.useServer('http://autre:8000');
    await tester.pumpAndSettle();
    expect(find.text('Se connecter'), findsOneWidget);
    expect(requests.where((r) => r.url.host == 'autre'), isEmpty);
  });

  testWidgets('lays out in a small window', (tester) async {
    await pumpLogin(tester, size: const Size(360, 420));
    expect(tester.takeException(), isNull);
  });
}
