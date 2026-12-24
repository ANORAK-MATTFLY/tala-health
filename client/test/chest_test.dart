// The chest CT scan: whether it is offered, the folder that is sent, and how its result reads.
import 'dart:io';

import 'package:file_selector_platform_interface/file_selector_platform_interface.dart';
import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:plugin_platform_interface/plugin_platform_interface.dart';
import 'package:tala_health/core/wording.dart';
import 'package:tala_health/features/breast/data/picked_files.dart';
import 'package:tala_health/features/breast/data/tala_api.dart';

import 'fixtures.dart';
import 'home_screen_test.dart' show pumpApp;

class FakeFolderPicker extends Fake with MockPlatformInterfaceMixin implements FileSelectorPlatform {
  FakeFolderPicker(this.folder);

  final String? folder;

  @override
  Future<String?> getDirectoryPath({String? initialDirectory, String? confirmButtonText}) async => folder;

  @override
  Future<String?> getDirectoryPathWithOptions(FileDialogOptions options) async => folder;
}

/// Same shape as backend/src/tala/api/schemas.py (ChestAnalysisOut).
Map<String, dynamic> scanJson({List<String> warnings = const [], Map<String, String>? patient}) => {
      'patient': patient ?? {'name': 'Mbuyi Jean', 'number': '12', 'birth_date': '1960-03-02', 'study_date': '2026-12-24'},
      'slices': 194,
      'risks': [
        for (final (i, risk) in [0.004, 0.012, 0.072, 0.079, 0.096, 0.136].indexed) {'years': i + 1, 'risk': risk},
      ],
      'warnings': warnings,
      'problems': [
        for (final name in ['a', 'b', 'c']) {'name': name, 'problem': "Ce n'est pas une coupe horizontale."},
        {'name': 'DICOMDIR', 'problem': "Ce n'est pas un fichier DICOM lisible."},
      ],
      'model': 'Sybil',
      'population': "Il n'a pas été évalué sur des patients africains.",
    };

void main() {
  late Directory dir;
  late List<http.Request> sent;

  setUp(() {
    dir = Directory.systemTemp.createTempSync('tala');
    sent = [];
  });
  tearDown(() => dir.deleteSync(recursive: true));

  http.Client server({bool installed = true, http.Response Function()? answer}) => MockClient((req) async {
        if (req.url.path == '/api/chest') return json({'installed': installed});
        if (req.url.path == '/api/chest/analyses') {
          sent.add(req);
          return (answer ?? () => json(scanJson()))();
        }
        return json(casesJson);
      });

  Future<void> openLung(WidgetTester tester, http.Client client, {Size size = const Size(1200, 1400)}) async {
    await pumpApp(tester, client, size: size);
    await tester.tap(find.text('Cancer du poumon'));
    await tester.pumpAndSettle();
  }

  Future<void> choose(WidgetTester tester, {int slices = 6}) async {
    for (var i = 0; i < slices; i++) {
      File('${dir.path}/series/$i.dcm')
        ..createSync(recursive: true)
        ..writeAsStringSync('x');
    }
    FileSelectorPlatform.instance = FakeFolderPicker('${dir.path}/series');
    await tester.ensureVisible(find.text('Choisir le dossier'));
    await tester.tap(find.text('Choisir le dossier'));
    for (var i = 0; i < 40; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 5))); // real files
      await tester.pump();
    }
    await tester.pumpAndSettle();
  }

  testWidgets('sends every slice of the folder, and gives the risk of each year', (tester) async {
    await openLung(tester, server());
    await choose(tester);
    expect(RegExp('name="files"').allMatches(String.fromCharCodes(sent.single.bodyBytes)).length, 6);
    expect(find.text('Résultat du scanner'), findsOneWidget);
    expect(find.text('Patient : Mbuyi Jean · 12 · scanner du 24/12/2026 · 194 coupes'), findsOneWidget);
    expect(find.textContaining('environ 14 ont eu un cancer du poumon dans les 6 ans'), findsOneWidget);
    expect(find.text('moins de 1 sur 100'), findsOneWidget);
    expect(find.text('14 sur 100'), findsOneWidget);
  });

  testWidgets('never reads as an all-clear or an alert, and says it is not kept', (tester) async {
    await openLung(tester, server(answer: () => json(scanJson(warnings: ['Produit de contraste.']))));
    await choose(tester);
    expect(find.textContaining("Un risque faible n'exclut pas un cancer"), findsOneWidget);
    expect(find.textContaining('patients africains'), findsOneWidget);
    expect(find.textContaining("pas gardé dans l'historique"), findsOneWidget);
    expect(find.text('Produit de contraste.'), findsOneWidget);
    expect(find.textContaining('suspect'), findsNothing);
    expect(find.textContaining('Mammo-CLIP', findRichText: true), findsNothing); // another model, another licence
  });

  testWidgets('files left out for the same reason are said once', (tester) async {
    await openLung(tester, server());
    await choose(tester);
    expect(find.text("•  3 fichiers : Ce n'est pas une coupe horizontale."), findsOneWidget);
    expect(find.text("•  DICOMDIR : Ce n'est pas un fichier DICOM lisible."), findsOneWidget);
  });

  testWidgets('a new exam goes back to the import, and breast is untouched', (tester) async {
    await openLung(tester, server());
    await choose(tester);
    await tester.tap(find.widgetWithText(FilledButton, 'Nouvel examen'));
    await tester.pumpAndSettle();
    expect(find.text('Choisir le dossier'), findsOneWidget);
    await tester.tap(find.text('Cancer du sein'));
    await tester.pumpAndSettle();
    expect(find.text("Choisir l'image"), findsWidgets);
  });

  testWidgets('says why a scan is refused, and lets the user try again', (tester) async {
    await openLung(
        tester,
        server(
            answer: () => json({
                  'detail': {'message': 'Il manque des coupes dans cette série.', 'files': <Object>[]},
                }, 422)));
    await choose(tester);
    expect(find.text('Il manque des coupes dans cette série.'), findsOneWidget);
    expect(find.text('Choisir le dossier'), findsOneWidget);
  });

  testWidgets('is not offered where it is not installed', (tester) async {
    await openLung(tester, server(installed: false));
    expect(find.text('Bientôt disponible'), findsOneWidget);
    expect(find.text('Choisir le dossier'), findsNothing);
  });

  testWidgets('a server that does not answer: says so, and offers to retry', (tester) async {
    await openLung(
        tester,
        MockClient((req) async =>
            req.url.path == '/api/chest' ? throw http.ClientException('refused') : json(casesJson)));
    expect(find.textContaining('Impossible de joindre le serveur TALA'), findsOneWidget);
    expect(find.text('Réessayer'), findsOneWidget);
    expect(find.text('Choisir le dossier'), findsNothing);
  });

  testWidgets('lays out in a narrow window', (tester) async {
    await openLung(tester, server(), size: const Size(480, 800));
    await choose(tester);
    expect(find.text('Résultat du scanner'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  test('refuses too many files, or too much, before reading them', () async {
    final files = [
      for (var i = 0; i < 3; i++) XFile((File('${dir.path}/$i')..writeAsStringSync('xxxx')).path),
    ];
    Matcher says(String text) => throwsA(isA<TalaApiException>().having((e) => e.message, 'message', contains(text)));
    await expectLater(readPickedFiles(files, max: 2), says('au plus 2 images'));
    await expectLater(readPickedFiles(files, max: 3, maxBytes: 11), says('trop volumineux'));
    expect(await readPickedFiles(files, max: 3, maxBytes: 12), hasLength(3));
  });

  test('wording of small risks', () {
    expect([0.0, 0.0099, 0.01, 0.136].map(riskIn100),
        ['moins de 1 sur 100', 'moins de 1 sur 100', '1 sur 100', '14 sur 100']);
    expect(peopleIn100(0.004), "moins d'une a eu");
  });
}
