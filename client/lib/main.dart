import 'package:flutter/material.dart';

import 'core/settings.dart';
import 'core/theme.dart';
import 'features/breast/data/tala_api.dart';
import 'features/breast/presentation/analysis_controller.dart';
import 'features/breast/presentation/home_screen.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final settings = await ServerSettings.load();
  runApp(TalaApp(settings: settings, controller: AnalysisController(TalaApi(settings.url))));
}

class TalaApp extends StatelessWidget {
  const TalaApp({super.key, required this.settings, required this.controller});

  final ServerSettings settings;
  final AnalysisController controller;

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'TALA Health',
        debugShowCheckedModeBanner: false,
        theme: buildTheme(Brightness.light),
        darkTheme: buildTheme(Brightness.dark),
        home: HomeScreen(settings: settings, controller: controller),
      ); // MaterialAPP
}
