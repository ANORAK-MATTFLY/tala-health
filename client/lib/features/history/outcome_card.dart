import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/wording.dart';
import '../breast/data/tala_api.dart';
import '../breast/presentation/widgets/results.dart';
import 'history.dart';

/// For an exam of a study: what each breast turned out to be, or why it is left out. Goes to TALA Central, without
/// the patient.
class OutcomeCard extends StatefulWidget {
  const OutcomeCard({super.key, required this.api, required this.exam, required this.onSaved});

  final TalaApi api;
  final ExamSummary exam;
  final VoidCallback onSaved;

  @override
  State<OutcomeCard> createState() => _OutcomeCardState();
}

class _OutcomeCardState extends State<OutcomeCard> {
  late Map<String, Object?> _saved = widget.exam.confirmed;
  late final Map<String, String?> _chosen = {for (final side in _sides) side: (_saved['breasts'] as Map?)?[side] as String?};
  String? _message;
  bool _busy = false;

  /// The breasts of this exam whose side is known.
  List<String> get _sides => [
    for (final o in widget.exam.outcomes)
      if (o.$1.isNotEmpty) o.$1,
  ];

  Future<void> _save(Map<String, Object?> outcome) async {
    setState(() {
      _busy = true;
      _message = null;
    });
    try {
      final saved = await widget.api.setOutcome(widget.exam.id, outcome);
      if (!mounted) return;
      setState(() => _saved = saved);
      widget.onSaved();
    } on TalaApiException catch (e) {
      if (mounted) setState(() => _message = e.message);
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _leaveOut() async {
    final given = await showDialog<String>(context: context, builder: (_) => _ReasonDialog(_saved['excluded'] as String? ?? ''));
    if (given == null || !mounted) return;
    if (given.isEmpty) {
      setState(() => _message = "Indiquez pourquoi cet examen est laissé hors de l'étude.");
      return;
    }
    await _save({'excluded': given});
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final excluded = _saved['excluded'] as String?;
    final complete = _sides.isNotEmpty && _sides.every((s) => _chosen[s] != null);
    return SectionCard(
      title: "Étude : résultat confirmé",
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            excluded != null
                ? "Laissé hors de l'étude : $excluded"
                : _saved.isEmpty
                ? "Cet examen fait partie d'une étude. Indiquez ce que chaque sein s'est révélé être, quand c'est connu."
                : 'Enregistré. Vous pouvez le corriger tant que l\'étude est en cours.',
            style: TextStyle(color: _saved.isEmpty ? c.warnInk : c.text2),
          ),
          const SizedBox(height: 10),
          for (final side in _sides)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: DropdownButtonFormField<String>(
                initialValue: _chosen[side],
                decoration: InputDecoration(labelText: 'Sein ${sideName(side)}', border: const OutlineInputBorder(), isDense: true),
                items: [for (final o in breastOutcomes.entries) DropdownMenuItem(value: o.key, child: Text(o.value))],
                onChanged: _busy ? null : (value) => setState(() => _chosen[side] = value),
              ),
            ),
          if (_message != null) Text(_message!, style: TextStyle(color: c.errInk)),
          Wrap(
            spacing: 8,
            runSpacing: 8,
            children: [
              FilledButton(
                onPressed: _busy || !complete
                    ? null
                    : () => _save({
                        'breasts': {for (final s in _sides) s: _chosen[s]},
                      }),
                child: const Text('Enregistrer le résultat'),
              ),
              TextButton(onPressed: _busy ? null : _leaveOut, child: const Text("Laisser hors de l'étude")),
            ],
          ),
          const SizedBox(height: 6),
          Text(
            "Envoyé à l'équipe TALA avec la référence de l'examen, sans le nom de la patiente.",
            style: TextStyle(fontSize: 12, color: c.text2),
          ),
        ],
      ),
    );
  }
}

/// Why an exam is left out of the study. Its field is released with it, once the dialog has closed.
class _ReasonDialog extends StatefulWidget {
  const _ReasonDialog(this.current);

  final String current;

  @override
  State<_ReasonDialog> createState() => _ReasonDialogState();
}

class _ReasonDialogState extends State<_ReasonDialog> {
  late final _reason = TextEditingController(text: widget.current);

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text("Laisser cet examen hors de l'étude ?"),
    content: TextField(
      controller: _reason,
      autofocus: true,
      maxLength: 300,
      decoration: const InputDecoration(labelText: 'Pourquoi', hintText: 'Patiente perdue de vue, examen refait…'),
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Annuler')),
      FilledButton(onPressed: () => Navigator.pop(context, _reason.text.trim()), child: const Text("Laisser hors de l'étude")),
    ],
  );
}
