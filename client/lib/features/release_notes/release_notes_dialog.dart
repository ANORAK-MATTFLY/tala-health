import 'package:flutter/material.dart';

import '../../core/theme.dart';
import 'release_notes.dart';

/// "Notes de version": what each version brought, the newest first. [installed] is empty when it is not known. [coming]: those
/// of a version offered as an update, shown first and open.
Future<void> showReleaseNotes(BuildContext context,
        {String installed = installedVersion, ReleaseNotes? coming, AssetBundle? bundle}) =>
    showDialog<void>(
      context: context,
      builder: (_) => _ReleaseNotesDialog(
        ReleaseNotes.load(bundle).then((all) => [?coming, ...all.where((n) => n.version != coming?.version)]),
        installed,
        coming?.version,
      ),
    );

class _ReleaseNotesDialog extends StatelessWidget {
  const _ReleaseNotesDialog(this.notes, this.installed, this.coming);

  final Future<List<ReleaseNotes>> notes;
  final String installed;
  final String? coming;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return AlertDialog(
      title: const Text('Notes de version'),
      content: SizedBox(
        width: 620,
        child: FutureBuilder(
          future: notes,
          builder: (context, loaded) {
            if (loaded.hasError) return const Text("Les notes de version n'ont pas pu être ouvertes.");
            final all = loaded.data;
            if (all == null) return const SizedBox(height: 80, child: Center(child: CircularProgressIndicator()));
            final known = all.any((n) => n.version == installed);
            final open = coming ?? (known ? installed : all.firstOrNull?.version);
            return SingleChildScrollView(
              child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                if (installed.isNotEmpty && !known && coming == null)
                  Padding(
                    padding: const EdgeInsets.only(bottom: 8),
                    child: Text("Vous utilisez la version $installed, dont les notes manquent ici. Demandez-les à l'équipe TALA.",
                        style: TextStyle(color: c.warnInk)),
                  ),
                for (final n in all)
                  ExpansionTile(
                    key: PageStorageKey(n.version),
                    initiallyExpanded: n.version == open,
                    shape: const Border(),
                    tilePadding: const EdgeInsets.symmetric(horizontal: 4),
                    childrenPadding: const EdgeInsets.fromLTRB(4, 0, 4, 16),
                    expandedCrossAxisAlignment: CrossAxisAlignment.start,
                    title: Text('Version ${n.version}', style: const TextStyle(fontWeight: FontWeight.w600)),
                    subtitle: switch (n.version) {
                      final v when v == coming => Text('Pas encore installée', style: TextStyle(fontSize: 13, color: c.accent)),
                      final v when v == installed => Text('Celle que vous utilisez', style: TextStyle(fontSize: 13, color: c.accent)),
                      _ => null,
                    },
                    children: [
                      for (final line in NoteLine.parse(n.text))
                        if (line.kind != LineKind.title) _Line(line), // already the title of the tile
                    ],
                  ),
              ]),
            );
          },
        ),
      ),
      actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fermer'))],
    );
  }
}

class _Line extends StatelessWidget {
  const _Line(this.line);

  final NoteLine line;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final text = Text.rich(TextSpan(
      style: switch (line.kind) {
        LineKind.heading => TextStyle(fontSize: 16, fontWeight: FontWeight.w600, color: c.text),
        LineKind.date => TextStyle(fontSize: 13, color: c.text2),
        _ => TextStyle(fontSize: 14, color: c.text, height: 1.45),
      },
      children: [
        for (final (piece, bold) in line.spans)
          TextSpan(text: piece, style: bold ? const TextStyle(fontWeight: FontWeight.w700) : null),
      ],
    ));
    final mark = switch (line.kind) { LineKind.bullet => '•', LineKind.step => '${line.number}.', _ => null };
    return Padding(
      padding: EdgeInsets.only(top: line.kind == LineKind.heading ? 12 : 0, bottom: 6),
      child: mark == null
          ? Semantics(header: line.kind == LineKind.heading, child: text)
          : Row(crossAxisAlignment: CrossAxisAlignment.start, children: [
              SizedBox(width: 22, child: Text(mark, style: TextStyle(fontSize: 14, color: c.text2, height: 1.45))),
              Expanded(child: text),
            ]),
    );
  }
}
