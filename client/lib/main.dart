import 'dart:async';

import 'package:flutter/material.dart';

import 'core/local_server.dart';
import 'core/settings.dart';
import 'core/theme.dart';
import 'features/account/local_server_screen.dart';
import 'features/account/login_screen.dart';
import 'features/account/session.dart';
import 'features/account/register_screen.dart';
import 'features/breast/data/tala_api.dart';
import 'features/breast/presentation/home_screen.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final settings = await ServerSettings.load(local: LocalServer.find());
  runApp(TalaApp(settings: settings, session: Session(TalaApi(settings.url))));
}

class TalaApp extends StatefulWidget {
  const TalaApp({super.key, required this.settings, required this.session});

  final ServerSettings settings;
  final Session session;

  @override
  State<TalaApp> createState() => _TalaAppState();
}

class _TalaAppState extends State<TalaApp> {
  late final _changes = Listenable.merge([widget.settings, widget.settings.local]);

  @override
  void initState() {
    super.initState();
    _changes.addListener(_connect);
    _connect();
  }

  @override
  void dispose() {
    _changes.removeListener(_connect);
    super.dispose();
  }

  /// Follows the settings: runs the server inside the app only when it is used, and talks to the chosen one.
  void _connect() {
    final settings = widget.settings;
    final local = settings.local;
    if (settings.useLocal) {
      local!.hospitalServer = settings.hospitalServer;
      if (local.url == null && local.failure == null) unawaited(local.start());
    } else {
      local?.stop();
    }
    final url = settings.activeUrl;
    if (url != null) widget.session.useServer(url);
  }

  @override
  Widget build(BuildContext context) => MaterialApp(
        title: 'TALA Health',
        debugShowCheckedModeBanner: false,
        theme: buildTheme(Brightness.light),
        darkTheme: buildTheme(Brightness.dark),
        home: ListenableBuilder(
          listenable: Listenable.merge([_changes, widget.session]),
          builder: (context, _) {
            final ServerSettings settings = widget.settings;
            if (settings.activeUrl == null) return LocalServerScreen(settings: settings);
            if (widget.session.account != null) return HomeScreen(settings: settings, session: widget.session);
            if (settings.useLocal && settings.local!.setupNeeded) {
              return RegisterScreen(settings: settings, session: widget.session, first: true);
            }
            return LoginScreen(settings: settings, session: widget.session);
          },
        ),
      );
}
