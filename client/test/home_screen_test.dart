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

/// The app, already signed in.
Future<void> pumpApp(WidgetTester tester, http.Client client, {Size size = const Size(1200, 900)}) async {
  tester.view.physicalSize = size;
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  SharedPreferences.setMockInitialValues({});
  final settings = await ServerSettings.load();
  final session = Session(TalaApi(settings.url, client: withLogin(client)));
  await session.signIn('HGR Kinshasa', '4826');
  await tester.pumpWidget(TalaApp(settings: settings, session: session));
  await tester.pumpAndSettle();
}

Future<void> runCaseA(WidgetTester tester) async {
  await tester.ensureVisible(find.text('Cas A'));
  await tester.tap(find.text('Cas A'));
  await tester.pumpAndSettle();
}

void main() {
  redesign();
  testWidgets('a caught cancer: verdict, percentage with its warning, and the real diagnosis', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson(truth: 'Malignant')));
    await runCaseA(tester);
    expect(find.textContaining('Image suspecte'), findsOneWidget);
    expect(find.text('85 %'), findsWidgets);
    expect(find.textContaining('Dans cette étude, 1 sein sur 2 avait un cancer'), findsOneWidget);
    expect(find.textContaining('a bien signalé ce cancer'), findsOneWidget);
  });

  testWidgets('a missed cancer: never reads as an all-clear', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson(score: 0.161, flagged: false, rate: 0.4, truth: 'Malignant')));
    await runCaseA(tester);
    expect(find.textContaining('Pas de signe suspect détecté'), findsOneWidget);
    expect(find.textContaining("Cela n'exclut pas un cancer", findRichText: true), findsOneWidget);
    expect(find.textContaining("n'a pas signalé ce cancer"), findsOneWidget);
  });

  testWidgets('server down: says so and offers to retry or change the address', (tester) async {
    await pumpApp(tester, MockClient((_) async => throw http.ClientException('refused')));
    expect(find.textContaining('Impossible de joindre le serveur TALA'), findsOneWidget);
    expect(find.text('Réessayer'), findsOneWidget);
    await tester.ensureVisible(find.text("Changer l'adresse du serveur"));
    await tester.tap(find.text("Changer l'adresse du serveur"));
    await tester.pumpAndSettle();
    expect(find.text('Adresse du serveur TALA'), findsOneWidget);
  });

  testWidgets('other exam types are marked as coming soon', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson()));
    await tester.tap(find.text('Prostate'));
    await tester.pumpAndSettle();
    expect(find.text('Bientôt disponible'), findsOneWidget);
    expect(find.text('Importer une mammographie'), findsNothing);
  });

  testWidgets('lays out in a narrow window', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson(truth: 'Malignant')), size: const Size(480, 800));
    await runCaseA(tester);
    expect(tester.takeException(), isNull);
  });

  testWidgets('one view without signs is never shown as a result', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson(score: 0.1, flagged: false, rate: 0.35, views: 1, outcome: 'incomplete', shown: ['R CC'])));
    await runCaseA(tester);
    expect(find.textContaining('Pas de résultat'), findsOneWidget);
    expect(find.textContaining('environ 1 cancer sur 4', findRichText: true), findsOneWidget);
    expect(find.textContaining('Pas de signe suspect'), findsNothing);
  });

  testWidgets('an alert on one view is still shown, and asks for the other', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson(views: 1, shown: ['R CC'])));
    await runCaseA(tester);
    expect(find.textContaining('Image suspecte'), findsOneWidget);
    expect(find.textContaining('Ajoutez la deuxième vue', findRichText: true), findsOneWidget);
  });

  testWidgets('says which breast was not analysed', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson(truth: 'Malignant')));
    await runCaseA(tester);
    expect(find.text("Le sein gauche n'a pas été analysé."), findsOneWidget);
    expect(find.textContaining('Examen incomplet'), findsNothing); // a demo case shows one breast on purpose
  });
}

// The redesign: one screen to give an exam, another for its result.
void redesign() {
  testWidgets('the result takes the place of the first screen, until a new exam is asked for', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson(truth: 'Malignant')));
    expect(find.text('Nouvel examen'), findsOneWidget); // the title of the first screen
    await runCaseA(tester);
    expect(find.text("Résultat de l'examen"), findsOneWidget);
    expect(find.text('Importer une mammographie'), findsNothing);
    await tester.tap(find.widgetWithText(FilledButton, 'Nouvel examen'));
    await tester.pumpAndSettle();
    expect(find.text('Importer une mammographie'), findsOneWidget);
    expect(find.textContaining('Image suspecte'), findsNothing);
  });

  testWidgets('a result is read on a dark ground, which the user can turn light', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson()));
    Brightness ground() => Theme.of(tester.element(find.byType(Scaffold).first)).brightness;
    expect(ground(), Brightness.light);
    await runCaseA(tester);
    expect(ground(), Brightness.dark);
    await tester.tap(find.byTooltip('Fond clair'));
    await tester.pumpAndSettle();
    expect(ground(), Brightness.light);
  });
}
