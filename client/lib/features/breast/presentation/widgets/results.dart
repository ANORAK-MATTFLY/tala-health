import 'package:flutter/material.dart';

import '../../../../core/theme.dart';
import '../../../../core/wording.dart';
import '../../domain/models.dart';

/// A white rounded card with a title.
class SectionCard extends StatelessWidget {
  const SectionCard({super.key, required this.title, required this.child});

  final String title;
  final Widget child;

  @override
  Widget build(BuildContext context) => Card(
        child: Padding(
          padding: const EdgeInsets.fromLTRB(24, 20, 24, 22),
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text(title, style: const TextStyle(fontSize: 19, fontWeight: FontWeight.w500)),
            const SizedBox(height: 14),
            child,
          ]),
        ),
      );
}

/// Faible ... seuil d'alerte ... Élevé, with the alert threshold in the middle.
class AlertGauge extends StatelessWidget {
  const AlertGauge({super.key, required this.score, required this.threshold, required this.flagged});

  final double score, threshold;
  final bool flagged;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final small = TextStyle(fontSize: 11, color: c.text2);
    return Semantics(
      label: flagged ? "Au-dessus du seuil d'alerte" : "En dessous du seuil d'alerte",
      child: Column(children: [
        const SizedBox(height: 6),
        LayoutBuilder(builder: (context, box) {
          return SizedBox(
            height: 22,
            child: Stack(alignment: Alignment.centerLeft, children: [
              Container(height: 12, decoration: BoxDecoration(color: c.accentSoft, borderRadius: BorderRadius.circular(99))),
              Container(
                height: 12,
                width: box.maxWidth * gaugeLevel(score, threshold),
                decoration: BoxDecoration(color: flagged ? c.errInk : c.accent, borderRadius: BorderRadius.circular(99)),
              ),
              Positioned(left: box.maxWidth / 2 - 1, top: 0, bottom: 0, child: Container(width: 2, color: c.text)),
            ]),
          );
        }),
        const SizedBox(height: 4),
        Row(children: [
          Expanded(child: Text('Faible', style: small)),
          Text("seuil d'alerte", style: small),
          Expanded(child: Text('Élevé', style: small, textAlign: TextAlign.right)),
        ]),
      ]),
    );
  }
}

/// "85 % des seins ayant un résultat semblable avaient un cancer dans notre étude" + the prevalence warning.
class StudyRate extends StatelessWidget {
  const StudyRate({super.key, required this.rate, required this.prevalence, required this.unit, this.compact = false});

  final double rate;
  final double? prevalence;
  final String unit; // "des seins ayant un résultat semblable avaient un cancer" / "des vues ..."
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final prev = prevalence;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Wrap(crossAxisAlignment: WrapCrossAlignment.end, spacing: 12, runSpacing: 4, children: [
        Text('${roundTo5(rate)} %', style: TextStyle(fontSize: compact ? 34 : 40, fontWeight: FontWeight.w500, height: 1.1)),
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 420),
          child: Padding(
            padding: const EdgeInsets.only(bottom: 4),
            child: Text('$unit dans notre étude', style: const TextStyle(fontSize: 14)),
          ),
        ),
      ]),
      if (prev != null && !compact)
        Container(
          margin: const EdgeInsets.only(top: 8, bottom: 14),
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          decoration: BoxDecoration(color: c.warnBg, borderRadius: BorderRadius.circular(8)),
          child: Text(
            '⚠ Dans cette étude, ${prevalencePhrase(prev)} avait un cancer. En dépistage, c\'est bien moins de 1 sur 100 : '
            'chez une femme dépistée, le risque réel est nettement plus faible que ce pourcentage.',
            style: TextStyle(fontSize: 13, color: c.warnInk),
          ),
        ),
      if (prev != null && compact)
        Padding(
          padding: const EdgeInsets.only(top: 4, bottom: 12),
          child: Text(
            'Même mise en garde que pour le sein : pourcentage mesuré dans une étude où ${prevalencePhrase(prev)} '
            'avait un cancer ; le risque réel d\'une femme dépistée est bien plus faible.',
            style: TextStyle(fontSize: 12, color: c.text2),
          ),
        ),
    ]);
  }
}

/// The result for one breast, in plain words.
class BreastVerdict extends StatelessWidget {
  const BreastVerdict({super.key, required this.breast, required this.evaluation});

  final BreastResult breast;
  final Evaluation evaluation;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final ev = evaluation;
    final who = breast.side.isEmpty ? breast.names.first : 'Sein ${sideName(breast.side)}';
    final views = breast.views > 1 ? 'analyse des ${breast.views} vues' : "analyse d'une seule vue";
    final missed = 'environ 1 cancer sur ${oneIn(1 - ev.sensitivity)}';
    final falseAlarm = 'environ 1 sein sans anomalie sur ${oneIn(1 - ev.specificity)}';
    final onOneViewOnly = ev.viewsDisagree == null ? "plus d'un cancer" : 'environ 1 cancer sur ${oneIn(ev.viewsDisagree!)}';
    const bold = TextStyle(fontWeight: FontWeight.w700);
    final (title, ink) = switch (breast.outcome) {
      Outcome.suspicious => ('⚠ Image suspecte : à faire relire en priorité par un radiologue', c.errInk),
      Outcome.noSign => ('✓ Pas de signe suspect détecté', c.okInk),
      Outcome.incomplete => ('Pas de résultat : ajoutez la deuxième vue de ce sein', c.warnInk),
    };
    final incomplete = breast.outcome == Outcome.incomplete;
    return Padding(
      padding: const EdgeInsets.only(bottom: 14),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(who, style: TextStyle(fontSize: 14, color: c.text2)),
        const SizedBox(height: 2),
        Text(title, style: TextStyle(fontSize: 22, fontWeight: FontWeight.w500, color: ink)),
        const SizedBox(height: 12),
        // No percentage or gauge for an incomplete exam: they would read as a result.
        if (!incomplete) ...[
          if (breast.cancerRateInStudy != null)
            StudyRate(
              rate: breast.cancerRateInStudy!,
              prevalence: ev.studyPrevalence,
              unit: breast.views > 1
                  ? 'des seins ayant un résultat semblable avaient un cancer'
                  : 'des vues ayant un résultat semblable montraient un sein atteint de cancer',
            ),
          AlertGauge(score: breast.score, threshold: ev.threshold, flagged: breast.flagged),
          const SizedBox(height: 10),
        ],
        Text.rich(TextSpan(style: TextStyle(fontSize: 14, color: c.text, height: 1.55), children: [
          if (!incomplete) TextSpan(text: '${strength(breast.score, ev.threshold)} · $views.\n'),
          ...switch (breast.outcome) {
            Outcome.suspicious => [
                TextSpan(text: "Ce n'est pas un diagnostic : le modèle signale aussi $falseAlarm."),
                if (breast.views < 2)
                  const TextSpan(text: ' Ajoutez la deuxième vue de ce sein pour un résultat plus sûr.'),
              ],
            Outcome.noSign => [
                const TextSpan(text: "Cela n'exclut pas un cancer", style: bold),
                TextSpan(text: ' : le modèle laisse passer $missed. '
                    "L'avis du radiologue et l'examen clinique restent indispensables."),
              ],
            Outcome.incomplete => [
                const TextSpan(text: 'Ce sein n\'a pas de résultat.', style: bold),
                TextSpan(text: ' Rien de suspect sur ${breast.views > 1 ? 'ces images, mais elles montrent la même vue' : 'cette vue, mais une seule vue ne suffit pas'}. '
                    'Dans notre étude, $onOneViewOnly n\'était visible pour le modèle que sur une des deux vues.'),
              ],
          },
        ])),
      ]),
    );
  }
}

/// Above the result of an exam without its 4 images, whatever the result: says which are missing, and offers to add them.
class IncompleteExamBanner extends StatelessWidget {
  const IncompleteExamBanner({super.key, required this.missing, required this.onAdd});

  final List<ViewLabel> missing;
  final VoidCallback? onAdd; // null when no more image can be added

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final ink = TextStyle(fontSize: 14, color: c.warnInk, height: 1.5);
    return Container(
      margin: const EdgeInsets.only(bottom: 20),
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: c.warnBg,
        border: Border.all(color: c.warnInk),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text('⚠ Examen incomplet : ${4 - missing.length} vue${missing.length < 3 ? 's' : ''} sur 4',
            style: TextStyle(fontSize: 18, fontWeight: FontWeight.w700, color: c.warnInk)),
        const SizedBox(height: 6),
        Text('Il manque :', style: ink),
        for (final l in missing) Text('•  ${l.text}', style: ink),
        const SizedBox(height: 6),
        Text(
            onAdd == null
                ? "Importez à nouveau l'examen avec ses 4 vues."
                : "Ajoutez ces images, sauf si la patiente n'a plus ce sein (mastectomie).",
            style: ink),
        if (onAdd != null) ...[
          const SizedBox(height: 12),
          FilledButton.icon(
            onPressed: onAdd,
            icon: const Icon(Icons.add_photo_alternate_outlined),
            label: const Text('Ajouter les images manquantes'),
          ),
        ],
      ]),
    );
  }
}

/// For a demo case, which shows one breast only. Other exams have the banner above.
class MissingBreastNotice extends StatelessWidget {
  const MissingBreastNotice({super.key, required this.breasts});

  final List<BreastResult> breasts;

  @override
  Widget build(BuildContext context) {
    final sides = {for (final b in breasts) b.side};
    if (sides.length != 1 || sides.single.isEmpty) return const SizedBox.shrink();
    return Text("Le sein ${sideName(sides.single == 'R' ? 'L' : 'R')} n'a pas été analysé.",
        style: TextStyle(fontSize: 14, color: context.tala.text2));
  }
}

/// The biopsy result of a demo case, and whether the model agreed.
class TruthPanel extends StatelessWidget {
  const TruthPanel({super.key, required this.analysis});

  final Analysis analysis;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final demo = analysis.demoCase!;
    final t = demo.truth!;
    final flagged = analysis.breasts.any((b) => b.flagged);
    final agree = t.isCancer == flagged;
    final missed = 'environ 1 cancer sur ${oneIn(1 - analysis.evaluation.sensitivity)}';
    final outcome = agree
        ? (t.isCancer ? '✓ Le modèle a bien signalé ce cancer.' : "✓ Le modèle n'a pas signalé ce sein, à juste titre.")
        : (t.isCancer
            ? "✗ Le modèle n'a pas signalé ce cancer : c'est un exemple des cancers qu'il manque ($missed)."
            : "✗ Le modèle a signalé ce sein à tort : c'est une fausse alerte.");
    final what = abnormalityName(t.abnormality);
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Wrap(spacing: 10, crossAxisAlignment: WrapCrossAlignment.center, children: [
        Container(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
          decoration: BoxDecoration(
            color: t.isCancer ? c.errBg : c.okInk.withValues(alpha: 0.14),
            borderRadius: BorderRadius.circular(99),
          ),
          child: Text(truthLabel[t.label] ?? t.label,
              style: TextStyle(fontSize: 13, fontWeight: FontWeight.w600, color: t.isCancer ? c.errInk : c.okInk)),
        ),
        Text('Sein ${sideName(t.side)} · patiente de ${t.age} ans${what.isEmpty ? '' : ' · $what'}'),
      ]),
      const SizedBox(height: 6),
      Text(outcome, style: TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: agree ? c.okInk : c.errInk)),
      const SizedBox(height: 6),
      Text('Source : ${demo.source}. La base indique le diagnostic par sein, pas l\'emplacement exact de la lésion.',
          style: TextStyle(fontSize: 13, color: c.text2)),
    ]);
  }
}

/// A collapsible "Détails techniques" line, for radiologists and the team.
class TechDetails extends StatelessWidget {
  const TechDetails({super.key, required this.text});

  final String text;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Theme(
      data: Theme.of(context).copyWith(dividerColor: Colors.transparent),
      child: ExpansionTile(
        tilePadding: EdgeInsets.zero,
        childrenPadding: const EdgeInsets.only(bottom: 4),
        dense: true,
        visualDensity: VisualDensity.compact,
        expandedAlignment: Alignment.centerLeft,
        title: Text('Détails techniques', style: TextStyle(fontSize: 12, color: c.text2)),
        children: [Text(text, style: TextStyle(fontSize: 12, color: c.text2))],
      ),
    );
  }
}

/// One mammogram view: the image with its coloured zones, and its own result.
class ViewCard extends StatefulWidget {
  const ViewCard({super.key, required this.view, required this.evaluation});

  final ViewResult view;
  final Evaluation evaluation;

  @override
  State<ViewCard> createState() => _ViewCardState();
}

class _ViewCardState extends State<ViewCard> {
  bool showZones = true;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final v = widget.view;
    final ev = widget.evaluation;
    final flagged = v.cancer > ev.threshold;
    final side = v.side.isEmpty ? '' : ' · sein ${sideName(v.side)}';
    final image = Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      ClipRRect(
        borderRadius: BorderRadius.circular(10),
        child: ColoredBox(
          color: Colors.black,
          child: Image.memory(showZones ? v.overlay : v.image, gaplessPlayback: true, fit: BoxFit.contain),
        ),
      ),
      const SizedBox(height: 6),
      Text('${v.name}$side', style: TextStyle(fontSize: 12, color: c.text2)),
      TextButton(
        style: TextButton.styleFrom(padding: EdgeInsets.zero, visualDensity: VisualDensity.compact),
        onPressed: () => setState(() => showZones = !showZones),
        child: Text(showZones ? "Voir l'image sans couleurs" : 'Voir les zones colorées'),
      ),
    ]);
    final info = Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      for (final w in v.warnings)
        Container(
          width: double.infinity,
          margin: const EdgeInsets.only(bottom: 12),
          padding: const EdgeInsets.all(10),
          decoration: BoxDecoration(color: c.warnBg, borderRadius: BorderRadius.circular(8)),
          child: Text(w, style: TextStyle(fontSize: 13, color: c.warnInk)),
        ),
      Text('Cette vue', style: TextStyle(fontSize: 14, color: c.text2)),
      if (v.cancerRateInStudy != null)
        StudyRate(
          rate: v.cancerRateInStudy!,
          prevalence: ev.studyPrevalence,
          unit: 'des vues ayant un résultat semblable montraient un sein atteint de cancer',
          compact: true,
        ),
      Text(flagged ? "Signal au-dessus du seuil d'alerte" : "Signal en dessous du seuil d'alerte",
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: flagged ? c.errInk : c.okInk)),
      AlertGauge(score: v.cancer, threshold: ev.threshold, flagged: flagged),
      const SizedBox(height: 10),
      Text.rich(TextSpan(style: const TextStyle(fontSize: 14, height: 1.55), children: const [
        TextSpan(text: 'Zones colorées', style: TextStyle(fontWeight: FontWeight.w700)),
        TextSpan(text: " (jaune à rouge) : endroits qui ont le plus attiré l'attention du modèle. "
            'Elles aident à orienter la relecture ; elles ne délimitent pas une tumeur.'),
      ])),
      TechDetails(
        text: 'Score de cancer ${decimal(v.cancer, 3)} (seuil d\'alerte ${decimal(ev.threshold, 3)}) · '
            'masse ${decimal(v.mass, 3)} · calcifications suspectes ${decimal(v.calcification, 3)}. '
            'Ces scores vont de 0 à 1 ; ce ne sont pas des probabilités de cancer.',
      ),
    ]);
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(22),
        child: LayoutBuilder(builder: (context, box) {
          if (box.maxWidth < 640) return Column(children: [image, const SizedBox(height: 12), info]);
          return Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
            SizedBox(width: 300, child: image),
            const SizedBox(width: 24),
            Expanded(child: info),
          ]);
        }),
      ),
    );
  }
}

/// "50 sur 100 cancers sont signalés" with a row of 10 dots.
class FrequencyBox extends StatelessWidget {
  const FrequencyBox({super.key, required this.share, required this.text, required this.color});

  final double share;
  final String text;
  final Color color;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final filled = (share * 10).round();
    return Container(
      padding: const EdgeInsets.fromLTRB(14, 12, 14, 14),
      decoration: BoxDecoration(border: Border.all(color: c.border), borderRadius: BorderRadius.circular(10)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text.rich(TextSpan(children: [
          TextSpan(text: '${per100(share)}', style: const TextStyle(fontSize: 30, fontWeight: FontWeight.w500)),
          TextSpan(text: ' sur 100', style: TextStyle(fontSize: 15, color: c.text2)),
        ])),
        const SizedBox(height: 2),
        Text(text, style: const TextStyle(fontSize: 14)),
        const SizedBox(height: 10),
        Row(children: [
          for (var i = 0; i < 10; i++)
            Container(
              width: 14,
              height: 14,
              margin: const EdgeInsets.only(right: 5),
              decoration: BoxDecoration(
                shape: BoxShape.circle,
                color: i < filled ? color : Colors.transparent,
                border: Border.all(color: i < filled ? color : c.border, width: 1.5),
              ),
            ),
        ]),
      ]),
    );
  }
}

/// "Quelle confiance accorder à ce résultat ?": the evaluation as natural frequencies.
class ConfidencePanel extends StatelessWidget {
  const ConfidencePanel({super.key, required this.evaluation});

  final Evaluation evaluation;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final ev = evaluation;
    final boxes = [
      FrequencyBox(share: ev.sensitivity, text: 'cancers sont signalés par le modèle', color: c.errInk),
      FrequencyBox(
          share: 1 - ev.specificity, text: 'seins sans anomalie sont signalés à tort (fausses alertes)', color: c.warnInk),
      FrequencyBox(share: ev.flaggedBenign, text: 'lésions bénignes sont signalées', color: c.warnInk),
    ];
    final n = ev.counts;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      LayoutBuilder(builder: (context, box) {
        if (box.maxWidth < 640) {
          return Column(children: [for (final b in boxes) Padding(padding: const EdgeInsets.only(bottom: 10), child: b)]);
        }
        return IntrinsicHeight(
          child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
            for (var i = 0; i < boxes.length; i++) ...[
              if (i > 0) const SizedBox(width: 12),
              Expanded(child: boxes[i]),
            ],
          ]),
        );
      }),
      const SizedBox(height: 12),
      Text.rich(TextSpan(style: TextStyle(fontSize: 13, color: c.text2), children: [
        TextSpan(text: 'Mesuré sur ${thousands(ev.totalBreasts)} seins, avec deux vues par sein, dont le diagnostic est connu (base publique CMMD, patientes chinoises). '),
        const TextSpan(text: 'Jamais encore vérifié sur des patientes africaines', style: TextStyle(fontWeight: FontWeight.w700)),
        const TextSpan(text: ' : les chiffres peuvent être différents en RDC.'),
      ])),
      TechDetails(
        text: 'AUC cancer / sein sans anomalie : ${decimal(ev.aucVsNormal)} · AUC cancer / lésion bénigne : '
            '${decimal(ev.aucVsBenign)} · seuil d\'alerte : score ${decimal(ev.threshold, 3)} '
            '(spécificité ${per100(ev.specificity)} %) · ${n['Malignant'] ?? '?'} seins avec cancer, '
            '${n['Benign'] ?? '?'} avec lésion bénigne, ${n['Normal'] ?? '?'} sans anomalie.',
      ),
    ]);
  }
}
