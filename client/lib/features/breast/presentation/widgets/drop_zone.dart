import 'package:desktop_drop/desktop_drop.dart';
import 'package:file_selector/file_selector.dart' show XFile;
import 'package:flutter/foundation.dart' show defaultTargetPlatform;
import 'package:flutter/material.dart';

import '../../../../core/theme.dart';
import '../../../../core/wording.dart';
import '../../domain/models.dart';
import 'results.dart';

/// Exam types. Only breast has a model today.
enum ExamKind {
  breast('Cancer du sein', ''),
  cervix(
    "Col de l'utérus",
    "Analyse des images de colposcopie et d'inspection visuelle (IVA) : modèle en cours d'intégration.",
  ),
  prostate('Prostate', 'Analyse des IRM multiparamétriques de la prostate : modèle en cours d\'intégration.');

  const ExamKind(this.label, this.comingSoon);

  final String label, comingSoon;
}

/// Choice of the exam type.
class ExamKindPicker extends StatelessWidget {
  const ExamKindPicker({super.key, required this.kind, required this.enabled, required this.onSelected});

  final ExamKind kind;
  final bool enabled;
  final ValueChanged<ExamKind> onSelected;

  @override
  Widget build(BuildContext context) => Align(
    alignment: Alignment.centerLeft,
    child: ConstrainedBox(
      constraints: const BoxConstraints(maxWidth: 460),
      child: SegmentedButton<ExamKind>(
        segments: [
          for (final k in ExamKind.values)
            ButtonSegment(
              value: k,
              label: FittedBox(fit: BoxFit.scaleDown, child: Text(k.label)),
            ),
        ],
        selected: {kind},
        showSelectedIcon: false,
        style: const ButtonStyle(
          visualDensity: VisualDensity.compact,
          padding: WidgetStatePropertyAll(EdgeInsets.symmetric(horizontal: 8)),
          textStyle: WidgetStatePropertyAll(TextStyle(fontSize: 14)),
        ),
        onSelectionChanged: enabled ? (s) => onSelected(s.first) : null,
      ),
    ),
  );
}

/// Where images are dropped or chosen: the whole first screen.
class DropZone extends StatefulWidget {
  const DropZone({
    super.key,
    required this.kind,
    required this.busy,
    required this.onFiles,
    required this.onPick,
    this.onShowCases,
  });

  final ExamKind kind;
  final bool busy;
  final ValueChanged<List<XFile>> onFiles;
  final VoidCallback onPick;

  /// Null when there is no demo case to show.
  final VoidCallback? onShowCases;

  @override
  State<DropZone> createState() => _DropZoneState();
}

class _DropZoneState extends State<DropZone> {
  bool _dragging = false;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final kind = widget.kind;
    final enabled = kind == ExamKind.breast && !widget.busy;
    return DropTarget(
      // Not while a dialog is open: the plugin would still accept drops behind it.
      enable: enabled && (ModalRoute.of(context)?.isCurrent ?? true),
      onDragEntered: (_) => setState(() => _dragging = true),
      onDragExited: (_) => setState(() => _dragging = false),
      onDragDone: (details) {
        setState(() => _dragging = false);
        widget.onFiles(details.files);
      },
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 36),
        constraints: const BoxConstraints(minHeight: 360),
        decoration: BoxDecoration(
          color: _dragging ? c.accentSoft : c.surface,
          border: Border.all(color: _dragging ? c.accent : c.border, width: 2),
          borderRadius: BorderRadius.circular(16),
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: kind != ExamKind.breast ? _soon(c) : (widget.busy ? _working(c) : _import(c)),
        ),
      ),
    );
  }

  List<Widget> _soon(TalaColors c) => [
    Icon(Icons.schedule, color: c.text2, size: 36),
    const SizedBox(height: 10),
    Text('Bientôt disponible', style: heading(22)),
    const SizedBox(height: 6),
    Text(
      widget.kind.comingSoon,
      textAlign: TextAlign.center,
      style: TextStyle(color: c.text2),
    ),
  ];

  List<Widget> _working(TalaColors c) => [
    const SizedBox(width: 36, height: 36, child: CircularProgressIndicator(strokeWidth: 3)),
    const SizedBox(height: 18),
    Text('Analyse en cours…', style: heading(22)),
    const SizedBox(height: 6),
    Text('Le résultat remplacera cet écran.', style: TextStyle(color: c.text2)),
  ];

  List<Widget> _import(TalaColors c) {
    final onShowCases = widget.onShowCases;
    final small = TextStyle(fontSize: 13, color: c.text2);
    return [
      ExcludeSemantics(
        child: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            BreastShape(side: 'R', width: 52, fill: c.accentSoft, outline: c.accent),
            const SizedBox(width: 10),
            BreastShape(side: 'L', width: 52, fill: c.accentSoft, outline: c.accent),
          ],
        ),
      ),
      const SizedBox(height: 18),
      Text('Déposer vos images de mammographie ici', textAlign: TextAlign.center, style: heading(22)),
      const SizedBox(height: 14),
      FilledButton(
        style: FilledButton.styleFrom(padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 18)),
        onPressed: widget.onPick,
        child: const Text('Importer une mammographie'),
      ),
      const SizedBox(height: 20),
      // The four images of a complete exam, right breast first, as they are hung.
      Wrap(
        alignment: WrapAlignment.center,
        spacing: 8,
        runSpacing: 8,
        children: [
          for (final l in ViewLabel.values)
            Container(
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 8),
              decoration: BoxDecoration(
                border: Border.all(color: c.border),
                borderRadius: BorderRadius.circular(8),
              ),
              child: Text('${l.view} · sein ${sideName(l.side)}', style: small),
            ),
        ],
      ),
      const SizedBox(height: 14),
      ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 560),
        child: Text(
          'Les deux vues de chaque sein (CC et MLO), soit 4 images pour un examen complet. DICOM de préférence ; PNG et JPEG acceptés mais non validés.\n'
          'Pour choisir plusieurs images à la fois, maintenez la touche '
          '${defaultTargetPlatform == TargetPlatform.macOS ? '⌘' : 'Ctrl'} en cliquant, ou déposez tout le dossier.',
          textAlign: TextAlign.center,
          style: small,
        ),
      ),
      if (onShowCases != null) ...[
        const SizedBox(height: 6),
        TextButton(onPressed: onShowCases, child: const Text('ou essayer un cas confirmé')),
      ],
    ];
  }
}
