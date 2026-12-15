// The desktop app against a running TALA server with the real model (not run in CI). From client/:
//   flutter test integration_test -d macos --dart-define=TALA_SERVER=http://127.0.0.1:8000 \
//     "--dart-define=TALA_HOSPITAL=<name>" --dart-define=TALA_PIN=<pin>
import 'dart:io';
import 'dart:ui' as ui;

import 'package:flutter/material.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:integration_test/integration_test.dart';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:tala_health/core/settings.dart';
import 'package:tala_health/features/account/session.dart';
import 'package:tala_health/features/breast/data/tala_api.dart';
import 'package:tala_health/main.dart';

const server = String.fromEnvironment('TALA_SERVER', defaultValue: 'http://127.0.0.1:8000');
const hospital = String.fromEnvironment('TALA_HOSPITAL');
const pin = String.fromEnvironment('TALA_PIN');

void main() {
  IntegrationTestWidgetsFlutterBinding.ensureInitialized();

  testWidgets('demo case A runs end to end', (tester) async {
    final shot = GlobalKey();
    SharedPreferences.setMockInitialValues({}); // not the settings of the installed app
    final settings = await ServerSettings.load();
    await settings.setUrl(server);
    final session = Session(TalaApi(settings.url));
    await tester.pumpWidget(
      RepaintBoundary(key: shot, child: TalaApp(settings: settings, session: session)),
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

    await waitFor(() => find.text('Se connecter').evaluate().isNotEmpty);
    await screenshot('login');
    await tester.enterText(find.byType(TextField).first, hospital);
    await tester.enterText(find.byType(TextField).last, pin);
    await tester.tap(find.text('Se connecter'));
    await waitFor(() => find.text('Cas A').evaluate().isNotEmpty);
    await screenshot('home');
    await tester.ensureVisible(find.text('Cas A'));
    await tester.pump(const Duration(milliseconds: 300));
    await tester.tap(find.text('Cas A'));
    await waitFor(() => find.text("Résultat de l'analyse").evaluate().isNotEmpty);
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
