import 'package:desktop_drop/desktop_drop.dart';
import 'package:file_selector/file_selector.dart' show XFile;
import 'package:flutter/foundation.dart' show defaultTargetPlatform;
import 'package:flutter/material.dart';

import '../../../../core/theme.dart';
import 'exam_card.dart';

/// Where images are dropped or chosen.
class DropZone extends StatefulWidget {
  const DropZone({
    super.key,
    required this.kind,
    required this.busy,
    required this.onFiles,
    required this.onPick,
    this.onShowCases,
  });

  final ExamKind kind;
  final bool busy;
  final ValueChanged<List<XFile>> onFiles;
  final VoidCallback onPick;

  /// Null when there is no demo case to show.
  final VoidCallback? onShowCases;

  @override
  State<DropZone> createState() => _DropZoneState();
}

class _DropZoneState extends State<DropZone> {
  bool _dragging = false;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final kind = widget.kind;
    final enabled = kind == ExamKind.breast && !widget.busy;
    final onShowCases = widget.onShowCases;
    return DropTarget(
      // Not while a dialog is open: the plugin would still accept drops behind it.
      enable: enabled && (ModalRoute.of(context)?.isCurrent ?? true),
      onDragEntered: (_) => setState(() => _dragging = true),
      onDragExited: (_) => setState(() => _dragging = false),
      onDragDone: (details) {
        setState(() => _dragging = false);
        widget.onFiles(details.files);
      },
      child: Container(
        padding: const EdgeInsets.all(24),
        constraints: const BoxConstraints(minHeight: 320),
        decoration: BoxDecoration(
          color: _dragging ? c.accentSoft : null,
          border: Border.all(color: _dragging ? c.accent : c.border, width: 2),
          borderRadius: BorderRadius.circular(16),
        ),
        child: kind != ExamKind.breast
            ? Center(child: Text('Module ${kind.label} bientôt disponible', style: TextStyle(color: c.text2, fontSize: 16)))
            : Column(mainAxisAlignment: MainAxisAlignment.center, children: [
                Icon(Icons.upload_rounded, size: 52, color: c.accent),
                const SizedBox(height: 14),
                const Text('Déposer vos images de mammographie ici ou',
                    textAlign: TextAlign.center, style: TextStyle(fontSize: 17)),
                const SizedBox(height: 10),
                FilledButton(onPressed: enabled ? widget.onPick : null, child: const Text('Importer une mammographie')),
                const SizedBox(height: 12),
                Text(
                  'Les deux vues de chaque sein (CC et MLO), soit 4 images pour un examen complet. DICOM de préférence ; PNG et JPEG acceptés mais non validés.',
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 13, color: c.text2),
                ),
                const SizedBox(height: 6),
                Text(
                  'Pour choisir plusieurs images à la fois, maintenez la touche '
                  '${defaultTargetPlatform == TargetPlatform.macOS ? '⌘' : 'Ctrl'} en cliquant, ou déposez tout le dossier.',
                  textAlign: TextAlign.center,
                  style: TextStyle(fontSize: 13, color: c.text2),
                ),
                if (onShowCases != null) ...[
                  const SizedBox(height: 4),
                  TextButton(onPressed: onShowCases, child: const Text('ou essayer un cas confirmé')),
                ],
              ]),
      ),
    );
  }
}
