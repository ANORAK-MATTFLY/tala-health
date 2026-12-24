import 'package:desktop_drop/desktop_drop.dart';
import 'package:file_selector/file_selector.dart';
import 'package:flutter/material.dart';

import '../../core/theme.dart';

/// Where the folder of a chest CT scan is dropped or chosen.
class ChestImport extends StatefulWidget {
  const ChestImport({super.key, required this.busy, required this.onFiles});

  final bool busy;
  final ValueChanged<List<XFile>> onFiles;

  @override
  State<ChestImport> createState() => _ChestImportState();
}

class _ChestImportState extends State<ChestImport> {
  bool _dragging = false;

  Future<void> _pick() async {
    final folder = await getDirectoryPath(confirmButtonText: 'Choisir');
    if (folder != null && mounted) widget.onFiles([XFile(folder)]);
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return DropTarget(
      // Not while a dialog is open: the plugin would still accept drops behind it.
      enable: !widget.busy && (ModalRoute.of(context)?.isCurrent ?? true),
      onDragEntered: (_) => setState(() => _dragging = true),
      onDragExited: (_) => setState(() => _dragging = false),
      onDragDone: (details) {
        setState(() => _dragging = false);
        widget.onFiles(details.files);
      },
      child: Container(
        padding: const EdgeInsets.symmetric(horizontal: 24, vertical: 36),
        constraints: const BoxConstraints(minHeight: 360),
        decoration: BoxDecoration(
          color: _dragging ? c.accentSoft : c.surface,
          border: Border.all(color: _dragging ? c.accent : c.border, width: 2),
          borderRadius: BorderRadius.circular(16),
        ),
        child: Column(
          mainAxisAlignment: MainAxisAlignment.center,
          children: widget.busy ? _running(c) : _waiting(c),
        ),
      ),
    );
  }

  List<Widget> _running(TalaColors c) => [
        const SizedBox(width: 32, height: 32, child: CircularProgressIndicator(strokeWidth: 3)),
        const SizedBox(height: 16),
        Text('Analyse du scanner en cours…', textAlign: TextAlign.center, style: heading(20)),
        const SizedBox(height: 6),
        Text(
          "Elle peut prendre plusieurs minutes selon l'ordinateur. Gardez l'application ouverte : le résultat "
          'remplacera cet écran.',
          textAlign: TextAlign.center,
          style: TextStyle(color: c.text2),
        ),
      ];

  List<Widget> _waiting(TalaColors c) => [
        Icon(_dragging ? Icons.download_rounded : Icons.upload_rounded, size: 40, color: c.accent),
        const SizedBox(height: 10),
        Text(_dragging ? 'Relâchez pour analyser ce scanner' : 'Glissez ici le dossier du scanner',
            textAlign: TextAlign.center, style: heading(20)),
        const SizedBox(height: 6),
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: Text(
            'Une seule série de coupes horizontales du thorax, en DICOM, avec toutes ses coupes. Coupes de 5 mm au plus, '
            'de préférence sans produit de contraste.',
            textAlign: TextAlign.center,
            style: TextStyle(color: c.text2),
          ),
        ),
        const SizedBox(height: 16),
        FilledButton(onPressed: _pick, child: const Text('Choisir le dossier')),
      ];
}
