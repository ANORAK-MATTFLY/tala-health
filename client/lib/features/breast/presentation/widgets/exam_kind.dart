import 'package:flutter/material.dart';

import '../../../../core/theme.dart';

/// Exam types. Those with a model: breast, and lung where the server has it.
enum ExamKind {
  breast('Cancer du sein', ''),
  lung('Cancer du poumon', "Analyse des scanners du thorax : elle n'est pas encore installée sur cet ordinateur."),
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
      constraints: const BoxConstraints(maxWidth: 620),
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

/// In place of the images, for an exam type without a model yet.
class ComingSoon extends StatelessWidget {
  const ComingSoon(this.kind, {super.key});

  final ExamKind kind;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 36),
      constraints: const BoxConstraints(minHeight: 360),
      decoration: BoxDecoration(
        color: c.surface,
        border: Border.all(color: c.border, width: 2),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Icon(Icons.schedule, color: c.text2, size: 36),
          const SizedBox(height: 10),
          Text('Bientôt disponible', style: heading(22)),
          const SizedBox(height: 6),
          Text(
            kind.comingSoon,
            textAlign: TextAlign.center,
            style: TextStyle(color: c.text2),
          ),
        ],
      ),
    );
  }
}
