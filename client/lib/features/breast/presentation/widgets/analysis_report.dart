import 'package:flutter/material.dart';

import '../../../central/feedback_card.dart';
import '../../data/tala_api.dart';
import '../../domain/models.dart';
import '../analysis_controller.dart';
import 'notices.dart';
import 'patient_strip.dart';
import 'results.dart';

/// Everything about a result: what could not be read, each breast, each view, and how far to trust it.
class AnalysisReport extends StatelessWidget {
  const AnalysisReport(
      {super.key, required this.controller, required this.result, required this.onAddViews, required this.api});

  final AnalysisController controller;
  final Analysis result;
  final VoidCallback onAddViews;
  final TalaApi api;

  @override
  Widget build(BuildContext context) {
    const gap = SizedBox(height: 16);
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      if (result.exam != null) ...[PatientStrip(analysis: result, api: api), gap],
      if (result.problems.isNotEmpty) ...[
        ErrorNotice(message: "Certains fichiers n'ont pas pu être lus :", files: result.problems),
        gap,
      ],
      SectionCard(
        title: "Résultat de l'analyse",
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          if (result.demoCase == null && result.missingViews.isNotEmpty)
            IncompleteExamBanner(
              missing: result.missingViews,
              onAdd: controller.canAddViews && !controller.busy ? onAddViews : null,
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
    ]);
  }
}
