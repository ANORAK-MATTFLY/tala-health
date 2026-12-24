import 'package:flutter/material.dart';

import '../../../../core/theme.dart';

/// The title of a screen, with a line under it and its actions on the right.
class ScreenTitle extends StatelessWidget {
  const ScreenTitle(this.title, {super.key, this.subtitle, this.actions = const []});

  final String title;
  final String? subtitle;
  final List<Widget> actions;

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.only(top: 28, bottom: 20),
        child: Wrap(
          alignment: WrapAlignment.spaceBetween,
          crossAxisAlignment: WrapCrossAlignment.center,
          spacing: 16,
          runSpacing: 12,
          children: [
            ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 620),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
                Text(title, style: heading(28)),
                if (subtitle != null) ...[
                  const SizedBox(height: 4),
                  Text(subtitle!, style: TextStyle(fontSize: 15, color: context.tala.text2, height: 1.45)),
                ],
              ]),
            ),
            if (actions.isNotEmpty) Wrap(spacing: 8, crossAxisAlignment: WrapCrossAlignment.center, children: actions),
          ],
        ),
      );
}

/// What a result is worth, and what happens to the images.
class LegalNotice extends StatelessWidget {
  const LegalNotice({super.key, required this.analysedHere, required this.onHelp});

  /// For a chest CT scan: its limits are written with its result.
  const LegalNotice.chest({super.key, required this.analysedHere}) : onHelp = null;

  /// On this computer, not on another one.
  final bool analysedHere;

  /// Null for a chest CT scan.
  final VoidCallback? onHelp;

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    final images = analysedHere
        ? 'Les images sont analysées sur cet ordinateur'
        : "Les images sont envoyées au serveur TALA pour l'analyse";
    return Center(
      child: ConstrainedBox(
        constraints: const BoxConstraints(maxWidth: 760),
        child: Column(children: [
          Text.rich(
            TextSpan(style: TextStyle(fontSize: 13, color: c.text2), children: [
              const TextSpan(
                  text: 'Mode recherche, usage interne uniquement', style: TextStyle(fontWeight: FontWeight.w700)),
              TextSpan(
                text: '${onHelp == null ? '' : ' : modèle Mammo-CLIP sous licence non commerciale (CC BY-NC-SA 4.0), à ne pas '
                        "présenter à un client sans l'autorisation de ses auteurs"}. Ce résultat n\'est pas un diagnostic et '
                    "ne remplace pas l'avis d'un radiologue. $images et ne sont pas conservées.",
              ),
            ]),
            textAlign: TextAlign.center,
          ),
          if (onHelp != null)
            TextButton(
              onPressed: onHelp,
              child: const Text('Limites du modèle'),
            ),
        ]),
      ),
    );
  }
}
