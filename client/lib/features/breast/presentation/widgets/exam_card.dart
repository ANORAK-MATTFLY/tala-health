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

/// Choice of the exam type, with an example of its images.
class ExamCard extends StatelessWidget {
  const ExamCard({super.key, required this.kind, required this.enabled, required this.onSelected});

  final ExamKind kind;
  final bool enabled;
  final ValueChanged<ExamKind> onSelected;

  @override
  Widget build(BuildContext context) {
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
            onSelectionChanged: enabled ? (s) => onSelected(s.first) : null,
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
}
