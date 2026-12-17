import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../breast/data/tala_api.dart';

/// An update, as the server inside the app sees it (backend/src/tala/api/update_views.py).
class UpdateState {
  UpdateState.fromJson(Map<String, dynamic> json)
      : version = (json['available'] as Map?)?['version'] as String?,
        notes = (json['available'] as Map?)?['notes'] as String? ?? '',
        approved = json['approved'] as bool? ?? false,
        ready = json['ready'] as bool? ?? false,
        installable = json['installable'] as bool? ?? false,
        progress = (json['progress'] as num? ?? 0).toDouble(),
        problem = json['problem'] as String? ?? '';

  /// The new version; null when there is none.
  final String? version;
  final String notes, problem;

  /// By an administrator of the hospital.
  final bool approved;

  /// The hospital server has it, or this computer when it is used alone.
  final bool ready;

  /// Its installer is on this computer, and was checked.
  final bool installable;
  final double progress;
}

/// Opens the installer. On Windows the app must close, as the installer replaces its files.
Future<void> startInstaller(String path) async {
  if (Platform.isWindows) {
    await Process.start(path, const [], mode: ProcessStartMode.detached);
    exit(0);
  }
  await Process.start('/usr/bin/open', [path]);
}

/// Offers an update. Nothing is installed unless an administrator allowed it and the person here agrees, and never during
/// an analysis.
class UpdateCard extends StatefulWidget {
  const UpdateCard({super.key, required this.api, required this.isAdministrator, required this.busy, this.start = startInstaller});

  final TalaApi api;
  final bool isAdministrator;

  /// An analysis is running.
  final bool busy;
  final Future<void> Function(String path) start;

  @override
  State<UpdateCard> createState() => _UpdateCardState();
}

class _UpdateCardState extends State<UpdateCard> {
  UpdateState? _state;
  String? _message;
  bool _working = false;
  Timer? _next;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _next?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    UpdateState? state;
    try {
      state = await widget.api.update();
      // The hospital server has it: bring it here, so that installing does not make anyone wait.
      if (state.approved && state.ready && !state.installable) state = await widget.api.prepareUpdate();
    } on TalaApiException catch (_) {} // an update can wait: nothing to say
    if (!mounted) return;
    setState(() => _state = state ?? _state);
    final arriving = state != null && state.approved && !state.installable;
    _next?.cancel();
    _next = Timer(arriving ? const Duration(seconds: 5) : const Duration(minutes: 30), _load);
  }

  Future<void> _do(Future<void> Function() action) async {
    setState(() {
      _working = true;
      _message = null;
    });
    String? failure;
    try {
      await action();
    } on TalaApiException catch (e) {
      failure = e.message;
    } on ProcessException {
      failure = "L'installation n'a pas pu démarrer. Réessayez.";
    }
    if (!mounted) return;
    setState(() {
      _working = false;
      _message = failure;
    });
    await _load();
  }

  Future<bool> _confirm(String title, String text, String yes) async =>
      await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: Text(title),
          content: Text(text),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context), child: const Text('Plus tard')),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: Text(yes)),
          ],
        ),
      ) ??
      false;

  Future<void> _approve(String version) async {
    if (!await _confirm('Autoriser la version $version ?',
            "Elle sera proposée sur chaque poste de l'hôpital. Rien ne s'installe tout seul : chacun choisit le moment.", 'Autoriser') ||
        !mounted) {
      return;
    }
    await _do(() async => _state = await widget.api.approveUpdate());
  }

  Future<void> _install(String version) async {
    final text = Platform.isMacOS
        ? "Le nouveau TALA Health va s'ouvrir dans une fenêtre. Fermez l'application, puis glissez-le dans Applications."
        : "TALA Health va se fermer, puis l'installation s'ouvrira. Vos comptes et vos réglages sont gardés.";
    if (!await _confirm('Installer la version $version ?', text, 'Installer') || !mounted || widget.busy) return;
    await _do(() async => widget.start(await widget.api.updateInstaller()));
  }

  @override
  Widget build(BuildContext context) {
    final state = _state;
    final version = state?.version;
    if (state == null || version == null) return const SizedBox();
    // Others only hear of it once they can do something about it.
    if (!widget.isAdministrator && !state.installable) return const SizedBox();
    final c = context.tala;
    final String text;
    if (!state.approved) {
      text = 'La version $version de TALA Health est disponible. ${state.notes}';
    } else if (state.installable) {
      text = 'La version $version de TALA Health est prête à être installée. ${state.notes}';
    } else {
      text = 'La version $version arrive : ${(state.progress * 100).floor()} %. ${state.problem}';
    }
    return Container(
      margin: const EdgeInsets.only(top: 20),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: c.accentSoft, borderRadius: BorderRadius.circular(12)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(text.trim()),
        if (_message != null) Text(_message!, style: TextStyle(color: c.errInk)),
        if (!state.approved || state.installable) ...[
          const SizedBox(height: 10),
          if (state.installable)
            FilledButton(
              onPressed: _working || widget.busy ? null : () => _install(version),
              child: Text(widget.busy ? "Après l'analyse en cours" : 'Installer'),
            )
          else
            FilledButton(onPressed: _working ? null : () => _approve(version), child: const Text("Autoriser dans l'hôpital")),
        ],
      ]),
    );
  }
}
