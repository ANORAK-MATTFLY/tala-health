import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';

import '../../../core/settings.dart';
import '../../../core/theme.dart';
import '../../account/session.dart';
import '../../central/central_dialog.dart';
import '../../history/history_screen.dart';
import '../../updates/update_card.dart';
import '../domain/models.dart';
import 'analysis_controller.dart';
import 'widgets/analysis_report.dart';
import 'widgets/demo_cases.dart';
import 'widgets/dialogs.dart';
import 'widgets/drop_zone.dart';
import 'widgets/home_texts.dart';
import 'widgets/label_dialog.dart';
import 'widgets/notices.dart';
import 'widgets/side_rail.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.settings, required this.session});

  final ServerSettings settings;
  final Session session;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final _casesKey = GlobalKey();
  ExamKind kind = ExamKind.breast;
  Section section = Section.analyse;

  /// A result is read on a dark ground, as mammograms are, unless the user prefers it light.
  bool _lightResult = false;

  // Created with the screen, so signing out leaves no patient image or result for the next user.
  late final controller = AnalysisController(widget.session.api);

  @override
  void initState() {
    super.initState();
    controller.addListener(_onChange);
    controller.loadCases();
    controller.loadCentral();
  }

  @override
  void dispose() {
    controller.removeListener(_onChange);
    super.dispose();
  }

  bool _asking = false;

  Future<void> _onChange() async {
    if (controller.toLabel.isEmpty || controller.busy || _asking) return;
    _asking = true;
    final labels = await showLabelDialog(context, controller.toLabel);
    _asking = false;
    if (!mounted) return;
    labels == null ? controller.clear() : await controller.submitLabels(labels);
  }

  void _reveal(GlobalKey key) => WidgetsBinding.instance.addPostFrameCallback((_) {
        final target = key.currentContext;
        if (target != null) {
          Scrollable.ensureVisible(target, duration: const Duration(milliseconds: 350), curve: Curves.easeOut);
        }
      });

  Future<void> _upload(List<XFile> files, {bool add = false}) async {
    if (files.isEmpty || kind != ExamKind.breast || controller.busy) return;
    await controller.analyzeFiles(files, add: add);
  }

  // No type filter: many DICOM exports have no file extension. The server says which files it cannot read.
  Future<void> _pick({bool add = false}) async => _upload(await openFiles(confirmButtonText: 'Analyser'), add: add);

  Future<void> _openSettings() async {
    await showSettingsDialog(context, widget.settings); // TalaApp connects to the new server
  }

  Future<void> _openCentral() async {
    await showCentralDialog(context, widget.session.api);
    if (mounted) await controller.loadCentral();
  }

  void _openHelp() => showHelpDialog(context, evaluation: controller.result?.evaluation);

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: controller,
        builder: (context, _) {
          final result = section == Section.analyse ? controller.result : null;
          final brightness = result != null && !_lightResult ? Brightness.dark : Theme.of(context).brightness;
          return Theme(
            data: buildTheme(brightness),
            child: LayoutBuilder(
              builder: (context, box) => Scaffold(
                body: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                  SideRail(
                    session: widget.session,
                    section: section,
                    onSection: (chosen) => setState(() => section = chosen),
                    onHelp: _openHelp,
                    onSettings: _openSettings,
                    onSignOut: widget.session.signOut,
                    onCentral: _openCentral,
                    compact: box.maxWidth < 900,
                  ),
                  Expanded(
                    child: switch (section) {
                      Section.history => HistoryScreen(session: widget.session),
                      // A key for each: the result opens at its top, not where the first screen was scrolled to.
                      Section.analyse =>
                        _page(key: ValueKey(result), result == null ? _importing() : _result(result)),
                    },
                  ),
                ]),
              ),
            ),
          );
        },
      );

  Widget _page(List<Widget> children, {required Key key}) => SingleChildScrollView(
        key: key,
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 48),
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 1000),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children),
          ),
        ),
      );

  /// The first screen: nothing but what is needed to give an exam.
  List<Widget> _importing() {
    final error = controller.error;
    return [
      // Only for the server inside this app: another computer's updates are not for this one.
      if (widget.settings.useLocal)
        UpdateCard(
          api: widget.session.api,
          isAdministrator: widget.session.account?.isAdministrator ?? false,
          busy: controller.busy,
        ),
      if (widget.session.account?.warning case final warning?) WarningNotice(warning),
      if (controller.central?.licence?.warning case final warning?) WarningNotice(warning),
      const ScreenTitle('Nouvel examen',
          subtitle: "L'outil signale les images suspectes et montre les zones à regarder en priorité."),
      ExamKindPicker(
        kind: kind,
        enabled: !controller.busy,
        onSelected: (selected) => setState(() => kind = selected),
      ),
      const SizedBox(height: 16),
      if (error != null) ...[ErrorNotice(message: error.message, files: error.files), const SizedBox(height: 16)],
      DropZone(
        kind: kind,
        busy: controller.busy,
        onFiles: _upload,
        onPick: _pick,
        onShowCases: _showCases ? () => _reveal(_casesKey) : null,
      ),
      if (kind == ExamKind.breast && _showCases) ...[
        const SizedBox(height: 20),
        DemoCases(key: _casesKey, controller: controller, onSettings: _openSettings),
      ],
      const SizedBox(height: 20),
      LegalNotice(analysedHere: widget.settings.useLocal, onHelp: _openHelp),
    ];
  }

  /// The result takes the place of the first screen.
  List<Widget> _result(Analysis result) => [
        ScreenTitle("Résultat de l'examen", actions: [
          IconButton(
            tooltip: _lightResult ? 'Fond sombre' : 'Fond clair',
            onPressed: () => setState(() => _lightResult = !_lightResult),
            icon: Icon(_lightResult ? Icons.dark_mode_outlined : Icons.light_mode_outlined),
          ),
          FilledButton.icon(
            style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(horizontal: 20, vertical: 18)),
            onPressed: controller.clear,
            icon: const Icon(Icons.add),
            label: const Text('Nouvel examen'),
          ),
        ]),
        AnalysisReport(
            controller: controller, result: result, api: widget.session.api, onAddViews: () => _pick(add: true)),
        const SizedBox(height: 20),
        LegalNotice(analysedHere: widget.settings.useLocal, onHelp: _openHelp),
      ];

  /// The server may have no demo case: they are not in git, so installers built by GitHub have none.
  bool get _showCases => controller.cases.isNotEmpty || controller.casesError != null;
}
