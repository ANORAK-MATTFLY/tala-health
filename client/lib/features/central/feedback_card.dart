import 'package:flutter/material.dart';

import '../../core/theme.dart';
import '../../core/wording.dart';
import '../breast/data/tala_api.dart';
import '../breast/domain/models.dart';
import 'central.dart';

/// Asks the doctor what they think of a result. Optional: nothing is sent before they press the button.
class FeedbackCard extends StatefulWidget {
  const FeedbackCard({super.key, required this.analysis, required this.canShareImages, required this.send});

  final Analysis analysis;
  final bool canShareImages;

  /// Returns how many images will be sent.
  final Future<int> Function(Map<String, Opinion> opinions, {required bool shareImages}) send;

  @override
  State<FeedbackCard> createState() => _FeedbackCardState();
}

class _FeedbackCardState extends State<FeedbackCard> {
  final _agrees = <String, bool>{};
  final _conclusions = <String, Conclusion>{};
  final _bases = <String, Basis>{};
  bool _share = false, _busy = false, _sent = false;
  int _images = 0;
  String? _message;

  Iterable<BreastResult> get _breasts => widget.analysis.breasts.where((b) => b.side.isNotEmpty);

  Future<void> _send() async {
    if (_agrees.isEmpty) {
      setState(() => _message = "Dites si vous êtes d'accord avec le résultat d'au moins un sein.");
      return;
    }
    if (_agrees.keys.any((side) => _known(side) && _bases[side] == null)) {
      setState(() => _message = "Indiquez d'où vient la conclusion.");
      return;
    }
    setState(() {
      _busy = true;
      _message = null;
    });
    String? failure;
    try {
      _images = await widget.send({
        for (final MapEntry(key: side, value: agrees) in _agrees.entries)
          side: Opinion(
            agrees: agrees,
            conclusion: _conclusions[side] ?? Conclusion.unknown,
            basis: _known(side) ? _bases[side]! : Basis.none,
          ),
      }, shareImages: _share);
    } on TalaApiException catch (e) {
      failure = e.message;
    }
    if (!mounted) return;
    setState(() {
      _busy = false;
      _sent = failure == null;
      _message = failure;
    });
  }

  bool _known(String side) => (_conclusions[side] ?? Conclusion.unknown) != Conclusion.unknown;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    if (_sent) {
      return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        const Text('Merci. Votre avis aide à améliorer TALA Health.'),
        if (_images > 0) ...[
          const SizedBox(height: 8),
          SelectableText("$_images image${_images > 1 ? 's' : ''} anonymisée${_images > 1 ? 's' : ''} à envoyer. "
              "Si la patiente change d'avis, donnez cette référence à l'équipe TALA : ${widget.analysis.exam}"),
        ] else if (_share) ...[
          const SizedBox(height: 8),
          Text("Aucune image n'a pu être anonymisée : seuls les fichiers DICOM peuvent l'être.", style: TextStyle(color: c.text2)),
        ],
        TextButton(onPressed: () => setState(() => _sent = false), child: const Text('Modifier mon avis')),
      ]);
    }
    return Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
      Text('Facultatif. Votre avis est envoyé à l\'équipe TALA sans rien qui identifie la patiente.',
          style: TextStyle(fontSize: 13, color: c.text2)),
      for (final b in _breasts) ...[const SizedBox(height: 14), _breast(b)],
      if (widget.canShareImages)
        CheckboxListTile(
          value: _share,
          onChanged: (value) => setState(() => _share = value!),
          contentPadding: EdgeInsets.zero,
          controlAffinity: ListTileControlAffinity.leading,
          title: const Text("Envoyer aussi les images, anonymisées, pour améliorer l'outil"),
          subtitle: const Text('Seulement si la patiente est d\'accord.'),
        ),
      if (_message != null) Padding(padding: const EdgeInsets.only(top: 10), child: Text(_message!, style: TextStyle(color: c.errInk))),
      const SizedBox(height: 14),
      FilledButton(onPressed: _busy ? null : _send, child: Text(_busy ? 'Envoi…' : 'Envoyer mon avis')),
    ]);
  }

  Widget _breast(BreastResult b) => Wrap(spacing: 14, runSpacing: 10, crossAxisAlignment: WrapCrossAlignment.center, children: [
        SizedBox(width: 92, child: Text('Sein ${sideName(b.side)}', style: const TextStyle(fontWeight: FontWeight.w600))),
        SegmentedButton<bool>(
          segments: const [
            ButtonSegment(value: true, label: Text("D'accord")),
            ButtonSegment(value: false, label: Text("Pas d'accord")),
          ],
          emptySelectionAllowed: true,
          showSelectedIcon: false,
          selected: {?_agrees[b.side]},
          onSelectionChanged: (s) => setState(() => s.isEmpty ? _agrees.remove(b.side) : _agrees[b.side] = s.first),
        ),
        if (_agrees[b.side] != null) ...[
          DropdownMenu<Conclusion>(
            label: const Text('Conclusion'),
            initialSelection: _conclusions[b.side] ?? Conclusion.unknown,
            dropdownMenuEntries: [for (final v in Conclusion.values) DropdownMenuEntry(value: v, label: v.label)],
            onSelected: (v) => setState(() => _conclusions[b.side] = v!),
          ),
          if (_known(b.side))
            DropdownMenu<Basis>(
              label: const Text("D'après"),
              initialSelection: _bases[b.side],
              dropdownMenuEntries: [
                for (final v in const [Basis.biopsy, Basis.radiologist]) DropdownMenuEntry(value: v, label: v.label),
              ],
              onSelected: (v) => setState(() => _bases[b.side] = v!),
            ),
        ],
      ]);
}
