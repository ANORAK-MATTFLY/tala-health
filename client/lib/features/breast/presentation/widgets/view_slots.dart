import 'package:desktop_drop/desktop_drop.dart';
import 'package:file_selector/file_selector.dart' show XFile;
import 'package:flutter/material.dart';

import '../../../../core/theme.dart';
import '../../domain/models.dart';
import '../analysis_controller.dart';

/// One place per view, laid out as they are read: right breast on the left, CC above MLO. Each takes its own image,
/// dropped or chosen; a folder or several images dropped on any of them go each to the view its file names.
class ViewSlots extends StatelessWidget {
  const ViewSlots({super.key, required this.controller, required this.onDrop, required this.onPick, this.onShowCases});

  final AnalysisController controller;
  final void Function(List<XFile> files, ViewLabel slot) onDrop;
  final ValueChanged<ViewLabel> onPick;

  /// Null when there is no demo case to show.
  final VoidCallback? onShowCases;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final enabled = !controller.busy && !controller.reading;
    Widget slot(ViewLabel l) => Expanded(
      child: _Slot(
        label: l,
        image: controller.slots[l],
        enabled: enabled,
        onDrop: (files) => onDrop(files, l),
        onPick: () => onPick(l),
        onRemove: () => controller.remove(l),
        onMove: (to) => controller.move(l, to),
      ),
    );
    Widget rowTitle(String title) => Padding(
      padding: const EdgeInsets.only(top: 18, bottom: 8),
      child: Text(title, style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 15)),
    );
    final title = heading(18);
    return Container(
      padding: const EdgeInsets.all(20),
      decoration: BoxDecoration(
        color: c.surface,
        border: Border.all(color: c.border, width: 2),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(
            'Déposez chaque image dans sa case, ou cliquez sur la case pour la choisir. Un dossier ou plusieurs '
            'images DICOM déposés ensemble vont chacun dans leur case. DICOM de préférence ; PNG et JPEG acceptés '
            'mais non validés.',
            style: TextStyle(color: c.text2, fontSize: 14),
          ),
          const SizedBox(height: 16),
          Row(
            children: [
              Expanded(
                child: Text('Sein droit', textAlign: TextAlign.center, style: title),
              ),
              const SizedBox(width: 16),
              Expanded(
                child: Text('Sein gauche', textAlign: TextAlign.center, style: title),
              ),
            ],
          ),
          rowTitle('De face (CC)'),
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [slot(ViewLabel.rightCc), const SizedBox(width: 16), slot(ViewLabel.leftCc)],
            ),
          ),
          rowTitle('Oblique (MLO)'),
          IntrinsicHeight(
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [slot(ViewLabel.rightMlo), const SizedBox(width: 16), slot(ViewLabel.leftMlo)],
            ),
          ),
          if (controller.reading || controller.busy)
            Padding(
              padding: const EdgeInsets.only(top: 16),
              child: Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  const SizedBox(width: 18, height: 18, child: CircularProgressIndicator(strokeWidth: 2)),
                  const SizedBox(width: 10),
                  Text(controller.busy ? 'Analyse en cours… Le résultat remplacera cet écran.' : 'Lecture des images…'),
                ],
              ),
            ),
          if (controller.notice case final notice?)
            Container(
              margin: const EdgeInsets.only(top: 16),
              padding: const EdgeInsets.all(14),
              decoration: BoxDecoration(color: c.warnBg, borderRadius: BorderRadius.circular(12)),
              child: Text(notice, style: TextStyle(color: c.warnInk)),
            ),
          const SizedBox(height: 16),
          _Summary(controller: controller, onShowCases: onShowCases),
        ],
      ),
    );
  }
}

/// How many views are there, which are missing, and the button that analyses them.
class _Summary extends StatelessWidget {
  const _Summary({required this.controller, this.onShowCases});

  final AnalysisController controller;
  final VoidCallback? onShowCases;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final count = controller.slots.length;
    final missing = [
      for (final l in ViewLabel.values)
        if (!controller.slots.containsKey(l)) l.inSentence,
    ];
    final onShowCases = this.onShowCases;
    final String detail;
    if (controller.misplaced) {
      detail = "Une image n'est pas dans la case que son fichier indique : placez-la avant d'analyser.";
    } else if (count == 0) {
      detail = 'Ajoutez au moins une image. Un examen complet a les 4 vues.';
    } else if (missing.isEmpty) {
      detail = 'Examen complet.';
    } else {
      detail = "Il manque : ${missing.join(', ')}. L'analyse est plus sûre avec les 4 vues.";
    }
    return Wrap(
      alignment: WrapAlignment.spaceBetween,
      crossAxisAlignment: WrapCrossAlignment.center,
      spacing: 16,
      runSpacing: 12,
      children: [
        ConstrainedBox(
          constraints: const BoxConstraints(maxWidth: 560),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text('$count ${count < 2 ? 'vue' : 'vues'} sur 4', style: heading(16)),
              Text(detail, style: TextStyle(color: controller.misplaced ? c.warnInk : c.text2, fontSize: 14)),
            ],
          ),
        ),
        Wrap(
          spacing: 8,
          crossAxisAlignment: WrapCrossAlignment.center,
          children: [
            if (onShowCases != null)
              TextButton(onPressed: onShowCases, child: const Text('ou essayer un cas confirmé')),
            FilledButton(
              onPressed: controller.canAnalyse ? controller.analyse : null,
              child: Text(count < 2 ? "Analyser l'image" : 'Analyser les $count images'),
            ),
          ],
        ),
      ],
    );
  }
}

class _Slot extends StatefulWidget {
  const _Slot({
    required this.label,
    required this.image,
    required this.enabled,
    required this.onDrop,
    required this.onPick,
    required this.onRemove,
    required this.onMove,
  });

  final ViewLabel label;
  final SlotImage? image;
  final bool enabled;
  final ValueChanged<List<XFile>> onDrop;
  final VoidCallback onPick, onRemove;
  final ValueChanged<ViewLabel> onMove;

  @override
  State<_Slot> createState() => _SlotState();
}

class _SlotState extends State<_Slot> {
  bool _dragging = false;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final image = widget.image;
    final misplaced = image != null && image.info.contradicts(widget.label);
    return DropTarget(
      // Not while a dialog is open: the plugin would still accept drops behind it.
      enable: widget.enabled && (ModalRoute.of(context)?.isCurrent ?? true),
      onDragEntered: (_) => setState(() => _dragging = true),
      onDragExited: (_) => setState(() => _dragging = false),
      onDragDone: (details) {
        setState(() => _dragging = false);
        widget.onDrop(details.files);
      },
      child: Container(
        constraints: const BoxConstraints(minHeight: 340),
        clipBehavior: Clip.antiAlias,
        decoration: BoxDecoration(
          color: _dragging ? c.accentSoft : null,
          border: Border.all(
            color: _dragging
                ? c.accent
                : misplaced
                ? c.warnInk
                : c.border,
            width: 2,
          ),
          borderRadius: BorderRadius.circular(14),
        ),
        child: _dragging
            ? _Message(
                icon: Icons.download_rounded,
                title: "Relâchez pour placer l'image ici",
                detail: widget.label.text,
                color: c.accent,
              )
            : image == null
            ? _Empty(label: widget.label, enabled: widget.enabled, onPick: widget.onPick)
            : _Filled(
                label: widget.label,
                image: image,
                enabled: widget.enabled,
                onPick: widget.onPick,
                onRemove: widget.onRemove,
                onMove: widget.onMove,
              ),
      ),
    );
  }
}

class _Message extends StatelessWidget {
  const _Message({required this.icon, required this.title, required this.detail, required this.color});

  final IconData icon;
  final String title, detail;
  final Color color;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 40, color: color),
          const SizedBox(height: 8),
          Text(
            title,
            textAlign: TextAlign.center,
            style: TextStyle(color: color, fontWeight: FontWeight.w700),
          ),
          const SizedBox(height: 4),
          Text(detail, textAlign: TextAlign.center),
        ],
      ),
    ),
  );
}

class _Empty extends StatelessWidget {
  const _Empty({required this.label, required this.enabled, required this.onPick});

  final ViewLabel label;
  final bool enabled;
  final VoidCallback onPick;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return InkWell(
      onTap: enabled ? onPick : null,
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(Icons.upload_rounded, size: 40, color: c.accent),
              const SizedBox(height: 8),
              Text(
                label.text,
                textAlign: TextAlign.center,
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
              const SizedBox(height: 4),
              Text("Glissez l'image ici ou", style: TextStyle(color: c.text2)),
              const SizedBox(height: 10),
              FilledButton(onPressed: enabled ? onPick : null, child: const Text("Choisir l'image")),
            ],
          ),
        ),
      ),
    );
  }
}

class _Filled extends StatelessWidget {
  const _Filled({
    required this.label,
    required this.image,
    required this.enabled,
    required this.onPick,
    required this.onRemove,
    required this.onMove,
  });

  final ViewLabel label;
  final SlotImage image;
  final bool enabled;
  final VoidCallback onPick, onRemove;
  final ValueChanged<ViewLabel> onMove;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final info = image.info;
    final preview = info.preview;
    // Where its file says it belongs: what it names, completed by this place.
    final belongs = ViewLabel.of(
      info.side.isEmpty ? label.side : info.side,
      info.view.isEmpty ? label.view : info.view,
    );
    final misplaced = info.contradicts(label);
    final (String status, Color color) = misplaced
        ? ('Le fichier indique : ${belongs!.inSentence}', c.warnInk)
        : info.label == label
        ? ('✓ Le fichier confirme cette vue', c.okInk)
        : ('Le fichier ne précise pas la vue : sa case l\'indique', c.text2);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          height: 260,
          color: Colors.black,
          child: preview == null
              ? const Icon(Icons.image_outlined, color: Colors.white54)
              : Image.memory(preview, fit: BoxFit.contain, semanticLabel: label.text),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(12, 10, 12, 12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(
                info.name,
                overflow: TextOverflow.ellipsis,
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
              Text(status, style: TextStyle(color: color, fontSize: 13)),
              const SizedBox(height: 8),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  if (misplaced && belongs != null)
                    FilledButton.tonal(
                      onPressed: enabled ? () => onMove(belongs) : null,
                      child: Text('Le placer en ${belongs.view} ${belongs.side == 'R' ? 'droit' : 'gauche'}'),
                    ),
                  OutlinedButton(onPressed: enabled ? onPick : null, child: const Text('Remplacer')),
                  OutlinedButton(
                    onPressed: enabled ? onRemove : null,
                    style: OutlinedButton.styleFrom(foregroundColor: c.errInk),
                    child: const Text('Retirer'),
                  ),
                ],
              ),
            ],
          ),
        ),
      ],
    );
  }
}
