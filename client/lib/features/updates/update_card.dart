import 'dart:async';
import 'dart:io';

import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/wording.dart';
import '../breast/data/tala_api.dart';
import '../release_notes/release_notes.dart';
import '../release_notes/release_notes_dialog.dart';

/// An update, as the server inside the app sees it (backend/src/tala/api/update_views.py).
class UpdateState {
  UpdateState.fromJson(Map<String, dynamic> json)
      : version = (json['available'] as Map?)?['version'] as String?,
        notes = (json['available'] as Map?)?['notes'] as String? ?? '',
        releaseNotes = (json['available'] as Map?)?['release_notes'] as String? ?? '',
        approved = json['approved'] as bool? ?? false,
        ready = json['ready'] as bool? ?? false,
        installable = json['installable'] as bool? ?? false,
        progress = (json['progress'] as num? ?? 0).toDouble(),
        problem = json['problem'] as String? ?? '',
        evaluation = json['evaluation'] is Map<String, dynamic> ? ModelEvaluation.fromJson(json['evaluation'] as Map<String, dynamic>) : null,
        model = json['model'] is Map<String, dynamic> ? UpdateState.fromJson(json['model'] as Map<String, dynamic>) : null;

  /// The new version; null when there is none.
  final String? version;
  final String notes, problem;

  /// The full notes of the new version, in French; empty for a version signed without them.
  final String releaseNotes;

  /// By an administrator of the hospital.
  final bool approved;

  /// The hospital server has it, or this computer when it is used alone.
  final bool ready;

  /// Its installer is on this computer, and was checked.
  final bool installable;
  final double progress;

  /// For a model only.
  final ModelEvaluation? evaluation;

  /// The same about the model, which has its own versions; null when there is nothing to say.
  final UpdateState? model;

  /// Allowed, but not on this computer yet.
  bool get arriving => version != null && approved && !installable;
}

/// What an administrator must know before allowing a model.
class ModelEvaluation {
  ModelEvaluation.fromJson(Map<String, dynamic> json)
      : sensitivity = (json['sensitivity'] as num).toDouble(),
        specificity = (json['specificity'] as num).toDouble(),
        breasts = (json['breasts'] as num).toInt(),
        patients = json['patients'] as String,
        africanPatients = json['african_patients'] as bool;

  final double sensitivity, specificity;
  final int breasts;
  final String patients;
  final bool africanPatients;

  String get text => 'Mesuré sur ${thousands(breasts)} seins ($patients) :\n'
      '•  il signale ${per100(sensitivity)} cancers sur 100 ;\n'
      '•  il signale à tort ${per100(1 - specificity)} seins sans cancer sur 100.\n\n'
      '${africanPatients ? '' : "Il n'a jamais été vérifié sur des patientes africaines.\n\n"}'
      "Il sera utilisé sur chaque poste de l'hôpital, à partir de son prochain démarrage.";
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
      if ([state, ?state.model].any((s) => s.arriving && s.ready)) state = await widget.api.prepareUpdate();
    } on TalaApiException catch (_) {} // an update can wait: nothing to say
    if (!mounted) return;
    setState(() => _state = state ?? _state);
    final arriving = state != null && [state, ?state.model].any((s) => s.arriving);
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

  Future<void> _approveModel(UpdateState model) async {
    if (!await _confirm('Autoriser le modèle ${model.version} ?', model.evaluation?.text ?? '', 'Autoriser') || !mounted) return;
    await _do(() async => _state = await widget.api.approveModel());
  }

  Future<void> _install(String version) async {
    final text = Platform.isMacOS
        ? "Le nouveau TALA Health va s'ouvrir dans une fenêtre. Fermez l'application, puis glissez-le dans Applications."
        : "TALA Health va se fermer, puis l'installation s'ouvrira. Vos comptes et vos réglages sont gardés.";
    if (!await _confirm('Installer la version $version ?', text, 'Installer') || !mounted || widget.busy) return;
    await _do(() async => widget.start(await widget.api.updateInstaller()));
  }

  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        _app(context),
        if (_state?.model case final model?) _model(model),
        if (_message != null) Text(_message!, style: TextStyle(color: context.tala.errInk)),
      ]);

  Widget _model(UpdateState model) {
    final version = model.version;
    final String text;
    if (version == null) {
      text = widget.isAdministrator ? model.problem : '';
    } else if (model.installable) {
      text = "Le modèle d'analyse $version sera utilisé au prochain démarrage. Fermez TALA Health et rouvrez-le quand vous aurez fini.";
    } else if (!widget.isAdministrator) {
      text = '';
    } else if (model.approved) {
      text = "Le modèle d'analyse $version arrive : ${(model.progress * 100).floor()} %. ${model.problem}";
    } else {
      text = "Un nouveau modèle d'analyse est disponible : $version. ${model.notes}";
    }
    if (text.isEmpty) return const SizedBox();
    return _Box(text: text, children: [
      if (version != null && !model.approved)
        FilledButton(onPressed: _working ? null : () => _approveModel(model), child: const Text('Voir ses résultats')),
    ]);
  }

  Widget _app(BuildContext context) {
    final state = _state;
    final version = state?.version;
    if (state == null || version == null) return const SizedBox();
    // Others only hear of it once they can do something about it.
    if (!widget.isAdministrator && !state.installable) return const SizedBox();
    final String text;
    if (!state.approved) {
      text = 'La version $version de TALA Health est disponible. ${state.notes}';
    } else if (state.installable) {
      text = 'La version $version de TALA Health est prête à être installée. ${state.notes}';
    } else {
      text = 'La version $version arrive : ${(state.progress * 100).floor()} %. ${state.problem}';
    }
    final read = state.releaseNotes.isEmpty
        ? null
        : TextButton(
            onPressed: () => showReleaseNotes(context, coming: ReleaseNotes(version, state.releaseNotes)),
            child: const Text('Lire les notes de version'),
          );
    return _Box(text: text, children: [
      if (state.installable)
        FilledButton(
          onPressed: _working || widget.busy ? null : () => _install(version),
          child: Text(widget.busy ? "Après l'analyse en cours" : 'Installer'),
        )
      else if (!state.approved)
        FilledButton(onPressed: _working ? null : () => _approve(version), child: const Text("Autoriser dans l'hôpital")),
      ?read,
    ]);
  }
}

class _Box extends StatelessWidget {
  const _Box({required this.text, required this.children});

  final String text;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => Container(
        margin: const EdgeInsets.only(top: 20),
        padding: const EdgeInsets.all(14),
        decoration: BoxDecoration(color: context.tala.accentSoft, borderRadius: BorderRadius.circular(12)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(text.trim()),
          if (children.isNotEmpty) const SizedBox(height: 10),
          Wrap(spacing: 8, runSpacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: children),
        ]),
      );
}
