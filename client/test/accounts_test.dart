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
  late http.Response? Function(http.Request) refuse;
  String? warning;
  setUp(() => warning = null);

  Future<void> enter(WidgetTester tester) async {
    await tester.enterText(find.byType(TextField).at(0), 'Dr Mbuyi');
    await tester.enterText(find.byType(TextField).at(1), '4826');
    await tester.tap(find.text('Se connecter'));
    await tester.pumpAndSettle();
  }

  Future<void> signIn(WidgetTester tester, {String role = 'administrator', Size size = const Size(1200, 900)}) async {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    requests = [];
    refuse = (_) => null;
    final client = MockClient((req) async {
      requests.add(req);
      final refused = refuse(req);
      if (refused != null) return refused;
      return switch ((req.method, req.url.path)) {
        (_, '/api/auth/login') => json({'token': 'jeton', 'account': {'name': 'Dr Mbuyi', 'role': role, 'warning': ?warning}}),
        (_, '/api/auth/pin') => http.Response('', 204),
        ('GET', '/api/accounts') => json([
            {'id': 1, 'name': 'Dr Mbuyi', 'role': 'administrator', 'active': true, 'locked': false},
            {'id': 2, 'name': 'Dr Kabila', 'role': 'doctor', 'active': true, 'locked': true},
          ]),
        ('GET', '/api/events') => json([
            {'at': '2026-12-16T09:05:00', 'action': 'Analyse', 'who': 'Dr Kabila', 'about': '4 images', 'computer': '192.168.1.31'},
          ]),
        (_, final path) when path.startsWith('/api/accounts') => json({}),
        _ => json(casesJson),
      };
    });
    final settings = await ServerSettings.load();
    await tester.pumpWidget(TalaApp(settings: settings, session: Session(TalaApi(settings.url, client: client))));
    await enter(tester);
  }

  Future<void> choose(WidgetTester tester, Finder menu, String item) async {
    await tester.tap(menu);
    await tester.pumpAndSettle();
    await tester.tap(find.text(item));
    await tester.pumpAndSettle();
  }

  Finder own(String role) => find.byTooltip('Dr Mbuyi, $role');

  Future<void> fill(WidgetTester tester, Map<String, String> fields) async {
    for (final MapEntry(:key, :value) in fields.entries) {
      await tester.enterText(find.widgetWithText(TextField, key), value);
    }
    await tester.tap(find.text('Enregistrer'));
    await tester.pumpAndSettle();
  }

  testWidgets('a doctor can only change their own PIN', (tester) async {
    await signIn(tester, role: 'doctor');
    await tester.tap(own('Médecin'));
    await tester.pumpAndSettle();
    expect(find.text('Gérer les comptes'), findsNothing);
    expect(find.text('Journal des accès'), findsNothing);
    await tester.tap(find.text('Changer mon code PIN'));
    await tester.pumpAndSettle();

    const current = 'Code PIN actuel', pin = 'Nouveau code PIN (4 chiffres)', again = 'Le même code PIN, encore une fois';
    await fill(tester, {current: '4826', pin: '1357', again: '1358'});
    expect(find.text('Les deux codes PIN sont différents.'), findsOneWidget);
    refuse = (_) => json({'detail': {'message': 'Le code PIN actuel est incorrect.'}}, 400);
    await fill(tester, {again: '1357'});
    expect(find.text('Le code PIN actuel est incorrect.'), findsOneWidget);
    refuse = (_) => null;
    await fill(tester, {current: '4826'});
    expect(jsonDecode(requests.last.body), {'current': '4826', 'new': '1357'});
    expect(requests.last.headers['Authorization'], 'Bearer jeton');
    expect(find.text('Votre code PIN est changé.'), findsOneWidget);
  });

  testWidgets('an administrator adds and changes accounts', (tester) async {
    await signIn(tester);
    await choose(tester, own('Administrateur'), 'Gérer les comptes');
    expect(find.text('Médecin · bloqué : codes PIN incorrects'), findsOneWidget);

    await tester.tap(find.text('Nouveau compte'));
    await tester.pumpAndSettle();
    await fill(tester, {
      'Nom de la personne': 'Dr Tshala', //
      'Code PIN (4 chiffres)': '1357',
      'Le même code PIN, encore une fois': '1357',
    });
    final added = requests.lastWhere((r) => r.method == 'POST');
    expect(jsonDecode(added.body), {'name': 'Dr Tshala', 'password': '1357', 'role': 'doctor'});

    Object? change() => jsonDecode(requests.lastWhere((r) => r.method == 'PATCH' && r.url.path == '/api/accounts/2').body);
    final kabila = find.byTooltip('Modifier Dr Kabila');
    await choose(tester, kabila, 'Passer administrateur');
    expect(change(), {'role': 'administrator'});
    await choose(tester, kabila, 'Débloquer avec un nouveau code PIN');
    await fill(tester, {'Nouveau code PIN (4 chiffres)': '2468', 'Le même code PIN, encore une fois': '2468'});
    expect(change(), {'password': '2468'});
    refuse = (r) => r.method == 'PATCH' ? json({'detail': {'message': "C'est le seul administrateur."}}, 400) : null;
    await choose(tester, kabila, 'Fermer le compte');
    expect(change(), {'active': false});
    expect(find.text("C'est le seul administrateur."), findsOneWidget);
  });

  testWidgets('an administrator reads the log', (tester) async {
    await signIn(tester);
    await choose(tester, own('Administrateur'), 'Journal des accès');
    expect(find.text('Dr Kabila · Analyse · 4 images'), findsOneWidget);
    expect(find.text('16/12/2026 à 09:05 · poste 192.168.1.31'), findsOneWidget);
  });

  testWidgets('says why when the hospital server cannot be reached', (tester) async {
    await signIn(tester);
    refuse = (_) => json({'detail': {'message': "Le serveur de l'hôpital ne répond pas."}}, 503);
    await choose(tester, own('Administrateur'), 'Gérer les comptes');
    expect(find.text("Le serveur de l'hôpital ne répond pas."), findsOneWidget);
  });

  testWidgets('a warning given at login stays visible, and stops nothing', (tester) async {
    warning = 'Demandez à un administrateur de mettre à jour le serveur.';
    await signIn(tester);
    expect(find.textContaining('mettre à jour le serveur'), findsOneWidget);
    expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton, 'Importer une mammographie')).onPressed, isNotNull);

    // Gone after the next login that has nothing to say.
    warning = null;
    await tester.tap(find.byTooltip('Se déconnecter'));
    await tester.pumpAndSettle();
    await enter(tester);
    expect(find.text('Importer une mammographie'), findsOneWidget);
    expect(find.textContaining('mettre à jour le serveur'), findsNothing);
  });

  testWidgets('the new dialogs fit a small window', (tester) async {
    await signIn(tester, size: const Size(400, 420));
    await choose(tester, own('Administrateur'), 'Gérer les comptes');
    await tester.tap(find.text('Nouveau compte'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  });
}
