import 'dart:io';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:tala_health/core/theme.dart';
import 'package:tala_health/features/release_notes/release_notes.dart';
import 'package:tala_health/features/release_notes/release_notes_dialog.dart';

import 'fixtures.dart';
import 'home_screen_test.dart' show pumpApp;

void main() {
  setUp(rootBundle.clear); // it keeps files between tests, whose clocks are separate: the next one would wait for ever

  final files = {
    for (final file in Directory('assets/release_notes').listSync().whereType<File>())
      file.uri.pathSegments.last.replaceAll('.md', ''): file.readAsStringSync(),
  };

  test('versions are compared as numbers', () {
    expect(['1.9.0', '1.10.0', '1.2.3', '1.2.0']..sort(compareVersions), ['1.2.0', '1.2.3', '1.9.0', '1.10.0']);
  });

  test('every published version has its notes', () {
    final history = File('../docs/releasing.md').readAsStringSync();
    final published = RegExp(r'^### v(\d+\.\d+\.\d+)', multiLine: true).allMatches(history).map((m) => m[1]).toList();
    expect(published, isNotEmpty);
    expect(files.keys, containsAll(published));
  });

  files.forEach((version, text) {
    test('the notes of $version only use what the app can show', () {
      final lines = NoteLine.parse(text);
      expect(lines[0].kind, LineKind.title);
      expect(lines[0].spans, [('TALA Health $version', false)]);
      expect(lines[1].kind, LineKind.date);
      expect(text, contains('## À savoir'));
      expect(text, contains("ne remplace pas l'avis d'un radiologue"));
      expect(RegExp(r'\*\*').allMatches(text).length.isEven, isTrue);
      for (final line in lines) {
        final shown = line.spans.map((s) => s.$1).join();
        expect(shown, isNot(matches(RegExp(r'[*#|<>\[\]]'))), reason: shown);
      }
    });
  });

  Future<void> pump(WidgetTester tester, String installed) async {
    await tester.pumpWidget(MaterialApp(
      theme: buildTheme(Brightness.light),
      home: Builder(
        builder: (context) => TextButton(onPressed: () => showReleaseNotes(context, installed: installed), child: const Text('x')),
      ),
    ));
    await tester.tap(find.text('x'));
    await tester.pumpAndSettle();
  }

  testWidgets('the version in use is open and marked; the others can be read too', (tester) async {
    await pump(tester, '1.1.0');
    expect(find.text('Celle que vous utilisez'), findsOneWidget);
    expect(find.textContaining('Comptes personnels', findRichText: true), findsOneWidget);
    expect(find.textContaining('Première version', findRichText: true), findsNothing);
    await tester.ensureVisible(find.text('Version 1.0.0'));
    await tester.tap(find.text('Version 1.0.0'));
    await tester.pumpAndSettle();
    expect(find.textContaining('Première version', findRichText: true), findsOneWidget);
  });

  testWidgets('a version without notes says so, and the latest ones are shown', (tester) async {
    await pump(tester, '0.0.1');
    expect(find.textContaining('dont les notes manquent'), findsOneWidget);
    expect(find.text('Celle que vous utilisez'), findsNothing);
  });

  testWidgets('a doctor finds them in the account menu and in the help, also in a narrow window', (tester) async {
    await pumpApp(tester, fakeServer(analysisJson()), size: const Size(480, 800));
    await tester.tap(find.byTooltip('Dr Mbuyi, Médecin'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Notes de version'));
    await tester.pumpAndSettle();
    expect(find.text('Version 1.0.0'), findsOneWidget);
    await tester.tap(find.text('Fermer'));
    await tester.pumpAndSettle();
    await tester.tap(find.byTooltip('Aide'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Notes de version'));
    await tester.pumpAndSettle();
    expect(find.text('Version 1.2.0'), findsOneWidget);
  });
}
