import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:tala_health/core/theme.dart';
import 'package:tala_health/features/breast/data/tala_api.dart';
import 'package:tala_health/features/updates/update_card.dart';

import 'fixtures.dart';

void main() {
  late Map<String, Object?> state;
  late List<String> asked, started;
  http.Response? refusal;
  Object? sent;

  Map<String, Object?> update(
          {bool approved = false, bool ready = false, bool installable = false, double progress = 0, String notes = ''}) => {
        'version': '1.1.0', 'available': {'version': '1.2.0', 'notes': 'Plus rapide.', 'release_notes': notes}, 'approved': approved,
        'ready': ready, 'installable': installable, 'progress': progress, 'problem': '',
      };

  Future<void> pump(WidgetTester tester, {bool administrator = true, bool busy = false}) async {
    asked = [];
    started = [];
    refusal = null;
    final api = TalaApi('http://srv', client: MockClient((req) async {
      asked.add('${req.method} ${req.url.path}');
      if (req.url.path.endsWith('/approval')) sent = jsonDecode(req.body);
      if (req.url.path.endsWith('/installer')) return refusal ?? json({'path': r'C:\TALA\Setup.exe'});
      if (req.url.path.endsWith('/approval')) state = update(approved: true, progress: 0.426);
      return json(state);
    }));
    await tester.pumpWidget(MaterialApp(
      theme: buildTheme(Brightness.light),
      home: Scaffold(
        body: UpdateCard(api: api, isAdministrator: administrator, busy: busy, start: (path) async => started.add(path)),
      ),
    ));
    await tester.pump();
    await tester.pump();
  }

  Future<void> tap(WidgetTester tester, String text) async {
    await tester.tap(find.text(text).last);
    await tester.pumpAndSettle();
  }

  testWidgets('an administrator allows it, then it arrives by itself', (tester) async {
    state = update();
    await pump(tester);
    expect(find.textContaining('La version 1.2.0 de TALA Health est disponible. Plus rapide.'), findsOneWidget);
    await tap(tester, "Autoriser dans l'hôpital");
    await tap(tester, 'Plus tard');
    expect(asked, ['GET /api/updates']);
    await tap(tester, "Autoriser dans l'hôpital");
    await tap(tester, 'Autoriser');
    expect(asked, contains('POST /api/updates/approval'));
    expect(find.textContaining('arrive : 42 %'), findsOneWidget);
    expect(find.byType(FilledButton), findsNothing);

    state = update(approved: true, ready: true, installable: true, progress: 1);
    await tester.pump(const Duration(seconds: 6));
    await tester.pump();
    expect(find.text('Installer'), findsOneWidget);
  });

  testWidgets('nobody else is asked before it is ready', (tester) async {
    for (state in [update(), update(approved: true, progress: 0.4)]) {
      await pump(tester, administrator: false);
      expect(find.byType(Text), findsNothing);
      await tester.pumpWidget(const SizedBox());
    }
    state = update(approved: true, ready: true, installable: true);
    await pump(tester, administrator: false);
    expect(find.text('Installer'), findsOneWidget);
  });

  testWidgets('brings it from the hospital server before offering it', (tester) async {
    state = update(approved: true, ready: true);
    await pump(tester);
    expect(asked, ['GET /api/updates', 'POST /api/updates/preparation']);
    expect(find.text('Installer'), findsNothing);
  });

  testWidgets('installs only after a yes', (tester) async {
    state = update(approved: true, ready: true, installable: true);
    await pump(tester);
    await tap(tester, 'Installer');
    await tap(tester, 'Plus tard');
    expect(started, isEmpty);
    await tap(tester, 'Installer');
    await tap(tester, 'Installer');
    expect(started, [r'C:\TALA\Setup.exe']);
  });

  testWidgets('never during an analysis', (tester) async {
    state = update(approved: true, ready: true, installable: true);
    await pump(tester, busy: true);
    expect(tester.widget<FilledButton>(find.widgetWithText(FilledButton, "Après l'analyse en cours")).onPressed, isNull);
  });

  testWidgets('a file that was changed is not started, and says so', (tester) async {
    state = update(approved: true, ready: true, installable: true);
    await pump(tester);
    refusal = json({'detail': {'message': 'Le fichier de la mise à jour a été modifié.'}}, 400);
    await tap(tester, 'Installer');
    await tap(tester, 'Installer');
    expect(started, isEmpty);
    expect(find.text('Le fichier de la mise à jour a été modifié.'), findsOneWidget);
  });

  testWidgets('shows nothing without an update, or when the server does not know them', (tester) async {
    state = {'version': '1.2.0', 'available': null};
    await pump(tester);
    expect(find.byType(Text), findsNothing);
  });

  Map<String, Object?> model({bool approved = false, bool installable = false, bool african = false}) => {
        'version': '1.1.0', 'available': null,
        'model': {
          'version': '1.0.0', 'available': {'version': '1.1.0', 'notes': ''}, 'approved': approved, 'ready': installable,
          'installable': installable, 'progress': 0, 'problem': '',
          'evaluation': {
            'sensitivity': 0.55, 'specificity': 0.9, 'breasts': 2601, 'patients': 'patientes de Goma', 'african_patients': african,
          },
        },
      };

  testWidgets('an administrator sees the figures of a model before allowing it', (tester) async {
    state = model();
    await pump(tester);
    await tap(tester, 'Voir ses résultats');
    expect(find.textContaining('il signale 55 cancers sur 100'), findsOneWidget);
    expect(find.textContaining('10 seins sans cancer sur 100'), findsOneWidget);
    expect(find.textContaining("jamais été vérifié sur des patientes africaines"), findsOneWidget);
    expect(asked, ['GET /api/updates']);
    await tap(tester, 'Autoriser');
    expect(asked, contains('POST /api/updates/approval'));
    expect(sent, {'what': 'model'});
  });

  testWidgets('others only hear of a model once it is here, and nothing has to be installed', (tester) async {
    state = model();
    await pump(tester, administrator: false);
    expect(find.byType(Text), findsNothing);
    await tester.pumpWidget(const SizedBox());
    state = model(approved: true, installable: true, african: true);
    await pump(tester, administrator: false);
    expect(find.textContaining('1.1.0 sera utilisé au prochain démarrage'), findsOneWidget);
    expect(find.byType(FilledButton), findsNothing);
  });

  testWidgets('a model that could not start is said to administrators', (tester) async {
    state = {'version': '1.1.0', 'available': null, 'model': {'available': null, 'problem': "Le modèle 1.1.0 n'a pas pu démarrer."}};
    await pump(tester);
    expect(find.textContaining("n'a pas pu démarrer"), findsOneWidget);
  });

  testWidgets('the full notes of the new version can be read before allowing it, and before installing it', (tester) async {
    const notes = "# TALA Health 1.2.0\n\n*17 décembre 2026*\n\n## Nouveautés\n\n- **Mises à jour** depuis l'application.";
    for (state in [update(notes: notes), update(approved: true, ready: true, installable: true, notes: notes)]) {
      await pump(tester);
      await tap(tester, 'Lire les notes de version');
      expect(find.text('Pas encore installée'), findsOneWidget);
      expect(find.textContaining("depuis l'application", findRichText: true), findsOneWidget);
      expect(find.text('Version 1.0.0'), findsOneWidget); // the others are there too
      expect(asked.where((a) => a.startsWith('POST')), isEmpty);
      await tap(tester, 'Fermer');
      await tester.pumpWidget(const SizedBox());
    }
  });

  testWidgets('a version signed without its notes only has its sentence', (tester) async {
    state = update();
    await pump(tester);
    expect(find.text('Lire les notes de version'), findsNothing);
  });
}
