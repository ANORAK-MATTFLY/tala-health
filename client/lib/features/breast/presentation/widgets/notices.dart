import 'package:flutter/material.dart';

import '../../../../core/theme.dart';
import '../../domain/models.dart';

/// Something to know that does not stop the work.
class WarningNotice extends StatelessWidget {
  const WarningNotice(this.text, {super.key});

  final String text;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Container(
      margin: const EdgeInsets.only(top: 20),
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(color: c.warnBg, borderRadius: BorderRadius.circular(12)),
      child: Text(text, style: TextStyle(color: c.warnInk)),
    );
  }
}

/// Shown when the server cannot be reached: what to do, not just what failed.
class OfflineNotice extends StatelessWidget {
  const OfflineNotice({super.key, required this.message, required this.onRetry, required this.onSettings});

  final String message;
  final VoidCallback onRetry, onSettings;

  @override
  Widget build(BuildContext context) => Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(message, style: TextStyle(color: context.tala.errInk)),
        const SizedBox(height: 10),
        Wrap(spacing: 8, runSpacing: 8, children: [
          FilledButton(onPressed: onRetry, child: const Text('Réessayer')),
          OutlinedButton(onPressed: onSettings, child: const Text("Changer l'adresse du serveur")),
        ]),
      ]);
}

/// What failed, and which files are concerned.
class ErrorNotice extends StatelessWidget {
  const ErrorNotice({super.key, required this.message, this.files = const []});

  final String message;
  final List<FileProblem> files;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 12),
      decoration: BoxDecoration(color: c.errBg, borderRadius: BorderRadius.circular(10)),
      child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
        Text(message, style: TextStyle(color: c.errInk)),
        for (final f in files) Text('•  ${f.name} : ${f.problem}', style: TextStyle(color: c.errInk)),
      ]),
    );
  }
}
