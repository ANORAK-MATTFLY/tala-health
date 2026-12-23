// Asking the TALA team for help (#39): only administrators, a request that waits for internet, and the team's answer.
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
  late List<http.Request> sent;

  const answered = {
    'id': 'a', 'at': '2026-12-18T09:00:00Z', 'author': 'Dr Mbuyi', 'message': "Le serveur de l'hôpital ne répond plus.",
    'logs': true, 'sent': true, 'answer': "Redémarrez l'ordinateur du serveur, puis réessayez.",
    'answered_at': '2026-12-18T11:00:00Z',
  };

  Future<void> signIn(WidgetTester tester, String role) async {
    tester.view.physicalSize = const Size(1200, 900);
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    sent = [];
    final client = MockClient((req) async => switch ((req.method, req.url.path)) {
          (_, '/api/auth/login') => json({'token': 'jeton', 'account': {'name': 'Dr Mbuyi', 'role': role}}),
          ('GET', '/api/help') => json([answered]),
          ('POST', '/api/help') => () {
              sent.add(req);
              final message = (jsonDecode(req.body) as Map)['message'] as String;
              return message.trim().isEmpty
                  ? json({'detail': {'message': 'Écrivez votre message.'}}, 400)
                  : json({'id': 'b', 'at': '2026-12-23T08:00:00Z', 'author': 'Dr Mbuyi', 'message': message,
                      'logs': true, 'sent': false, 'answer': '', 'answered_at': null}, 201);
            }(),
          _ => json(casesJson),
        });
    final settings = await ServerSettings.load();
    await tester.pumpWidget(TalaApp(settings: settings, session: Session(TalaApi(settings.url, client: client))));
    await tester.enterText(find.byType(TextField).at(0), 'Dr Mbuyi');
    await tester.enterText(find.byType(TextField).at(1), '4826');
    await tester.tap(find.text('Se connecter'));
    await tester.pumpAndSettle();
  }

  Future<void> openMenu(WidgetTester tester, String role) async {
    await tester.tap(find.byTooltip('Dr Mbuyi, $role'));
    await tester.pumpAndSettle();
  }

  testWidgets('a doctor cannot ask the team for help', (tester) async {
    await signIn(tester, 'doctor');
    await openMenu(tester, 'Médecin');
    expect(find.text("Demander de l'aide"), findsNothing);
  });

  testWidgets("an administrator asks, without a patient's name, with the log if they choose", (tester) async {
    await signIn(tester, 'administrator');
    await openMenu(tester, 'Administrateur');
    await tester.tap(find.text("Demander de l'aide"));
    await tester.pumpAndSettle();
    expect(find.textContaining("N'écrivez pas le nom d'une patiente"), findsOneWidget);
    expect(find.text("Redémarrez l'ordinateur du serveur, puis réessayez."), findsOneWidget);
    expect(find.textContaining("Réponse de l'équipe TALA, le 18/12/2026"), findsOneWidget);

    await tester.tap(find.text('Envoyer'));
    await tester.pumpAndSettle();
    expect(find.text('Écrivez votre message.'), findsOneWidget);

    await tester.enterText(find.widgetWithText(TextField, 'Votre message'), "L'analyse ne finit pas.");
    await tester.tap(find.text('Joindre le journal technique de cet ordinateur'));
    await tester.tap(find.text('Envoyer'));
    await tester.pumpAndSettle();
    expect(jsonDecode(sent.last.body), {'message': "L'analyse ne finit pas.", 'include_logs': true});
    expect(find.textContaining('Enregistrée'), findsOneWidget);
    expect(find.textContaining("En attente d'internet pour partir"), findsOneWidget);
    expect(find.text("L'analyse ne finit pas."), findsOneWidget); // in the list, and the field is empty again
  });
}
