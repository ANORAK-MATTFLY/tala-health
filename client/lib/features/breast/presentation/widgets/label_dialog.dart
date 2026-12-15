import 'dart:typed_data';

import 'package:flutter/material.dart';

import '../../../../core/theme.dart';
import '../../domain/models.dart';

/// Asks which breast and view each image shows. Returns null when cancelled. Nothing is guessed from the file name:
/// a wrong breast would be worse than a question.
Future<Map<int, ViewLabel>?> showLabelDialog(BuildContext context, List<ImageToLabel> images) =>
    showDialog<Map<int, ViewLabel>>(
      context: context,
      barrierDismissible: false,
      builder: (_) => _LabelDialog(images: images),
    );

class _LabelDialog extends StatefulWidget {
  const _LabelDialog({required this.images});

  final List<ImageToLabel> images;

  @override
  State<_LabelDialog> createState() => _LabelDialogState();
}

class _LabelDialogState extends State<_LabelDialog> {
  final labels = <int, ViewLabel>{};

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return AlertDialog(
      title: const Text('Que montre chaque image ?'),
      content: SizedBox(
        width: 520,
        child: SingleChildScrollView(
          child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
            Text('Ces fichiers ne précisent pas la vue, ou le sein. Il faut les connaître pour savoir si '
                "l'examen est complet.", style: TextStyle(fontSize: 14, color: c.text2)),
            for (final image in widget.images)
              Padding(
                padding: const EdgeInsets.only(top: 16),
                child: Row(children: [
                  Container(
                    width: 72,
                    height: 96,
                    color: Colors.black,
                    child: Image.memory(
                      image.preview ?? Uint8List(0),
                      fit: BoxFit.contain,
                      errorBuilder: (_, _, _) => const Icon(Icons.image_outlined, color: Colors.white54),
                    ),
                  ),
                  const SizedBox(width: 14),
                  Expanded(
                    child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                      Text(image.name, overflow: TextOverflow.ellipsis),
                      const SizedBox(height: 6),
                      DropdownButtonFormField<ViewLabel>(
                        isExpanded: true,
                        decoration: const InputDecoration(border: OutlineInputBorder(), isDense: true),
                        hint: const Text('Choisir le sein et la vue'),
                        items: [for (final l in image.choices) DropdownMenuItem(value: l, child: Text(l.text))],
                        onChanged: (l) => setState(() => labels[image.position] = l!),
                      ),
                    ]),
                  ),
                ]),
              ),
          ]),
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Annuler')),
        FilledButton(
          onPressed: labels.length < widget.images.length ? null : () => Navigator.pop(context, labels),
          child: const Text('Analyser'),
        ),
      ],
    );
  }
}
