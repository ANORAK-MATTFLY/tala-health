// The desktop app against a running TALA server with the real model (not run in CI). From client/:
//   flutter test integration_test -d macos --dart-define=TALA_SERVER=http://127.0.0.1:8000
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:tala_health/core/settings.dart';
import 'package:tala_health/features/breast/data/tala_api.dart';
import 'package:tala_health/features/breast/presentation/analysis_controller.dart';
import 'package:tala_health/main.dart';

const server = String.fromEnvironment('TALA_SERVER', defaultValue: 'http://127.0.0.1:8000');

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('demo case A runs end to end', (tester) async {
    final shot = GlobalKey();
    final controller = AnalysisController(TalaApi(server));
    await tester.pumpWidget(
      RepaintBoundary(key: shot, child: TalaApp(settings: await ServerSettings.load(), controller: controller)),
    );
    Future<void> waitFor(bool Function() done) async {
      for (var i = 0; i < 600 && !done(); i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
      expect(done(), isTrue);
      for (var i = 0; i < 10; i++) {
        await tester.pump(const Duration(milliseconds: 100));
      }
    }

    Future<void> screenshot(String name) async {
      final boundary = shot.currentContext!.findRenderObject()! as RenderRepaintBoundary;
      final png = await (await boundary.toImage(pixelRatio: 1.5)).toByteData(format: ui.ImageByteFormat.png);
      final file = File('${Directory.systemTemp.path}/$name.png')..writeAsBytesSync(png!.buffer.asUint8List());
      debugPrint('SCREENSHOT ${file.path}');
    }

    await waitFor(() => controller.cases.isNotEmpty);
    await screenshot('home');
    await tester.ensureVisible(find.text('Cas A'));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.tap(find.text('Cas A'));
    await waitFor(() => controller.result != null);
    expect(controller.result!.breasts.single.flagged, isTrue);
    expect(find.textContaining('Image suspecte'), findsOneWidget);
    await screenshot('result');
    await tester.ensureVisible(find.text('Cette vue').first);
    await waitFor(() => true);
    await screenshot('view');
    await tester.ensureVisible(find.text('Quelle confiance accorder à ce résultat ?'));
    await waitFor(() => true);
    await screenshot('confidence');
  });
}
