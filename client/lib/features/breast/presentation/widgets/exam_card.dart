import 'package:flutter/material.dart';

import '../../../../core/theme.dart';

/// Exam types shown as tabs. Only breast has a model today.
enum ExamKind {
  breast('Cancer du sein', ''),
  cervix("Col de l'utérus",
      "Analyse des images de colposcopie et d'inspection visuelle (IVA) : modèle en cours d'intégration."),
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
        child: SegmentedButton<ExamKind>(
          segments: [for (final k in ExamKind.values) ButtonSegment(value: k, label: Text(k.label))],
          selected: {kind},
          showSelectedIcon: false,
          onSelectionChanged: enabled ? (s) => onSelected(s.first) : null,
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
    return Card(
      child: Padding(
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 56),
        child: Column(children: [
          Icon(Icons.schedule, color: c.text2, size: 36),
          const SizedBox(height: 8),
          Text('${kind.label} : bientôt disponible', textAlign: TextAlign.center, style: const TextStyle(fontSize: 17)),
          const SizedBox(height: 4),
          Text(kind.comingSoon, textAlign: TextAlign.center, style: TextStyle(color: c.text2, fontSize: 14)),
        ]),
      ),
    );
  }
}
