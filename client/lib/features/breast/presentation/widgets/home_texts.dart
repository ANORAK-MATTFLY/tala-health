import 'package:flutter/material.dart';

import '../../../../core/theme.dart';

/// What the app does.
class HomeIntro extends StatelessWidget {
  const HomeIntro({super.key});

  @override
  Widget build(BuildContext context) => Padding(
        padding: const EdgeInsets.symmetric(vertical: 36),
        child: Column(children: [
          const Text('Analyse médicale assistée par intelligence artificielle',
              textAlign: TextAlign.center, style: TextStyle(fontSize: 32, fontWeight: FontWeight.w500, height: 1.2)),
          const SizedBox(height: 10),
          ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 560),
            child: Text(
              "Sélectionnez un type d'examen médical et importez votre image : l'outil signale les images suspectes "
              'et montre les zones à regarder en priorité.',
              textAlign: TextAlign.center,
              style: TextStyle(fontSize: 16, color: context.tala.text2, height: 1.5),
            ),
          ),
        ]),
      );
}

/// What a result is worth, and what happens to the images.
class LegalNotice extends StatelessWidget {
  const LegalNotice({super.key, required this.analysedHere, required this.onHelp});

  /// On this computer, not on another one.
  final bool analysedHere;
  final VoidCallback onHelp;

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
                text: ' : modèle Mammo-CLIP sous licence non commerciale (CC BY-NC-SA 4.0), à ne pas présenter à un client '
                    "sans l'autorisation de ses auteurs. Ce résultat n'est pas un diagnostic et ne remplace pas l'avis d'un "
                    'radiologue. $images et ne sont pas conservées.',
              ),
            ]),
            textAlign: TextAlign.center,
          ),
          TextButton(
            onPressed: onHelp,
            child: const Text('Limites du modèle'),
          ),
        ]),
      ),
    );
  }
}
