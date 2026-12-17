import 'package:flutter/material.dart';

import '../../../../core/theme.dart';
import '../analysis_controller.dart';
import 'notices.dart';
import 'results.dart';

/// Exams whose biopsy result is known, to try the app.
class DemoCases extends StatelessWidget {
  const DemoCases({super.key, required this.controller, required this.onSettings});

  final AnalysisController controller;
  final VoidCallback onSettings;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return SectionCard(
      title: 'Cas confirmés de démonstration',
      child: controller.casesError != null
          ? OfflineNotice(message: controller.casesError!, onRetry: controller.loadCases, onSettings: onSettings)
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
    );
  }
}
