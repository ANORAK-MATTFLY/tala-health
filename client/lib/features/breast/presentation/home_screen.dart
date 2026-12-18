import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';

import '../../../core/settings.dart';
import '../../account/session.dart';
import '../domain/models.dart';
import '../../central/central_dialog.dart';
import '../../updates/update_card.dart';
import 'analysis_controller.dart';
import 'widgets/analysis_report.dart';
import 'widgets/demo_cases.dart';
import 'widgets/dialogs.dart';
import 'widgets/exam_card.dart';
import 'widgets/home_header.dart';
import 'widgets/home_texts.dart';
import 'widgets/notices.dart';
import 'widgets/view_slots.dart';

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
  final _slotsKey = GlobalKey();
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

  void _onChange() => _scrollToOutcome();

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

  // No type filter: many DICOM exports have no file extension. The server says which files it cannot read.
  Future<void> _pick(ViewLabel slot) async {
    final file = await openFile(confirmButtonText: 'Choisir');
    if (file != null) await controller.place([file], into: slot);
  }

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

  Widget _stage() => Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        ExamKindPicker(
          kind: kind,
          enabled: !controller.busy && !controller.reading,
          onSelected: (selected) => setState(() => kind = selected),
        ),
        const SizedBox(height: 16),
        if (kind == ExamKind.breast)
          ViewSlots(
            key: _slotsKey,
            controller: controller,
            onDrop: (files, slot) => controller.place(files, into: slot),
            onPick: _pick,
            onShowCases: _showCases ? () => _reveal(_casesKey) : null,
          )
        else
          ComingSoon(kind),
      ]);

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
            controller: controller, result: result, api: widget.session.api, onAddViews: () => _reveal(_slotsKey)),
    ];
  }
}
