import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/wording.dart';
import '../breast/presentation/widgets/notices.dart';
import '../breast/presentation/widgets/results.dart' show SectionCard;
import 'chest_analysis.dart';

/// The risk for each year, and how far to trust it. Never "suspect" or "normal": no threshold was measured.
class ChestReport extends StatelessWidget {
  const ChestReport({super.key, required this.result});

  final ChestAnalysis result;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    const gap = SizedBox(height: 16);
    final date = frenchDate(result.studyDate);
    final last = result.risks.last;
    return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Container(
        padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 12),
        decoration: BoxDecoration(color: c.warnBg, borderRadius: BorderRadius.circular(12)),
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(
            [
              result.patient.isEmpty ? 'Patient non identifié' : 'Patient : ${result.patient}',
              if (date.isNotEmpty) 'scanner du $date',
              '${result.slices} coupes',
            ].join(' · '),
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 2),
          Text("Ce résultat n'est pas gardé dans l'historique : notez-le dans le dossier du patient.",
              style: TextStyle(fontSize: 13, color: c.warnInk)),
        ]),
      ),
      for (final warning in result.warnings) WarningNotice(warning),
      gap,
      SectionCard(
        title: 'Risque de cancer du poumon',
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          Text(
            'Sur 100 personnes de l\'étude avec un scanner semblable, ${peopleIn100(last.risk)} '
            'un cancer du poumon dans les ${last.years} ans.',
            style: const TextStyle(fontSize: 16, height: 1.45),
          ),
          const SizedBox(height: 18),
          for (final r in result.risks) _Year(r),
        ]),
      ),
      gap,
      SectionCard(
        title: 'Quelle confiance accorder à ce résultat ?',
        child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
          for (final text in [
            result.population,
            "Un risque faible n'exclut pas un cancer. Le scanner doit être lu par un radiologue dans tous les cas.",
            "L'outil ne dit pas où regarder, et ne donne pas de seuil d'alerte : aucun n'a été mesuré.",
          ])
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
                const Text('•  '),
                Expanded(child: Text(text, style: const TextStyle(height: 1.45))),
              ]),
            ),
          Text('Modèle : ${result.model}', style: TextStyle(fontSize: 13, color: c.text2)),
        ]),
      ),
      if (result.problems.isNotEmpty) ...[
        gap,
        SectionCard(
          title: 'Fichiers laissés de côté',
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            for (final p in groupedByReason(result.problems)) Text('•  ${p.name} : ${p.problem}'),
          ]),
        ),
      ],
    ]);
  }
}

class _Year extends StatelessWidget {
  const _Year(this.risk);

  final YearlyRisk risk;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final years = risk.years == 1 ? 'Dans 1 an' : 'Dans les ${risk.years} ans';
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: Row(children: [
        SizedBox(width: 120, child: Text(years)),
        Expanded(
          // Out of 100, so that a small risk looks small.
          child: ExcludeSemantics(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(99),
              child: LinearProgressIndicator(value: risk.risk, minHeight: 8, color: c.accent, backgroundColor: c.border),
            ),
          ),
        ),
        SizedBox(
          width: 140,
          child: Text(riskIn100(risk.risk),
              textAlign: TextAlign.right, style: const TextStyle(fontWeight: FontWeight.w600)),
        ),
      ]),
    );
  }
}
