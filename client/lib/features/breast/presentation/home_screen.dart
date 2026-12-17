import 'package:desktop_drop/desktop_drop.dart';
import 'package:file_selector/file_selector.dart';
import 'package:flutter/foundation.dart' show defaultTargetPlatform;
import 'package:flutter/material.dart';

import '../../../core/logo.dart';
import '../../../core/settings.dart';
import '../../../core/theme.dart';
import '../../account/account_dialogs.dart';
import '../../account/session.dart';
import '../../central/central_dialog.dart';
import '../../central/feedback_card.dart';
import '../../updates/update_card.dart';
import '../domain/models.dart';
import 'analysis_controller.dart';
import 'widgets/dialogs.dart';
import 'widgets/label_dialog.dart';
import 'widgets/results.dart';

/// Exam types shown as tabs. Only breast has a model today.
enum ExamKind {
  breast('Cancer du sein', ''),
  cervix("Col de l'utérus",
      "Analyse des images de colposcopie et d'inspection visuelle (IVA) : modèle en cours d'intégration."),
  prostate('Prostate', 'Analyse des IRM multiparamétriques de la prostate : modèle en cours d\'intégration.');

  const ExamKind(this.label, this.comingSoon);

  final String label, comingSoon;
}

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
  bool dragging = false;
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

  @override
  Widget build(BuildContext context) => ListenableBuilder(
        listenable: controller,
        builder: (context, _) => Scaffold(
          body: Column(children: [
            _Header(
              onHelp: () => showHelpDialog(context, evaluation: controller.result?.evaluation),
              onSettings: _openSettings,
              session: widget.session,
              onSignOut: widget.session.signOut,
              onCentral: () => showCentralDialog(context, widget.session.api).then((_) => mounted ? controller.loadCentral() : null),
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
                      if (widget.session.account?.warning case final warning?) _Warning(warning),
                      if (controller.central?.licence?.warning case final warning?) _Warning(warning),
                      const _Intro(),
                      _stage(context),
                      const SizedBox(height: 20),
                      _legal(context),
                      if (kind == ExamKind.breast) ..._breastSections(context),
                    ]),
                  ),
                ),
              ),
            ),
          ]),
        ),
      );

  Widget _stage(BuildContext context) => LayoutBuilder(builder: (context, box) {
        final pick = _examCard(context);
        final drop = _dropZone(context);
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

  Widget _examCard(BuildContext context) {
    final c = context.tala;
    final soon = kind != ExamKind.breast;
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          SegmentedButton<ExamKind>(
            segments: [
              for (final k in ExamKind.values)
                ButtonSegment(value: k, label: FittedBox(fit: BoxFit.scaleDown, child: Text(k.label))),
            ],
            selected: {kind},
            showSelectedIcon: false,
            style: const ButtonStyle(
              visualDensity: VisualDensity.compact,
              padding: WidgetStatePropertyAll(EdgeInsets.symmetric(horizontal: 8)),
              textStyle: WidgetStatePropertyAll(TextStyle(fontSize: 14)),
            ),
            onSelectionChanged: controller.busy ? null : (s) => setState(() => kind = s.first),
          ),
          const SizedBox(height: 18),
          Expanded(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(12),
              child: Container(
                color: Colors.black,
                constraints: const BoxConstraints(minHeight: 180),
                child: soon
                    ? Center(
                        child: Padding(
                          padding: const EdgeInsets.all(20),
                          child: Column(mainAxisSize: MainAxisSize.min, children: [
                            const Icon(Icons.schedule, color: Colors.white70, size: 36),
                            const SizedBox(height: 8),
                            const Text('Bientôt disponible', style: TextStyle(color: Colors.white, fontSize: 17)),
                            const SizedBox(height: 4),
                            Text(kind.comingSoon,
                                textAlign: TextAlign.center, style: const TextStyle(color: Colors.white70, fontSize: 13)),
                          ]),
                        ),
                      )
                    : Stack(children: [
                        Positioned.fill(
                          child: Image.asset('assets/preview.jpg',
                              fit: BoxFit.cover, semanticLabel: 'Exemple de mammographie'),
                        ),
                      ]),
              ),
            ),
          ),
          if (!soon) ...[
            const SizedBox(height: 14),
            Text('Aide au repérage des mammographies suspectes, avec les zones à regarder en priorité.',
                style: TextStyle(fontSize: 13, color: c.text2)),
          ],
        ]),
      ),
    );
  }

  Widget _dropZone(BuildContext context) {
    final c = context.tala;
    final enabled = kind == ExamKind.breast && !controller.busy;
    return DropTarget(
      // Not while a dialog is open: the plugin would still accept drops behind it.
      enable: enabled && (ModalRoute.of(context)?.isCurrent ?? true),
      onDragEntered: (_) => setState(() => dragging = true),
      onDragExited: (_) => setState(() => dragging = false),
      onDragDone: (details) {
        setState(() => dragging = false);
        _upload(details.files);
      },
      child: Container(
        padding: const EdgeInsets.all(24),
        constraints: const BoxConstraints(minHeight: 320),
        decoration: BoxDecoration(
          color: dragging ? c.accentSoft : null,
          border: Border.all(color: dragging ? c.accent : c.border, width: 2),
          borderRadius: BorderRadius.circular(16),
        ),
        child: kind != ExamKind.breast
            ? Center(child: Text('Module ${kind.label} bientôt disponible', style: TextStyle(color: c.text2, fontSize: 16)))
            : Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                Icon(Icons.upload_rounded, size: 52, color: c.accent),
                const SizedBox(height: 14),
                const Text('Déposer vos images de mammographie ici ou',
                    textAlign: TextAlign.center, style: TextStyle(fontSize: 17)),
                const SizedBox(height: 10),
                FilledButton(onPressed: enabled ? _pick : null, child: const Text('Importer une mammographie')),
                const SizedBox(height: 12),
                Text(
                  'Les deux vues de chaque sein (CC et MLO), soit 4 images pour un examen complet. DICOM de préférence ; PNG et JPEG acceptés mais non validés.',
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 13, color: c.text2),
                ),
                const SizedBox(height: 6),
                Text(
                  'Pour choisir plusieurs images à la fois, maintenez la touche '
                  '${defaultTargetPlatform == TargetPlatform.macOS ? '⌘' : 'Ctrl'} en cliquant, ou déposez tout le dossier.',
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 13, color: c.text2),
                ),
                if (_showCases) ...[
                  const SizedBox(height: 4),
                  TextButton(onPressed: () => _reveal(_casesKey), child: const Text('ou essayer un cas confirmé')),
                ],
              ]),
      ),
    );
  }

  /// The server may have no demo case: they are not in git, so installers built by GitHub have none.
  bool get _showCases => controller.cases.isNotEmpty || controller.casesError != null;

  Widget _legal(BuildContext context) {
    final c = context.tala;
    final images = widget.settings.useLocal
        ? 'Les images sont analysées sur cet ordinateur'
        : "Les images sont envoyées au serveur TALA pour l'analyse";
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 760),
        child: Column(children: [
          Text.rich(
            TextSpan(style: TextStyle(fontSize: 13, color: c.text2), children: [
              const TextSpan(
                  text: 'Mode recherche, usage interne uniquement', style: TextStyle(fontWeight: FontWeight.w700)),
              TextSpan(
                text: ' : modèle Mammo-CLIP sous licence non commerciale (CC BY-NC-SA 4.0), à ne pas présenter à un client '
                    "sans l'autorisation de ses auteurs. Ce résultat n'est pas un diagnostic et ne remplace pas l'avis d'un "
                    'radiologue. $images et ne sont pas conservées.',
              ),
            ]),
            textAlign: TextAlign.center,
          ),
          TextButton(
            onPressed: () => showHelpDialog(context, evaluation: controller.result?.evaluation),
            child: const Text('Limites du modèle'),
          ),
        ]),
      ),
    );
  }

  List<Widget> _breastSections(BuildContext context) {
    final c = context.tala;
    final result = controller.result;
    final error = controller.error;
    const gap = SizedBox(height: 16);
    return [
      const SizedBox(height: 20),
      if (_showCases) SectionCard(
        key: _casesKey,
        title: 'Cas confirmés de démonstration',
        child: controller.casesError != null
            ? _Offline(message: controller.casesError!, onRetry: controller.loadCases, onSettings: _openSettings)
            : Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Text(
                  'Mammographies publiques (base CMMD, licence CC BY 4.0) dont le résultat de biopsie est connu. '
                  "Le résultat réel s'affiche après l'analyse.",
                  style: TextStyle(fontSize: 13, color: c.text2),
                ),
                const SizedBox(height: 12),
                Wrap(spacing: 8, runSpacing: 8, children: [
                  for (final demo in controller.cases)
                    OutlinedButton(
                      style: OutlinedButton.styleFrom(
                        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 14),
                        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(10)),
                      ),
                      onPressed: controller.busy ? null : () => controller.runDemoCase(demo.id),
                      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                        Text(demo.title, style: TextStyle(fontWeight: FontWeight.w700, color: c.text)),
                        Text(demo.subtitle, style: TextStyle(fontSize: 13, color: c.text2)),
                      ]),
                    ),
                ]),
              ]),
      ),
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
      if (error != null) _ErrorBox(message: error.message, files: error.files),
      if (result != null) ...[
        if (result.problems.isNotEmpty) ...[
          _ErrorBox(message: "Certains fichiers n'ont pas pu être lus :", files: result.problems),
          gap,
        ],
        SectionCard(
          title: "Résultat de l'analyse",
          child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            if (result.demoCase == null && result.missingViews.isNotEmpty)
              IncompleteExamBanner(
                missing: result.missingViews,
                onAdd: controller.canAddViews && !controller.busy ? () => _pick(add: true) : null,
              ),
            for (final b in result.breasts) BreastVerdict(breast: b, evaluation: result.evaluation),
            if (result.demoCase != null) MissingBreastNotice(breasts: result.breasts),
          ]),
        ),
        if (result.demoCase?.truth != null) ...[
          gap,
          SectionCard(title: 'Diagnostic réel de ce cas', child: TruthPanel(analysis: result)),
        ],
        for (final v in result.views) ...[gap, ViewCard(view: v, evaluation: result.evaluation)],
        if (result.exam != null && (controller.central?.connected ?? false)) ...[
          gap,
          SectionCard(
            title: 'Votre avis sur ce résultat',
            child: FeedbackCard(
              key: ObjectKey(result),
              analysis: result,
              canShareImages: controller.central!.canShareImages,
              send: controller.sendFeedback,
            ),
          ),
        ],
        gap,
        SectionCard(
          title: 'Quelle confiance accorder à ce résultat ?',
          child: ConfidencePanel(evaluation: result.evaluation),
        ),
      ],
    ];
  }
}

class _Header extends StatelessWidget {
  const _Header({required this.onHelp, required this.onSettings, required this.session, required this.onSignOut, required this.onCentral});

  final VoidCallback onHelp, onSettings, onSignOut, onCentral;
  final Session session;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Container(
      height: 64,
      padding: const EdgeInsets.symmetric(horizontal: 16),
      decoration: BoxDecoration(color: c.surface, border: Border(bottom: BorderSide(color: c.border))),
      child: Row(children: [
        SizedBox(
          width: 144,
          child: _AccountMenu(session: session, onCentral: onCentral),
        ),
        const Expanded(child: FittedBox(fit: BoxFit.scaleDown, child: TalaLogo())),
        SizedBox(
          width: 144,
          child: Row(mainAxisAlignment: MainAxisAlignment.end, children: [
            IconButton(tooltip: 'Réglages', onPressed: onSettings, icon: const Icon(Icons.settings_outlined)),
            IconButton(tooltip: 'Aide', onPressed: onHelp, icon: Icon(Icons.help_outline, color: c.accent)),
            IconButton(tooltip: 'Se déconnecter', onPressed: onSignOut, icon: const Icon(Icons.logout)),
          ]),
        ),
      ]),
    );
  }
}

/// Who is signed in, and what they can do about accounts.
class _AccountMenu extends StatelessWidget {
  const _AccountMenu({required this.session, required this.onCentral});

  final Session session;
  final VoidCallback onCentral;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final account = session.account;
    if (account == null) return const SizedBox(); // signing out
    final api = session.api;
    return PopupMenuButton<VoidCallback>(
      tooltip: '${account.name}, ${account.role.label}',
      position: PopupMenuPosition.under,
      onSelected: (open) => open(),
      itemBuilder: (_) => [
        PopupMenuItem(value: () => showOwnPinDialog(context, api), child: const Text('Changer mon code PIN')),
        if (account.isAdministrator) ...[
          PopupMenuItem(value: () => showAccountsDialog(context, api), child: const Text('Gérer les comptes')),
          PopupMenuItem(value: () => showLogDialog(context, api), child: const Text('Journal des accès')),
          PopupMenuItem(value: onCentral, child: const Text('TALA Central')),
        ],
      ],
      child: Row(children: [
        Expanded(
          child: Column(mainAxisAlignment: MainAxisAlignment.center, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(account.name,
                maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 13, fontWeight: FontWeight.w600)),
            Text(account.role.label,
                maxLines: 1, overflow: TextOverflow.ellipsis, style: TextStyle(fontSize: 12, color: c.text2)),
          ]),
        ),
        Icon(Icons.expand_more, size: 18, color: c.text2),
      ]),
    );
  }
}

class _Warning extends StatelessWidget {
  const _Warning(this.text);

  final String text;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Container(
      margin: const EdgeInsets.only(top: 20),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: c.warnBg, borderRadius: BorderRadius.circular(12)),
      child: Text(text, style: TextStyle(color: c.warnInk)),
    );
  }
}

class _Intro extends StatelessWidget {
  const _Intro();

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 36),
        child: Column(children: [
          const Text('Analyse médicale assistée par intelligence artificielle',
              textAlign: TextAlign.center, style: TextStyle(fontSize: 32, fontWeight: FontWeight.w500, height: 1.2)),
          const SizedBox(height: 10),
          ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: Text(
              "Sélectionnez un type d'examen médical et importez votre image : l'outil signale les images suspectes "
              'et montre les zones à regarder en priorité.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 16, color: context.tala.text2, height: 1.5),
            ),
          ),
        ]),
      );
}

/// Shown when the server cannot be reached: what to do, not just what failed.
class _Offline extends StatelessWidget {
  const _Offline({required this.message, required this.onRetry, required this.onSettings});

  final String message;
  final VoidCallback onRetry, onSettings;

  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(message, style: TextStyle(color: context.tala.errInk)),
        const SizedBox(height: 10),
        Wrap(spacing: 8, runSpacing: 8, children: [
          FilledButton(onPressed: onRetry, child: const Text('Réessayer')),
          OutlinedButton(onPressed: onSettings, child: const Text("Changer l'adresse du serveur")),
        ]),
      ]);
}

class _ErrorBox extends StatelessWidget {
  const _ErrorBox({required this.message, this.files = const []});

  final String message;
  final List<FileProblem> files;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(color: c.errBg, borderRadius: BorderRadius.circular(10)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(message, style: TextStyle(color: c.errInk)),
        for (final f in files) Text('•  ${f.name} : ${f.problem}', style: TextStyle(color: c.errInk)),
      ]),
    );
  }
}
