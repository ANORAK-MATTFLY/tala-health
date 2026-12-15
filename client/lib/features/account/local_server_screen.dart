import 'package:flutter/material.dart';

import '../../core/settings.dart';
import '../../core/theme.dart';
import '../breast/presentation/widgets/dialogs.dart';
import 'account_page.dart';

/// While the server inside the app starts, or when it could not.
class LocalServerScreen extends StatelessWidget {
  const LocalServerScreen({super.key, required this.settings});

  final ServerSettings settings;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final failure = settings.local?.failure;
    if (failure == null) {
      return AccountPage(children: [
        const SizedBox(height: 16),
        const Center(child: CircularProgressIndicator()),
        const SizedBox(height: 20),
        const Text("Démarrage du moteur d'analyse…", textAlign: TextAlign.center),
        const SizedBox(height: 6),
        Text("La première fois, cela peut prendre une minute ou plus.",
            textAlign: TextAlign.center, style: TextStyle(fontSize: 12, color: c.text2)),
      ]);
    }
    return AccountPage(children: [
      const SizedBox(height: 12),
      Text(failure, textAlign: TextAlign.center, style: TextStyle(color: c.errInk)),
      const SizedBox(height: 6),
      Text("Fermez les autres programmes, puis réessayez. Si cela continue, contactez la personne qui a installé TALA Health.",
          textAlign: TextAlign.center, style: TextStyle(fontSize: 12, color: c.text2)),
      const SizedBox(height: 20),
      FilledButton(onPressed: settings.local?.start, child: const Text('Réessayer')),
      const SizedBox(height: 6),
      TextButton(onPressed: () => showSettingsDialog(context, settings), child: const Text('Utiliser un autre serveur')),
    ]);
  }
}
