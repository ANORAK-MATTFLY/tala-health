// Importing images: what the system sends after a drop or a pick, through to the upload and the screen.
import 'dart:io';

import 'package:file_selector_platform_interface/file_selector_platform_interface.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:plugin_platform_interface/plugin_platform_interface.dart';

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

  setUp(() {
    dir = Directory.systemTemp.createTempSync('tala');
    uploads = [];
    server = MockClient((req) async {
      if (!req.url.path.endsWith('/analyses')) return json(casesJson);
      uploads.add(req);
      return json(analysisJson());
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
    final where = at ?? tester.getCenter(find.textContaining('Déposer votre image'));
    await send(tester, 'entered', [where.dx, where.dy]);
    await tester.pump();
    await send(tester, 'updated', [where.dx, where.dy]);
    await tester.pump();
    await send(tester, 'performOperation_macos', [
      for (final p in paths)
        {'path': p, 'apple-bookmark': null, 'isDirectory': Directory(p).existsSync(), 'fromPromise': false},
    ]);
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
    final where = tester.getCenter(find.textContaining('Déposer votre image'));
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
}
