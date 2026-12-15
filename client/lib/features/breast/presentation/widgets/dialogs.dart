import 'package:flutter/material.dart';

import '../../../../core/settings.dart';
import '../../../../core/theme.dart';
import '../../../../core/wording.dart';
import '../../data/tala_api.dart';
import '../../domain/models.dart';

/// "Comment ça marche" and the model's limits, in plain words. Uses the measured figures when known.
Future<void> showHelpDialog(BuildContext context, {Evaluation? evaluation}) {
  final missed = evaluation == null ? 2 : oneIn(1 - evaluation.sensitivity);
  final falseAlarm = evaluation == null ? 10 : oneIn(1 - evaluation.specificity);
  final total = evaluation?.totalBreasts ?? 2601;
  final c = context.tala;
  Widget bullet(String bold, String rest) => Padding(
        padding: const EdgeInsets.only(bottom: 6),
        child: Text.rich(TextSpan(style: TextStyle(fontSize: 14, color: c.text2, height: 1.45), children: [
          const TextSpan(text: '•  '),
          TextSpan(text: bold, style: TextStyle(fontWeight: FontWeight.w700, color: c.text)),
          TextSpan(text: rest),
        ])),
      );
  return showDialog<void>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Comment ça marche'),
      content: SizedBox(
        width: 520,
        child: SingleChildScrollView(
          child: Column(crossAxisAlignment: CrossAxisAlignment.start, mainAxisSize: MainAxisSize.min, children: [
            bullet('1. ', "Choisissez le type d'examen. Seul le cancer du sein est disponible pour l'instant."),
            bullet('2. ', 'Importez les 2 vues de chaque sein (CC et MLO), ou lancez un cas confirmé. Une seule vue ne suffit pas pour conclure.'),
            bullet('3. ', 'Lisez le résultat pour chaque sein : « image suspecte » ou « pas de signe suspect ».'),
            bullet('4. ', 'Regardez les zones colorées sur chaque vue : ce sont les endroits à relire en priorité.'),
            const SizedBox(height: 14),
            const Text('Limites du modèle', style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600)),
            const SizedBox(height: 8),
            bullet('Il manque environ 1 cancer sur $missed.', ' « Pas de signe suspect » ne veut jamais dire « pas de cancer ».'),
            bullet('Il donne environ 1 fausse alerte sur $falseAlarm', ' seins sans anomalie. « Image suspecte » n\'est pas un diagnostic.'),
            bullet('Le pourcentage affiché', ' est la part de seins au résultat semblable qui avaient un cancer dans notre étude, '
                'où 1 sein sur 2 avait un cancer. Ce n\'est pas le risque d\'une femme dépistée, qui est bien plus faible.'),
            bullet("L'outil n'a jamais été vérifié sur des patientes africaines.",
                ' Les chiffres viennent de ${thousands(total)} seins de patientes chinoises.'),
            bullet('', 'Il est fiable seulement sur des fichiers DICOM issus d\'un mammographe, pas sur des photos.'),
            bullet('', 'Les zones colorées orientent la relecture ; elles ne délimitent pas une tumeur.'),
            const SizedBox(height: 8),
            Text("Outil de recherche, à usage interne : il ne remplace ni l'avis d'un radiologue ni l'examen clinique.",
                style: TextStyle(fontSize: 13, color: c.text2)),
          ]),
        ),
      ),
      actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fermer'))],
    ),
  );
}

/// Which server to use, with a connection test. Returns true when a choice was saved.
Future<bool> showSettingsDialog(BuildContext context, ServerSettings settings) async {
  final changed = await showDialog<bool>(context: context, builder: (_) => _SettingsDialog(settings: settings));
  return changed ?? false;
}

class _SettingsDialog extends StatefulWidget {
  const _SettingsDialog({required this.settings});

  final ServerSettings settings;

  @override
  State<_SettingsDialog> createState() => _SettingsDialogState();
}

class _SettingsDialogState extends State<_SettingsDialog> {
  late final controller = TextEditingController(text: widget.settings.url);
  String? message;
  bool? ok;
  bool testing = false;
  late bool local = widget.settings.useLocal;

  void _show(String text, bool success) => setState(() {
        message = text;
        ok = success;
      });

  Future<void> _test() async {
    String url;
    try {
      url = ServerSettings.normalise(controller.text);
    } on FormatException catch (e) {
      _show(e.message, false);
      return;
    }
    setState(() {
      testing = true;
      message = null;
      ok = null;
    });
    final api = TalaApi(url);
    final problem = await api.problem().whenComplete(api.close);
    if (!mounted) return;
    setState(() => testing = false);
    _show(problem ?? 'Connexion réussie : le serveur TALA répond.', problem == null);
  }

  Future<void> _save() async {
    try {
      await (local ? widget.settings.setLocal() : widget.settings.setUrl(controller.text));
      if (mounted) Navigator.pop(context, true);
    } on FormatException catch (e) {
      _show(e.message, false);
    }
  }

  @override
  void dispose() {
    controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return AlertDialog(
      title: const Text('Réglages'),
      content: SizedBox(
        width: 460,
        child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (widget.settings.local != null) ...[
            const Text("Où faire l'analyse", style: TextStyle(fontWeight: FontWeight.w600)),
            RadioGroup<bool>(
              groupValue: local,
              onChanged: (value) => setState(() {
                local = value!;
                message = null;
              }),
              child: const Column(children: [
                RadioListTile(
                  value: true,
                  contentPadding: EdgeInsets.zero,
                  title: Text('Moteur intégré (recommandé)'),
                  subtitle: Text('Rien à installer. Sans réseau ni internet : les images ne quittent pas cet ordinateur.'),
                ),
                RadioListTile(
                  value: false,
                  contentPadding: EdgeInsets.zero,
                  title: Text("Serveur de l'hôpital"),
                  subtitle: Text("Un autre ordinateur du réseau, qui fait l'analyse pour plusieurs postes."),
                ),
              ]),
            ),
          ],
          if (!local) ...[
            const Text('Adresse du serveur TALA', style: TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 6),
            TextField(
              controller: controller,
              decoration: const InputDecoration(
                hintText: 'http://192.168.1.20:8000',
                border: OutlineInputBorder(),
                isDense: true,
              ),
              onSubmitted: (_) => _save(),
            ),
            const SizedBox(height: 6),
            Text("L'administrateur du serveur vous donne son adresse. "
                "Les images y sont envoyées pour l'analyse et ne sont pas conservées.",
                style: TextStyle(fontSize: 12, color: c.text2)),
          ],
          if (message != null) ...[
            const SizedBox(height: 10),
            Text(message!, style: TextStyle(fontSize: 13, color: ok == true ? c.okInk : c.errInk)),
          ],
        ]),
      ),
      actions: [
        if (!local)
          TextButton(
            onPressed: testing ? null : _test,
            child: testing
                ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                : const Text('Tester la connexion'),
          ),
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Annuler')),
        FilledButton(onPressed: _save, child: const Text('Enregistrer')),
      ],
    );
  }
}
