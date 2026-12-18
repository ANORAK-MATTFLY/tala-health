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
            Text(title, style: heading(19)),
            const SizedBox(height: 14),
            child,
          ]),
        ),
      );
}

/// Faible ... seuil d'alerte ... Élevé, with the alert threshold in the middle and a dot where the result is.
class AlertGauge extends StatelessWidget {
  const AlertGauge({super.key, required this.score, required this.threshold, required this.flagged});

  final double score, threshold;
  final bool flagged;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final small = TextStyle(fontSize: 12, color: c.text2);
    return Semantics(
      label: flagged ? "Au-dessus du seuil d'alerte" : "En dessous du seuil d'alerte",
      child: Column(children: [
        const SizedBox(height: 6),
        SizedBox(
          height: 22,
          child: Stack(alignment: Alignment.center, children: [
            Container(height: 8, decoration: BoxDecoration(color: c.border, borderRadius: BorderRadius.circular(99))),
            Container(width: 2, height: 18, color: c.text2),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 2),
              child: Align(
                alignment: Alignment(gaugeLevel(score, threshold) * 2 - 1, 0),
                child: Container(
                  width: 18,
                  height: 18,
                  decoration: BoxDecoration(
                    shape: BoxShape.circle,
                    color: flagged ? c.alert : c.text,
                    border: Border.all(color: c.surface, width: 3),
                  ),
                ),
              ),
            ),
          ]),
        ),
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

/// A breast as a mammogram shows it: a half-disc, its flat side towards the chest. The right breast faces left.
class BreastShape extends StatelessWidget {
  const BreastShape({super.key, required this.side, required this.width, required this.fill, this.outline});

  final String side;
  final double width;
  final Color fill;
  final Color? outline;

  @override
  Widget build(BuildContext context) => CustomPaint(
        size: Size(width, width * 2),
        painter: _BreastPainter(right: side == 'R', fill: fill, outline: outline),
      );
}

class _BreastPainter extends CustomPainter {
  const _BreastPainter({required this.right, required this.fill, required this.outline});

  final bool right;
  final Color fill;
  final Color? outline;

  @override
  void paint(Canvas canvas, Size size) {
    final flat = right ? size.width : 0.0;
    final path = Path()
      ..moveTo(flat, 0)
      ..arcToPoint(Offset(flat, size.height), radius: Radius.circular(size.width), clockwise: !right)
      ..close();
    canvas.drawPath(path, Paint()..color = fill);
    final line = outline;
    if (line != null) {
      canvas.drawPath(
          path,
          Paint()
            ..color = line
            ..style = PaintingStyle.stroke
            ..strokeWidth = 2);
    }
  }

  @override
  bool shouldRepaint(_BreastPainter old) => old.right != right || old.fill != fill || old.outline != outline;
}

/// The logo's picture for one breast: on black, with the circled amber spot when the model asks to look at it.
class BreastGlyph extends StatelessWidget {
  const BreastGlyph({super.key, required this.side, required this.flagged});

  final String side;
  final bool flagged;

  @override
  Widget build(BuildContext context) {
    const grey = Color(0xFFC4CCDA);
    final right = side == 'R';
    return ExcludeSemantics(
      child: Container(
        width: 72,
        height: 104,
        decoration: BoxDecoration(color: Colors.black, borderRadius: BorderRadius.circular(10)),
        child: Stack(children: [
          Positioned(
              top: 12,
              left: right ? null : 0,
              right: right ? 0 : null,
              child: BreastShape(side: side, width: 40, fill: grey)),
          if (flagged)
            Positioned(
              top: 49,
              left: right ? null : 5,
              right: right ? 5 : null,
              child: Container(
                width: 24,
                height: 24,
                alignment: Alignment.center,
                decoration: BoxDecoration(shape: BoxShape.circle, color: grey, border: Border.all(width: 2.5)),
                child: Container(
                  width: 11,
                  height: 11,
                  decoration: BoxDecoration(shape: BoxShape.circle, color: context.tala.alert),
                ),
              ),
            ),
        ]),
      ),
    );
  }
}

/// "85 % des seins ayant un résultat semblable avaient un cancer dans notre étude" + the prevalence warning.
class StudyRate extends StatelessWidget {
  const StudyRate({super.key, required this.rate, required this.prevalence, required this.unit, this.compact = false});

  final double rate;
  final double? prevalence;
  final String unit; // similarBreasts or similarViews
  final bool compact;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final prev = prevalence;
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Wrap(crossAxisAlignment: WrapCrossAlignment.end, spacing: 12, runSpacing: 4, children: [
        Text('${roundTo5(rate)} %',
            style: TextStyle(
                fontFamily: displayFont, fontSize: compact ? 34 : 40, fontWeight: FontWeight.w500, height: 1.1)),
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

/// The breasts of an exam side by side, the right one on the left: as mammograms are hung.
class BreastResults extends StatelessWidget {
  const BreastResults({super.key, required this.breasts, required this.evaluation, this.views = const []});

  final List<BreastResult> breasts;
  final Evaluation evaluation;

  /// The exam's images, when there are any: an exam of the history has none.
  final List<ViewResult> views;

  @override
  Widget build(BuildContext context) {
    int place(BreastResult b) => switch (b.side) { 'R' => 0, 'L' => 1, _ => 2 };
    final sorted = [...breasts]..sort((a, b) => place(a).compareTo(place(b)));
    final cards = [
      for (final b in sorted)
        BreastVerdict(
          breast: b,
          evaluation: evaluation,
          views: [
            for (final v in views)
              if (b.side.isNotEmpty ? v.side == b.side : b.names.contains(v.name)) v
          ],
        ),
    ];
    return LayoutBuilder(builder: (context, box) {
      if (cards.length != 2 || box.maxWidth < 720) {
        return Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          for (final (i, card) in cards.indexed) Padding(padding: EdgeInsets.only(top: i == 0 ? 0 : 16), child: card),
        ]);
      }
      return IntrinsicHeight(
        child: Row(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Expanded(child: cards[0]),
          const SizedBox(width: 20),
          Expanded(child: cards[1]),
        ]),
      );
    });
  }
}

/// The result for one breast, in plain words. Circled in amber when the model asks to look at it.
class BreastVerdict extends StatelessWidget {
  const BreastVerdict({super.key, required this.breast, required this.evaluation, this.views = const []});

  /// This breast's images, when there are any.
  final List<ViewResult> views;

  final BreastResult breast;
  final Evaluation evaluation;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final ev = evaluation;
    final who = breast.side.isEmpty ? breast.names.first : 'Sein ${sideName(breast.side)}';
    final seen = breast.views > 1 ? 'analyse des ${breast.views} vues' : "analyse d'une seule vue";
    final missed = 'environ 1 cancer sur ${oneIn(1 - ev.sensitivity)}';
    final falseAlarm = 'environ 1 sein sans anomalie sur ${oneIn(1 - ev.specificity)}';
    final onOneViewOnly = ev.viewsDisagree == null ? "plus d'un cancer" : 'environ 1 cancer sur ${oneIn(ev.viewsDisagree!)}';
    const bold = TextStyle(fontWeight: FontWeight.w700);
    final (title, ink) = switch (breast.outcome) {
      Outcome.suspicious => ('⚠ Image suspecte : à faire relire en priorité par un radiologue', c.alertInk),
      Outcome.noSign => ('✓ Pas de signe suspect détecté', c.okInk),
      Outcome.incomplete => ('Pas de résultat : ajoutez la deuxième vue de ce sein', c.warnInk),
    };
    final incomplete = breast.outcome == Outcome.incomplete;
    final suspicious = breast.outcome == Outcome.suspicious;
    final words = Expanded(
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(who, style: heading(20)),
        const SizedBox(height: 6),
        Text(title, style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600, color: ink, height: 1.3)),
      ]),
    );
    final glyph = BreastGlyph(side: breast.side, flagged: suspicious);
    const between = SizedBox(width: 16);
    return Container(
      padding: const EdgeInsets.all(22),
      decoration: BoxDecoration(
        color: c.surface,
        border: Border.all(color: suspicious ? c.alert : c.border, width: 2),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        // The two pictures face each other in the middle of the screen.
        Row(children: breast.side == 'L' ? [glyph, between, words] : [words, between, glyph]),
        if (views.isNotEmpty) ...[
          const SizedBox(height: 14),
          SizedBox(
            height: 150,
            child: Row(children: [
              for (final (i, v) in views.indexed) ...[
                if (i > 0) const SizedBox(width: 8),
                Expanded(
                  child: ClipRRect(
                    borderRadius: BorderRadius.circular(10),
                    child: ColoredBox(
                      color: Colors.black,
                      child: Image.memory(v.overlay,
                          gaplessPlayback: true,
                          fit: BoxFit.contain,
                          height: 150,
                          semanticLabel: v.view.isEmpty ? v.name : v.view),
                    ),
                  ),
                ),
              ],
            ]),
          ),
        ],
        const SizedBox(height: 12),
        // No percentage or gauge for an incomplete exam: they would read as a result.
        if (!incomplete) ...[
          if (breast.cancerRateInStudy != null)
            StudyRate(
              rate: breast.cancerRateInStudy!,
              prevalence: ev.studyPrevalence,
              unit: breast.views > 1
                  ? similarBreasts
                  : similarViews,
            ),
          AlertGauge(score: breast.score, threshold: ev.threshold, flagged: breast.flagged),
          const SizedBox(height: 10),
        ],
        Text.rich(TextSpan(style: TextStyle(fontSize: 14, color: c.text, height: 1.55), children: [
          if (!incomplete) TextSpan(text: '${strength(breast.score, ev.threshold)} · $seen.\n'),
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
          unit: similarViews,
          compact: true,
        ),
      Text(flagged ? "Signal au-dessus du seuil d'alerte" : "Signal en dessous du seuil d'alerte",
          style: TextStyle(fontSize: 15, fontWeight: FontWeight.w600, color: flagged ? c.alertInk : c.okInk)),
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
          TextSpan(
              text: '${per100(share)}',
              style: const TextStyle(fontFamily: displayFont, fontSize: 30, fontWeight: FontWeight.w500)),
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
        TextSpan(text: 'Mesuré sur ${thousands(ev.totalBreasts)} seins, avec deux vues par sein, dont le diagnostic est connu (${ev.patients}). '),
        if (ev.africanPatients)
          const TextSpan(text: 'Les chiffres peuvent être différents dans un autre hôpital.')
        else ...const [
          TextSpan(text: 'Jamais encore vérifié sur des patientes africaines', style: TextStyle(fontWeight: FontWeight.w700)),
          TextSpan(text: ' : les chiffres peuvent être différents en RDC.'),
        ],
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
