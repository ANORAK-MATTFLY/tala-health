import 'package:flutter/material.dart';

import '../../../../core/hospital_server.dart';
import '../../../../core/settings.dart';
import '../../../../core/theme.dart';
import '../../../../core/wording.dart';
import '../../../release_notes/release_notes_dialog.dart';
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
            if (evaluation == null || evaluation.studyPrevalence != null) bullet('Le pourcentage affiché', ' est la part de seins au résultat semblable qui avaient un cancer dans notre étude, '
                'où 1 sein sur 2 avait un cancer. Ce n\'est pas le risque d\'une femme dépistée, qui est bien plus faible.'),
            if (evaluation != null && evaluation.africanPatients)
              bullet('', 'Les chiffres viennent de ${thousands(total)} seins (${evaluation.patients}). Ils peuvent être différents dans un autre hôpital.')
            else
              bullet("L'outil n'a jamais été vérifié sur des patientes africaines.",
                  ' Les chiffres viennent de ${thousands(total)} seins (${evaluation?.patients ?? 'patientes chinoises'}).'),
            bullet('', 'Il est fiable seulement sur des fichiers DICOM issus d\'un mammographe, pas sur des photos.'),
            bullet('', 'Les zones colorées orientent la relecture ; elles ne délimitent pas une tumeur.'),
            const SizedBox(height: 8),
            Text("Outil de recherche, à usage interne : il ne remplace ni l'avis d'un radiologue ni l'examen clinique.",
                style: TextStyle(fontSize: 13, color: c.text2)),
          ]),
        ),
      ),
      actions: [
        TextButton(onPressed: () => showReleaseNotes(context), child: const Text('Notes de version')),
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Fermer')),
      ],
    ),
  );
}

enum _Mode { local, hospital, remote }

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
  late final hospitalAddress = TextEditingController(text: widget.settings.hospitalServer?.address);
  late final hospitalCode = TextEditingController(text: widget.settings.hospitalServer?.readableCode);
  String? message;
  bool? ok;
  bool testing = false;
  late _Mode mode = !widget.settings.useLocal
      ? _Mode.remote
      : widget.settings.hospitalServer == null
          ? _Mode.local
          : _Mode.hospital;

  void _show(String text, bool success) => setState(() {
        message = text;
        ok = success;
      });

  /// True when the server answers.
  Future<bool> _test() async {
    final Future<String?> Function() check;
    try {
      if (mode == _Mode.hospital) {
        check = HospitalServer.parse(hospitalAddress.text, hospitalCode.text).problem;
      } else {
        final api = TalaApi(ServerSettings.normalise(controller.text));
        check = () => api.problem().whenComplete(api.close);
      }
    } on FormatException catch (e) {
      _show(e.message, false);
      return false;
    }
    setState(() {
      testing = true;
      message = null;
      ok = null;
    });
    final problem = await check();
    if (!mounted) return false;
    setState(() => testing = false);
    _show(problem ?? 'Connexion réussie : le serveur TALA répond.', problem == null);
    return problem == null;
  }

  Future<void> _save() async {
    if (testing) return;
    final settings = widget.settings;
    try {
      switch (mode) {
        case _Mode.local:
          await settings.setLocal();
        case _Mode.hospital:
          final server = HospitalServer.parse(hospitalAddress.text, hospitalCode.text);
          // A mistake in the code would otherwise only show at the next login.
          if (server != settings.hospitalServer && !await _test()) return;
          await settings.setHospitalServer(server);
        case _Mode.remote:
          await settings.setUrl(controller.text);
      }
      if (mounted) Navigator.pop(context, true);
    } on FormatException catch (e) {
      _show(e.message, false);
    }
  }

  @override
  void dispose() {
    for (final c in [controller, hospitalAddress, hospitalCode]) {
      c.dispose();
    }
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = context.tala;
    return AlertDialog(
      title: const Text('Réglages'),
      content: SizedBox(
        width: 460,
        child: SingleChildScrollView(
            child: Column(mainAxisSize: MainAxisSize.min, crossAxisAlignment: CrossAxisAlignment.start, children: [
          if (widget.settings.local != null) ...[
            const Text('Comment utiliser TALA Health', style: TextStyle(fontWeight: FontWeight.w600)),
            RadioGroup<_Mode>(
              groupValue: mode,
              onChanged: (value) => setState(() {
                mode = value!;
                message = null;
              }),
              child: const Column(children: [
                RadioListTile(
                  value: _Mode.local,
                  contentPadding: EdgeInsets.zero,
                  title: Text('Cet ordinateur seulement'),
                  subtitle: Text('Rien à installer. Sans réseau ni internet : les images ne quittent pas cet ordinateur.'),
                ),
                RadioListTile(
                  value: _Mode.hospital,
                  contentPadding: EdgeInsets.zero,
                  title: Text("Serveur de l'hôpital"),
                  subtitle: Text('Les mêmes comptes sur tous les postes. Les images sont analysées sur cet ordinateur et ne le quittent pas.'),
                ),
                RadioListTile(
                  value: _Mode.remote,
                  contentPadding: EdgeInsets.zero,
                  title: Text("Serveur d'analyse"),
                  subtitle: Text("Un autre ordinateur du réseau, qui fait l'analyse pour plusieurs postes."),
                ),
              ]),
            ),
          ],
          if (mode == _Mode.hospital) ...[
            const SizedBox(height: 8),
            TextField(
              controller: hospitalAddress,
              autocorrect: false,
              decoration: const InputDecoration(
                labelText: 'Adresse du serveur',
                hintText: '192.168.1.20:8443',
                border: OutlineInputBorder(),
                isDense: true,
              ),
            ),
            const SizedBox(height: 12),
            TextField(
              controller: hospitalCode,
              autocorrect: false,
              textCapitalization: TextCapitalization.characters,
              decoration: const InputDecoration(
                labelText: 'Code du serveur',
                hintText: 'XXXX-XXXX-XXXX-XXXX',
                border: OutlineInputBorder(),
                isDense: true,
              ),
              onSubmitted: (_) => _save(),
            ),
            const SizedBox(height: 6),
            Text("L'adresse et le code sont affichés par le programme « Serveur TALA Health », sur le serveur.",
                style: TextStyle(fontSize: 12, color: c.text2)),
          ],
          if (mode == _Mode.remote) ...[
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
        ])),
      ),
      actions: [
        if (mode != _Mode.local)
          TextButton(
            onPressed: testing ? null : _test,
            child: testing
                ? const SizedBox(width: 16, height: 16, child: CircularProgressIndicator(strokeWidth: 2))
                : const Text('Tester la connexion'),
          ),
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Annuler')),
        FilledButton(onPressed: testing ? null : _save, child: const Text('Enregistrer')),
      ],
    );
  }
}
