// Importing images: what the system sends after a drop or a pick, through to the upload and the screen.
import 'dart:io';

import 'package:file_selector_platform_interface/file_selector_platform_interface.dart';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:plugin_platform_interface/plugin_platform_interface.dart';

import 'package:tala_health/features/breast/domain/models.dart';

import 'fixtures.dart';
import 'home_screen_test.dart' show pumpApp;

class FakePicker extends Fake with MockPlatformInterfaceMixin implements FileSelectorPlatform {
  FakePicker(this.paths);

  final List<String> paths;

  @override
  Future<List<XFile>> openFiles({
    List<XTypeGroup>? acceptedTypeGroups,
    String? initialDirectory,
    String? confirmButtonText,
  }) async =>
      [for (final p in paths) XFile(p)];
}

void main() {
  late Directory dir;
  late List<http.Request> uploads;
  late http.Client server;
  late Map<String, dynamic> Function(http.Request) answer;

  setUp(() {
    dir = Directory.systemTemp.createTempSync('tala');
    uploads = [];
    answer = (_) => analysisJson();
    server = MockClient((req) async {
      if (!req.url.path.endsWith('/analyses')) return json(casesJson);
      uploads.add(req);
      final body = answer(req);
      return json(body, body.containsKey('detail') ? 422 : 200);
    });
  });
  tearDown(() => dir.deleteSync(recursive: true));

  String file(String name) => (File('${dir.path}/$name')..createSync(recursive: true)..writeAsStringSync('x')).path;
  List<String> sentNames() => [
        for (final m in RegExp('filename="([^"]+)"').allMatches(String.fromCharCodes(uploads.single.bodyBytes))) m[1]!,
      ]..sort();

  /// File reading is real I/O, so let it finish outside the test's fake clock.
  Future<void> settle(WidgetTester tester) async {
    for (var i = 0; i < 40; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 5)));
      await tester.pump();
    }
    await tester.pumpAndSettle();
  }

  Future<void> send(WidgetTester tester, String method, Object args) =>
      tester.binding.defaultBinaryMessenger.handlePlatformMessage(
        'desktop_drop',
        const StandardMethodCodec().encodeMethodCall(MethodCall(method, args)),
        (_) {},
      );

  Future<void> drop(WidgetTester tester, List<String> paths, {Offset? at}) async {
    final where = at ?? tester.getCenter(find.textContaining('Déposer vos images'));
    await send(tester, 'entered', [where.dx, where.dy]);
    await tester.pump();
    await send(tester, 'updated', [where.dx, where.dy]);
    await tester.pump();
    if (Platform.isWindows) {
      await send(tester, 'performOperation', paths);
    } else {
      await send(tester, 'performOperation_macos', [
        for (final p in paths)
          {'path': p, 'apple-bookmark': null, 'isDirectory': Directory(p).existsSync(), 'fromPromise': false},
      ]);
    }
    await settle(tester);
  }

  testWidgets('dropping two views sends both and shows the result', (tester) async {
    await pumpApp(tester, server);
    await drop(tester, [file('vue_1.dcm'), file('vue_3')]);
    expect(sentNames(), ['vue_1.dcm', 'vue_3']);
    expect(find.textContaining('Image suspecte'), findsOneWidget);
  });

  testWidgets('a drop outside the drop zone does nothing', (tester) async {
    await pumpApp(tester, server);
    await drop(tester, [file('vue_1.dcm')], at: const Offset(5, 5));
    expect(uploads, isEmpty);
  });

  testWidgets('a drop while a dialog is open does nothing', (tester) async {
    await pumpApp(tester, server);
    final where = tester.getCenter(find.textContaining('Déposer vos images'));
    await tester.tap(find.byTooltip('Aide'));
    await tester.pumpAndSettle();
    await drop(tester, [file('vue_1.dcm')], at: where);
    expect(uploads, isEmpty);
  });

  testWidgets('dropping an exam folder sends the images inside it', (tester) async {
    await pumpApp(tester, server);
    file('examen/vue_1.dcm');
    file('examen/sous/vue_3.dcm');
    file('examen/.DS_Store');
    await drop(tester, ['${dir.path}/examen']);
    expect(sentNames(), ['vue_1.dcm', 'vue_3.dcm']);
  });

  testWidgets('a folder with too many files says so and sends nothing', (tester) async {
    await pumpApp(tester, server);
    for (var i = 0; i < 6; i++) {
      file('examen/$i.dcm');
    }
    await drop(tester, ['${dir.path}/examen']);
    expect(uploads, isEmpty);
    expect(find.textContaining('Importez au plus 4 images'), findsOneWidget);
  });

  testWidgets('a file that cannot be read gives an error instead of silence', (tester) async {
    await pumpApp(tester, server);
    await drop(tester, ['${dir.path}/disparu.dcm']);
    expect(uploads, isEmpty);
    expect(find.textContaining('disparu.dcm'), findsOneWidget);
  });

  testWidgets('the file picker sends the chosen images; cancelling does nothing', (tester) async {
    await pumpApp(tester, server);
    FileSelectorPlatform.instance = FakePicker([]);
    await tester.tap(find.text('Importer une mammographie'));
    await settle(tester);
    expect(uploads, isEmpty);
    FileSelectorPlatform.instance = FakePicker([file('vue_1.dcm')]);
    await tester.tap(find.text('Importer une mammographie'));
    await settle(tester);
    expect(sentNames(), ['vue_1.dcm']);
    expect(find.textContaining('Image suspecte'), findsOneWidget);
  });

  testWidgets('the missing view is added to the same exam', (tester) async {
    await pumpApp(tester, server);
    answer = (_) => analysisJson(score: 0.1, flagged: false, views: 1, outcome: 'incomplete', shown: ['R CC']);
    await drop(tester, [file('vue_1.dcm')]);
    uploads.clear();
    answer = (_) => analysisJson(score: 0.1, flagged: false, shown: ['R CC', 'R MLO', 'L CC', 'L MLO']);
    FileSelectorPlatform.instance = FakePicker([file('vue_3.dcm')]);
    await tester.ensureVisible(find.text('Ajouter les images manquantes'));
    await tester.tap(find.text('Ajouter les images manquantes'));
    await settle(tester);
    expect(sentNames(), ['vue_1.dcm', 'vue_3.dcm']);
    expect(find.textContaining('Pas de signe suspect'), findsOneWidget);
    expect(find.text('Ajouter les images manquantes'), findsNothing);
    expect(find.textContaining('Examen incomplet'), findsNothing);
  });

  testWidgets('several images chosen at once are all sent', (tester) async {
    await pumpApp(tester, server);
    final names = ['droit_CC.dcm', 'droit_MLO.dcm', 'gauche_CC.dcm', 'gauche_MLO.dcm'];
    FileSelectorPlatform.instance = FakePicker([for (final n in names) file(n)]);
    await tester.tap(find.text('Importer une mammographie'));
    await settle(tester);
    expect(sentNames(), names);
  });

  testWidgets('an incomplete exam says so and what is missing, even with an alert', (tester) async {
    await pumpApp(tester, server);
    answer = (_) => analysisJson(views: 1, shown: ['R CC']);
    await drop(tester, [file('droit_CC.dcm')]);
    expect(find.text('⚠ Examen incomplet : 1 vue sur 4'), findsOneWidget);
    for (final missing in ['Sein droit, oblique (MLO)', 'Sein gauche, de face (CC)', 'Sein gauche, oblique (MLO)']) {
      expect(find.text('•  $missing'), findsOneWidget);
    }
    expect(find.textContaining('Image suspecte'), findsOneWidget);
  });

  testWidgets('a file that names the breast is only asked for its view', (tester) async {
    await pumpApp(tester, server);
    answer = (_) => {
          'detail': {
            'message': 'Indiquez le sein et la vue de chaque image.',
            'labels_needed': [{'position': 0, 'name': 'a.dcm', 'side': 'L', 'preview': png}],
          },
        };
    await drop(tester, [file('a.dcm')]);
    await tester.tap(find.byType(DropdownButtonFormField<ViewLabel>));
    await tester.pumpAndSettle();
    expect(find.textContaining('Sein gauche,'), findsWidgets);
    expect(find.textContaining('Sein droit,'), findsNothing); // the comma: a demo case says "Sein droit · 39 ans"
  });

  group('images that do not say what they show', () {
    setUp(() => answer = (req) => String.fromCharCodes(req.bodyBytes).contains('name="labels"')
        ? analysisJson()
        : {
            'detail': {
              'message': 'Indiquez le sein et la vue de chaque image.',
              'labels_needed': [{'position': 0, 'name': 'a.png'}, {'position': 1, 'name': 'b.png'}],
            },
          });

    testWidgets('are named by the user, then analysed', (tester) async {
      await pumpApp(tester, server);
      await drop(tester, [file('a.png'), file('b.png')]);
      expect(find.text('Que montre chaque image ?'), findsOneWidget);
      uploads.clear();
      await tester.tap(find.widgetWithText(FilledButton, 'Analyser')); // disabled until both are named
      await settle(tester);
      expect(uploads, isEmpty);
      for (final (i, choice) in ['Sein droit, de face (CC)', 'Sein droit, oblique (MLO)'].indexed) {
        await tester.tap(find.byType(DropdownButtonFormField<ViewLabel>).at(i));
        await tester.pumpAndSettle();
        await tester.tap(find.text(choice).last);
        await tester.pumpAndSettle();
      }
      await tester.tap(find.widgetWithText(FilledButton, 'Analyser'));
      await settle(tester);
      expect(String.fromCharCodes(uploads.single.bodyBytes),
          contains('{"0":{"side":"R","view":"CC"},"1":{"side":"R","view":"MLO"}}'));
      expect(find.textContaining('Image suspecte'), findsOneWidget);
    });

    testWidgets('are not analysed when the user cancels', (tester) async {
      await pumpApp(tester, server);
      await drop(tester, [file('a.png'), file('b.png')]);
      await tester.tap(find.text('Annuler'));
      await settle(tester);
      expect(uploads.length, 1);
      expect(find.text('Que montre chaque image ?'), findsNothing);
    });
  });
}
