import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';

import '../../../core/settings.dart';
import '../../account/session.dart';
import '../../central/central_dialog.dart';
import '../../updates/update_card.dart';
import 'analysis_controller.dart';
import 'widgets/analysis_report.dart';
import 'widgets/demo_cases.dart';
import 'widgets/dialogs.dart';
import 'widgets/drop_zone.dart';
import 'widgets/exam_card.dart';
import 'widgets/home_header.dart';
import 'widgets/home_texts.dart';
import 'widgets/label_dialog.dart';
import 'widgets/notices.dart';

class HomeScreen extends StatefulWidget {
  const HomeScreen({super.key, required this.settings, required this.session});

  final ServerSettings settings;
  final Session session;

  @override
  State<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends State<HomeScreen> {
  final _scroll = ScrollController();
  final _casesKey = GlobalKey();
  final _resultKey = GlobalKey();
  ExamKind kind = ExamKind.breast;
  Object? _shown; // the result or error already scrolled to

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
    _scroll.dispose();
    super.dispose();
  }

  bool _asking = false;

  Future<void> _onChange() async {
    _scrollToOutcome();
    if (controller.toLabel.isEmpty || controller.busy || _asking) return;
    _asking = true;
    final labels = await showLabelDialog(context, controller.toLabel);
    _asking = false;
    if (!mounted) return;
    labels == null ? controller.clear() : await controller.submitLabels(labels);
  }

  void _scrollToOutcome() {
    final outcome = controller.result ?? controller.error;
    if (outcome == null || identical(outcome, _shown)) return;
    _shown = outcome;
    _reveal(_resultKey);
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
        builder: (context, _) => Scaffold(
          body: Column(children: [
            HomeHeader(
              onHelp: _openHelp,
              onSettings: _openSettings,
              session: widget.session,
              onSignOut: widget.session.signOut,
              onCentral: _openCentral,
            ),
            Expanded(
              child: SingleChildScrollView(
                controller: _scroll,
                padding: const EdgeInsets.fromLTRB(20, 0, 20, 64),
                child: Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 1000),
                    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                      // Only for the server inside this app: another computer's updates are not for this one.
                      if (widget.settings.useLocal)
                        UpdateCard(
                          api: widget.session.api,
                          isAdministrator: widget.session.account?.isAdministrator ?? false,
                          busy: controller.busy,
                        ),
                      if (widget.session.account?.warning case final warning?) WarningNotice(warning),
                      if (controller.central?.licence?.warning case final warning?) WarningNotice(warning),
                      const HomeIntro(),
                      _stage(),
                      const SizedBox(height: 20),
                      LegalNotice(analysedHere: widget.settings.useLocal, onHelp: _openHelp),
                      if (kind == ExamKind.breast) ..._breastSections(),
                    ]),
                  ),
                ),
              ),
            ),
          ]),
        ),
      );

  Widget _stage() => LayoutBuilder(builder: (context, box) {
        final pick = ExamCard(
          kind: kind,
          enabled: !controller.busy,
          onSelected: (selected) => setState(() => kind = selected),
        );
        final drop = DropZone(
          kind: kind,
          busy: controller.busy,
          onFiles: _upload,
          onPick: _pick,
          onShowCases: _showCases ? () => _reveal(_casesKey) : null,
        );
        if (box.maxWidth < 760) {
          return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            IntrinsicHeight(child: pick),
            const SizedBox(height: 20),
            drop,
          ]);
        }
        // As tall as the taller card needs, so larger text sizes never overflow.
        return IntrinsicHeight(
          child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            Expanded(flex: 10, child: pick),
            const SizedBox(width: 28),
            Expanded(flex: 11, child: drop),
          ]),
        );
      });

  /// The server may have no demo case: they are not in git, so installers built by GitHub have none.
  bool get _showCases => controller.cases.isNotEmpty || controller.casesError != null;

  List<Widget> _breastSections() {
    final result = controller.result;
    final error = controller.error;
    return [
      const SizedBox(height: 20),
      if (_showCases) DemoCases(key: _casesKey, controller: controller, onSettings: _openSettings),
      if (controller.busy)
        const Padding(
          padding: EdgeInsets.only(top: 24),
          child: Row(mainAxisAlignment: MainAxisAlignment.center, children: [
            SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)),
            SizedBox(width: 10),
            Text('Analyse en cours…'),
          ]),
        ),
      SizedBox(key: _resultKey, height: 16),
      if (error != null) ErrorNotice(message: error.message, files: error.files),
      if (result != null)
        AnalysisReport(
            controller: controller, result: result, api: widget.session.api, onAddViews: () => _pick(add: true)),
    ];
  }
}
