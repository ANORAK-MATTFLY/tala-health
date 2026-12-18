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
  Future<XFile?> openFile({
    List<XTypeGroup>? acceptedTypeGroups,
    String? initialDirectory,
    String? confirmButtonText,
  }) async =>
      paths.isEmpty ? null : XFile(paths.single);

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
  late List<http.Request> uploads, inspected;
  late http.Client server;
  late Map<String, dynamic> Function(http.Request) answer;

  setUp(() {
    dir = Directory.systemTemp.createTempSync('tala');
    uploads = [];
    inspected = [];
    answer = (_) => analysisJson();
    server = MockClient((req) async {
      if (req.url.path.endsWith('/views')) {
        inspected.add(req);
        return json([for (final name in names(req)) describe(name)]);
      }
      if (!req.url.path.endsWith('/analyses')) return json(casesJson);
      uploads.add(req);
      final body = answer(req);
      return json(body, body.containsKey('detail') ? 422 : 200);
    });
  });
  tearDown(() => dir.deleteSync(recursive: true));

  String file(String name) => (File('${dir.path}/$name')..createSync(recursive: true)..writeAsStringSync('x')).path;
  List<String> sentNames() => names(uploads.single); // in the order sent
  String sentLabels() => RegExp(r'name="labels"\r\n\r\n(.*)\r\n').firstMatch(body(uploads.single))?[1] ?? '';

  /// File reading is real I/O, so let it finish outside the test's fake clock.
  Future<void> settle(WidgetTester tester) async {
    for (var i = 0; i < 40; i++) {
      await tester.runAsync(() => Future<void>.delayed(const Duration(milliseconds: 5)));
      await tester.pump();
    }
    await tester.pumpAndSettle();
  }

  Future<Offset> slot(WidgetTester tester, ViewLabel view) async {
    await tester.ensureVisible(find.text(view.text));
    await tester.pumpAndSettle();
    return tester.getCenter(find.text(view.text));
  }

  Future<void> analyse(WidgetTester tester) async {
    final button = find.textContaining('Analyser l');
    await tester.ensureVisible(button);
    await tester.tap(button);
    await settle(tester);
  }

  Future<void> send(WidgetTester tester, String method, Object args) =>
      tester.binding.defaultBinaryMessenger.handlePlatformMessage(
        'desktop_drop',
        const StandardMethodCodec().encodeMethodCall(MethodCall(method, args)),
        (_) {},
      );

  Future<void> drop(WidgetTester tester, List<String> paths, {Offset? at}) async {
    final where = at ?? await slot(tester, ViewLabel.rightCc);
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

  testWidgets('a folder goes each image to its view, then the views are analysed in order', (tester) async {
    await pumpApp(tester, server);
    file('examen/LMLO.dcm');
    file('examen/sous/RCC.dcm');
    file('examen/.DS_Store');
    await drop(tester, ['${dir.path}/examen'], at: await slot(tester, ViewLabel.leftCc));
    expect(uploads, isEmpty); // nothing is analysed before the doctor asks
    expect(find.text('LMLO.dcm'), findsOneWidget);
    expect(find.text('RCC.dcm'), findsOneWidget);
    expect(find.text('✓ Le fichier confirme cette vue'), findsNWidgets(2));
    expect(find.text('2 vues sur 4'), findsOneWidget);
    await analyse(tester);
    expect(sentNames(), ['RCC.dcm', 'LMLO.dcm']);
    expect(sentLabels(), '');
    expect(find.textContaining('Image suspecte'), findsOneWidget);
  });

  testWidgets('a picture is named by the place it is dropped on', (tester) async {
    await pumpApp(tester, server);
    await drop(tester, [file('photo.png')], at: await slot(tester, ViewLabel.leftMlo));
    expect(find.text("Le fichier ne précise pas la vue : sa case l'indique"), findsOneWidget);
    await drop(tester, [file('RCC.dcm')]);
    await analyse(tester);
    expect(sentNames(), ['RCC.dcm', 'photo.png']);
    expect(sentLabels(), '{"1":{"side":"L","view":"MLO"}}');
  });

  testWidgets('pictures dropped together are not placed, and it says why', (tester) async {
    await pumpApp(tester, server);
    file('photos/a.png');
    file('photos/b.png');
    await drop(tester, ['${dir.path}/photos']);
    expect(find.textContaining('« a.png », « b.png » ne disent pas quelle vue'), findsOneWidget);
    expect(find.text('0 vue sur 4'), findsOneWidget);
    await analyse(tester);
    expect(uploads, isEmpty);
  });

  testWidgets('a file in the wrong place must be moved before the analysis', (tester) async {
    await pumpApp(tester, server);
    await drop(tester, [file('RMLO.dcm')]);
    expect(find.text('Le fichier indique : sein droit, oblique (MLO)'), findsOneWidget);
    await analyse(tester);
    expect(uploads, isEmpty);
    await tester.ensureVisible(find.text('Le placer en MLO droit'));
    await tester.tap(find.text('Le placer en MLO droit'));
    await tester.pumpAndSettle();
    expect(find.text('✓ Le fichier confirme cette vue'), findsOneWidget);
    expect(find.text(ViewLabel.rightCc.text), findsOneWidget); // empty again
    await analyse(tester);
    expect(sentNames(), ['RMLO.dcm']);
  });

  testWidgets('an image can be replaced or removed; a new exam empties every place', (tester) async {
    await pumpApp(tester, server);
    await drop(tester, [file('RCC.dcm')]);
    FileSelectorPlatform.instance = FakePicker([file('RCCbis.dcm')]);
    await tester.ensureVisible(find.text('Remplacer'));
    await tester.tap(find.text('Remplacer'));
    await settle(tester);
    expect(find.text('RCCbis.dcm'), findsOneWidget);
    await tester.tap(find.text('Retirer'));
    await tester.pumpAndSettle();
    expect(find.text('0 vue sur 4'), findsOneWidget);

    await drop(tester, [file('LCC.dcm')], at: await slot(tester, ViewLabel.leftCc));
    await analyse(tester);
    expect(find.textContaining('Image suspecte'), findsOneWidget); // the result takes the place of the first screen
    await tester.tap(find.widgetWithText(FilledButton, 'Nouvel examen'));
    await tester.pumpAndSettle();
    expect(find.text('0 vue sur 4'), findsOneWidget);
    expect(find.text('LCC.dcm'), findsNothing);
  });

  testWidgets('a drop outside the places does nothing', (tester) async {
    await pumpApp(tester, server);
    await drop(tester, [file('RCC.dcm')], at: const Offset(5, 5));
    expect(inspected, isEmpty);
  });

  testWidgets('a drop while a dialog is open does nothing', (tester) async {
    await pumpApp(tester, server);
    final where = await slot(tester, ViewLabel.rightCc);
    await tester.tap(find.byTooltip('Aide'));
    await tester.pumpAndSettle();
    await drop(tester, [file('RCC.dcm')], at: where);
    expect(inspected, isEmpty);
  });

  testWidgets('a folder with too many files says so and reads nothing', (tester) async {
    await pumpApp(tester, server);
    for (var i = 0; i < 6; i++) {
      file('examen/R$i.dcm');
    }
    await drop(tester, ['${dir.path}/examen']);
    expect(inspected, isEmpty);
    expect(find.textContaining('Importez au plus 4 images'), findsOneWidget);
  });

  testWidgets('a file that cannot be read gives an error instead of silence', (tester) async {
    await pumpApp(tester, server);
    await drop(tester, ['${dir.path}/disparu.dcm']);
    expect(find.textContaining('disparu.dcm'), findsOneWidget);
    await drop(tester, [file('bad.dcm'), file('LCC.dcm')]);
    expect(find.textContaining('bad.dcm : Fichier DICOM illisible.'), findsOneWidget);
    expect(find.text('LCC.dcm'), findsOneWidget); // the other one is placed
  });

  testWidgets('each place chooses its own image; cancelling does nothing', (tester) async {
    await pumpApp(tester, server);
    FileSelectorPlatform.instance = FakePicker([]);
    final choose = find.text("Choisir l'image");
    await tester.ensureVisible(choose.at(1));
    await tester.tap(choose.at(1)); // the second place: left CC
    await settle(tester);
    expect(inspected, isEmpty);
    FileSelectorPlatform.instance = FakePicker([file('photo.png')]);
    await tester.tap(choose.at(1));
    await settle(tester);
    await analyse(tester);
    expect(sentLabels(), '{"0":{"side":"L","view":"CC"}}');
  });

  testWidgets('an incomplete exam says what is missing, and leads back to its places', (tester) async {
    await pumpApp(tester, server);
    answer = (_) => analysisJson(views: 1, shown: ['R CC']);
    await drop(tester, [file('RCC.dcm')]);
    await analyse(tester);
    expect(find.text('⚠ Examen incomplet : 1 vue sur 4'), findsOneWidget);
    for (final missing in ['Sein droit, oblique (MLO)', 'Sein gauche, de face (CC)', 'Sein gauche, oblique (MLO)']) {
      expect(find.text('•  $missing'), findsOneWidget);
    }
    expect(find.textContaining('Image suspecte'), findsOneWidget);
    await tester.ensureVisible(find.text('Ajouter les images manquantes'));
    await tester.tap(find.text('Ajouter les images manquantes'));
    await tester.pumpAndSettle();
    expect(find.text('RCC.dcm'), findsOneWidget); // back to the places, with the exam's images
    expect(find.text('1 vue sur 4'), findsOneWidget);
    await drop(tester, [file('RMLO.dcm')], at: await slot(tester, ViewLabel.rightMlo));
    uploads.clear();
    await analyse(tester);
    expect(sentNames(), ['RCC.dcm', 'RMLO.dcm']);
  });
}

List<String> names(http.Request req) =>
    [for (final m in RegExp('filename="([^"]+)"').allMatches(body(req))) m[1]!];

String body(http.Request req) => String.fromCharCodes(req.bodyBytes);

/// Like the server's: 'RCC.dcm' is a right CC, 'L…' left, 'MLO' in the name the oblique view; a picture says
/// nothing; 'bad…' cannot be read.
Map<String, dynamic> describe(String name) => {
      'name': name,
      'side': name.endsWith('.dcm') && !name.startsWith('bad') ? name[0] : '',
      'view': !name.endsWith('.dcm') || name.startsWith('bad') ? '' : name.contains('MLO') ? 'MLO' : 'CC',
      'kind': name.endsWith('.dcm') ? 'dicom' : 'image',
      'preview': name.startsWith('bad') ? '' : png,
      'problem': name.startsWith('bad') ? 'Fichier DICOM illisible.' : '',
    };
