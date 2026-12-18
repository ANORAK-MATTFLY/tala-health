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

Map<String, Object?> listed(String id, String name, String number, {String outcome = 'suspicious'}) => {
  'id': id,
  'reference': id.substring(0, 8).toUpperCase(),
  'at': '2026-12-17T10:00:00+01:00',
  'analysed_by': 'Dr Kabila',
  'patient': {'name': name, 'number': number, 'birth_date': name.isEmpty ? '' : '1971-03-02'},
  'breasts': [
    {'side': 'L', 'outcome': outcome},
  ],
};

void main() {
  late List<http.Request> requests;
  late bool deleted;

  Future<void> start(
    WidgetTester tester, {
    String role = 'doctor',
    bool onlyHere = false,
    bool study = false,
    Map<String, dynamic>? analysis,
    Size size = const Size(1200, 900),
  }) async {
    tester.view.physicalSize = size;
    tester.view.devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    SharedPreferences.setMockInitialValues({});
    requests = [];
    deleted = false;
    final client = MockClient((req) async {
      requests.add(req);
      final exams = [
        {...listed('a' * 32, 'Espérance Mbuyi', '12'), if (study) 'study': 'etude-1'},
        listed('b' * 32, '', '', outcome: 'no_sign'),
      ];
      return switch ((req.method, req.url.path)) {
        (_, '/api/auth/login') => json({
          'token': 'jeton',
          'account': {'name': 'Dr Kabila', 'role': role},
        }),
        ('GET', '/api/breast/exams') => json({
          'exams': [
            for (final e in exams)
              if (!deleted &&
                  '${(e['patient'] as Map)['name']} ${(e['patient'] as Map)['number']}'.toLowerCase().contains(
                    req.url.queryParameters['q']!.toLowerCase(),
                  ))
                e,
          ],
          'next': null,
          'study': study
              ? {
                  'id': 'etude-1',
                  'name': 'Pilote Goma',
                  'start': '2026-12-01',
                  'end': '2027-02-28',
                  'follow_up_months': 12,
                  'exams': 7,
                  'missing': 3,
                  'excluded': 1,
                }
              : null,
          if (onlyHere) 'only_here': "Le serveur de l'hôpital ne répond pas : seuls les examens faits sur cet ordinateur sont affichés.",
        }),
        ('PUT', _) => json({'outcome': jsonDecode(req.body)}),
        ('GET', final p) when p.startsWith('/api/breast/exams/') => json({
          ...listed('a' * 32, 'Espérance Mbuyi', '12'),
          if (study) 'study': 'etude-1',
          'breasts': [
            {
              'side': 'L',
              'views': 2,
              'score': 0.8,
              'flagged': true,
              'outcome': 'suspicious',
              'names': ['L1.dcm'],
              'cancer_rate_in_study': 0.8,
            },
          ],
          'views': [
            {'name': 'L1.dcm', 'view': 'L CC', 'cancer': 0.9, 'mass': 0.2, 'calcification': 0.1, 'warnings': <String>[]},
          ],
          'problems': <Object>[],
          'evaluation': (analysisJson()['evaluation'] as Map),
          'model': 'Mammo-CLIP',
          'model_version': '1.0.0',
        }),
        ('PATCH', _) => json({'patient': (jsonDecode(req.body) as Map<String, dynamic>)['patient']}),
        ('DELETE', _) => (() {
          deleted = true;
          return http.Response('', 204);
        })(),
        ('POST', '/api/breast/exams/deletion') => json({'deleted': 3}),
        _ => json(casesJson),
      };
    });
    final settings = await ServerSettings.load();
    final session = Session(TalaApi(settings.url, client: client));
    await session.signIn('Dr Kabila', '4826');
    await tester.pumpWidget(TalaApp(settings: settings, session: session));
    await tester.pumpAndSettle();
  }

  Future<void> openHistory(WidgetTester tester) async {
    await tester.tap(find.byTooltip('Historique'));
    await tester.pumpAndSettle();
  }

  testWidgets('the history opens beside the rail, which leads back to a new exam', (tester) async {
    await start(tester);
    await openHistory(tester);
    expect(find.text('Importer une mammographie'), findsNothing);
    await tester.tap(find.byTooltip('Analyser'));
    await tester.pumpAndSettle();
    expect(find.text('Importer une mammographie'), findsOneWidget);
  });

  testWidgets('a doctor finds a past exam by her name, and reads it as it was', (tester) async {
    await start(tester);
    await openHistory(tester);
    expect(find.textContaining('Espérance Mbuyi · n° 12 · née le 02/03/1971'), findsOneWidget);
    expect(find.text('Patiente non identifiée'), findsOneWidget);
    expect(find.textContaining('Sein gauche : image suspecte'), findsOneWidget);
    expect(find.textContaining('Par Dr Kabila · Réf. AAAAAAAA'), findsOneWidget);

    await tester.enterText(find.byType(TextField), 'mbuyi');
    await tester.pump(const Duration(milliseconds: 400));
    await tester.pumpAndSettle();
    expect(find.text('Patiente non identifiée'), findsNothing);
    expect(requests.last.url.queryParameters['q'], 'mbuyi');

    await tester.tap(find.textContaining('Espérance Mbuyi'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Image suspecte'), findsOneWidget);
    expect(find.textContaining("restent dans l'archive de l'hôpital"), findsOneWidget);
    expect(find.textContaining('L CC : au-dessus'), findsOneWidget);
    await tester.scrollUntilVisible(find.textContaining('modèle 1.0.0'), 300);
    expect(find.textContaining('modèle 1.0.0'), findsOneWidget);
    expect(find.byTooltip('Supprimer cet examen'), findsNothing); // a doctor
  });

  testWidgets('an administrator deletes one exam, or all before a day, after saying yes', (tester) async {
    await start(tester, role: 'administrator');
    await openHistory(tester);
    await tester.tap(find.textContaining('Espérance Mbuyi'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Supprimer cet examen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Annuler'));
    await tester.pumpAndSettle();
    expect(requests.where((r) => r.method == 'DELETE'), isEmpty);
    await tester.tap(find.byTooltip('Supprimer cet examen'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Supprimer'));
    await tester.pumpAndSettle();
    expect(requests.where((r) => r.method == 'DELETE').single.url.path, '/api/breast/exams/${'a' * 32}');
    expect(find.text('Aucun examen pour le moment.'), findsOneWidget); // back in the list, which was loaded again

    await tester.tap(find.text('Supprimer les anciens'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('OK'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Supprimer'));
    await tester.pumpAndSettle();
    expect(jsonDecode(requests.lastWhere((r) => r.url.path.endsWith('/deletion')).body), contains('before'));
    expect(find.text('3 examens supprimés.'), findsOneWidget);
  });

  testWidgets('says when the hospital server does not answer, and shows the exams of this computer', (tester) async {
    await start(tester, onlyHere: true);
    await openHistory(tester);
    expect(find.textContaining('seuls les examens faits sur cet ordinateur'), findsOneWidget);
    expect(find.textContaining('Espérance Mbuyi'), findsOneWidget);
  });

  testWidgets('during a study, doctors find the exams whose outcome is missing, and give it', (tester) async {
    await start(tester, study: true);
    await openHistory(tester);
    expect(find.textContaining('Étude « Pilote Goma », du 01/12/2026 au 28/02/2027 : 7 examens, 3 sans résultat confirmé'), findsOneWidget);
    expect(find.text('Résultat à donner'), findsOneWidget);
    await tester.tap(find.text('Résultats confirmés à donner (3)'));
    await tester.pumpAndSettle();
    expect(requests.last.url.queryParameters['missing'], '1');

    await tester.tap(find.textContaining('Espérance Mbuyi').first);
    await tester.pumpAndSettle();
    expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton, 'Enregistrer le résultat')).onPressed, isNull);
    await tester.tap(find.byType(DropdownButtonFormField<String>));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cancer, confirmé par biopsie').last);
    await tester.pumpAndSettle();
    await tester.tap(find.text('Enregistrer le résultat'));
    await tester.pumpAndSettle();
    final put = requests.lastWhere((r) => r.method == 'PUT');
    expect(put.url.path, '/api/breast/exams/${'a' * 32}/outcome');
    expect(jsonDecode(put.body), {
      'breasts': {'L': 'cancer'},
    });
    expect(find.textContaining('Enregistré.'), findsOneWidget);

    await tester.tap(find.text("Laisser hors de l'étude"));
    await tester.pumpAndSettle();
    await tester.enterText(find.widgetWithText(TextField, 'Pourquoi'), 'Patiente perdue de vue');
    await tester.tap(find.widgetWithText(FilledButton, "Laisser hors de l'étude"));
    await tester.pumpAndSettle();
    expect(jsonDecode(requests.lastWhere((r) => r.method == 'PUT').body), {'excluded': 'Patiente perdue de vue'});
    expect(find.text("Laissé hors de l'étude : Patiente perdue de vue"), findsOneWidget);
  });

  testWidgets('a past exam fits a narrow window', (tester) async {
    await start(tester, size: const Size(480, 800));
    await openHistory(tester);
    await tester.tap(find.textContaining('Espérance Mbuyi'));
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
  });
}
