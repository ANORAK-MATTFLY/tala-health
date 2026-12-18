import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:tala_health/core/theme.dart';
import 'package:tala_health/features/breast/data/tala_api.dart';
import 'package:tala_health/features/breast/domain/models.dart';
import 'package:tala_health/features/breast/presentation/widgets/patient_strip.dart';

import 'fixtures.dart';

void main() {
  late List<http.Request> sent;

  Future<void> show(WidgetTester tester, Map<String, Object?> extra) async {
    sent = [];
    final api = TalaApi(
      'http://srv',
      client: MockClient((req) async {
        sent.add(req);
        return json({'patient': (jsonDecode(req.body) as Map<String, dynamic>)['patient']});
      }),
    );
    await tester.pumpWidget(
      MaterialApp(
        theme: buildTheme(Brightness.light),
        home: Scaffold(
          body: PatientStrip(analysis: Analysis.fromJson({...analysisJson(), 'exam': 'c' * 32, ...extra}), api: api),
        ),
      ),
    );
  }

  testWidgets('the patient the files name is shown', (tester) async {
    await show(tester, {
      'saved': true,
      'patient': {'name': 'MBUYI Espérance', 'number': '12', 'birth_date': '1971-03-02'},
    });
    expect(find.text('Patiente : MBUYI Espérance · n° 12 · née le 02/03/1971'), findsOneWidget);
    expect(find.text("Gardé dans l'historique de cet ordinateur."), findsOneWidget);
  });

  testWidgets('a doctor names a patient the files do not name', (tester) async {
    await show(tester, {'saved': true, 'patient': null});
    await tester.tap(find.text('Ajouter'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Enregistrer'));
    await tester.pumpAndSettle();
    expect(find.text('Indiquez au moins le nom ou le numéro de la patiente.'), findsOneWidget);
    await tester.enterText(find.widgetWithText(TextField, 'Nom'), 'Kabila Marie');
    await tester.enterText(find.widgetWithText(TextField, 'Date de naissance'), '31/02/1971');
    await tester.tap(find.text('Enregistrer'));
    await tester.pumpAndSettle();
    expect(find.text('Écrivez la date de naissance comme 02/03/1971.'), findsOneWidget);
    await tester.enterText(find.widgetWithText(TextField, 'Date de naissance'), '2/3/1971');
    await tester.tap(find.text('Enregistrer'));
    await tester.pumpAndSettle();
    expect(jsonDecode(sent.single.body), {
      'patient': {'name': 'Kabila Marie', 'number': '', 'birth_date': '1971-03-02'},
    });
    expect(sent.single.url.path, '/api/breast/exams/${'c' * 32}');
    expect(find.text('Patiente : Kabila Marie · née le 02/03/1971'), findsOneWidget);
  });

  testWidgets('says so when the exam could not be kept, and offers nothing to change', (tester) async {
    await show(tester, {'saved': false, 'patient': null});
    expect(find.text("Pas gardé dans l'historique de cet ordinateur."), findsOneWidget);
    expect(find.text('Ajouter'), findsNothing);
  });
}
